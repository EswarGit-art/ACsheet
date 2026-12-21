-- Migration 006 read-only preflight for the existing OMKARA STEEL ROOFING project.
-- This file contains no CREATE, ALTER, DROP, INSERT, UPDATE or DELETE.

with object_state as (
    select
        to_regclass('public.products') as products_oid,
        to_regclass('public.admin_profiles') as admin_profiles_oid,
        to_regclass('public.inventory_movements') as inventory_movements_oid
),
inventory_oids as (
    select inventory_movements_oid
    from object_state
),
inventory_columns as (
    select
        a.attname,
        pg_catalog.format_type(a.atttypid, a.atttypmod) as data_type,
        a.attnotnull
    from pg_attribute a
    where a.attrelid = (
        select inventory_movements_oid
        from inventory_oids
    )
      and a.attnum > 0
      and not a.attisdropped
),
required_columns as (
    select column_name
    from (
        values
            ('id'),
            ('product_id'),
            ('movement_type'),
            ('quantity'),
            ('previous_quantity'),
            ('new_quantity'),
            ('reason'),
            ('created_at'),
            ('created_by')
    ) as required(column_name)
),
inventory_constraints as (
    select c.conname, c.contype, pg_get_constraintdef(c.oid) as definition
    from pg_constraint c
    where c.conrelid = (
        select inventory_movements_oid
        from inventory_oids
    )
),
inventory_foreign_keys as (
    select
        c.conname,
        source.attname as source_column,
        target.relname as target_table,
        c.confdeltype,
        pg_get_constraintdef(c.oid) as definition
    from pg_constraint c
    join lateral unnest(c.conkey) with ordinality k(attnum, ord)
      on true
    join pg_attribute source
      on source.attrelid = c.conrelid
     and source.attnum = k.attnum
    join pg_class target
      on target.oid = c.confrelid
    where c.conrelid = (
        select inventory_movements_oid
        from inventory_oids
    )
      and c.contype = 'f'
)
select
    'products table exists' as check_name,
    case when products_oid is not null then 'PASS' else 'FAIL' end as status,
    'public.products must exist before migration 006' as detail
from object_state

union all

select
    'admin_profiles table exists',
    case when admin_profiles_oid is not null then 'PASS' else 'FAIL' end,
    'public.admin_profiles must exist before migration 006'
from object_state

union all

select
    'inventory_movements unexpectedly exists',
    case
        when inventory_movements_oid is null then 'PASS'
        else 'FAIL'
    end,
    'Migration 006 should create this object only if it is absent'
from object_state

union all

select
    'required inventory_movements columns',
    case
        when (
            select inventory_movements_oid
            from inventory_oids
        ) is null then 'NOT VERIFIED'
        when not exists (
            select 1
            from required_columns r
            where not exists (
                select 1
                from inventory_columns i
                where i.attname = r.column_name
            )
        ) then 'PASS'
        else 'FAIL'
    end,
    'Required columns: id, product_id, movement_type, quantity, previous_quantity, new_quantity, reason, created_at, created_by'

union all

select
    'inventory movement constraints',
    case
        when (
            select inventory_movements_oid
            from inventory_oids
        ) is null then 'NOT VERIFIED'
        when (
            select count(*)
            from inventory_constraints c
            where c.conname in (
                'inventory_movement_type_check',
                'inventory_quantity_positive',
                'inventory_quantities_nonnegative'
            )
        ) = 3 then 'PASS'
        else 'FAIL'
    end,
    'Expected named constraints: inventory_movement_type_check, inventory_quantity_positive, inventory_quantities_nonnegative'

union all

select
    'inventory movement foreign keys',
    case
        when (
            select inventory_movements_oid
            from inventory_oids
        ) is null then 'NOT VERIFIED'
        when exists (
            select 1
            from inventory_foreign_keys
            where source_column = 'product_id'
              and target_table = 'products'
              and confdeltype = 'r'
        )
        and exists (
            select 1
            from inventory_foreign_keys
            where source_column = 'created_by'
              and target_table = 'admin_profiles'
              and confdeltype = 'n'
        ) then 'PASS'
        else 'FAIL'
    end,
    'Expected FKs: product_id -> public.products ON DELETE RESTRICT; created_by -> public.admin_profiles ON DELETE SET NULL'
;

-- Existing constraints are reported only if the table exists.
with inventory_oid as (
    select to_regclass('public.inventory_movements') as oid
)
select c.conname, c.contype, pg_get_constraintdef(c.oid) as definition
from pg_constraint c
where c.conrelid = (select oid from inventory_oid)
order by c.conname;

-- Existing foreign keys are reported only if the table exists.
with inventory_oid as (
    select to_regclass('public.inventory_movements') as oid
),
inventory_foreign_keys as (
    select
        c.conname,
        source.attname as source_column,
        target.relname as target_table,
        c.confdeltype,
        pg_get_constraintdef(c.oid) as definition
    from pg_constraint c
    join lateral unnest(c.conkey) with ordinality k(attnum, ord)
      on true
    join pg_attribute source
      on source.attrelid = c.conrelid
     and source.attnum = k.attnum
    join pg_class target
      on target.oid = c.confrelid
    where c.conrelid = (select oid from inventory_oid)
      and c.contype = 'f'
)
select
    conname,
    source_column,
    target_table,
    confdeltype,
    definition
from inventory_foreign_keys
order by conname;
