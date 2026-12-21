-- Phase 4.1 Supabase verification SQL.
-- Read-only catalog checks. Test identity and RLS behavior only in an isolated
-- Supabase test project or with explicitly approved test fixtures.

-- RLS status
select
    schemaname,
    tablename,
    rowsecurity
from pg_tables
where schemaname = 'public'
  and tablename in (
      'admin_profiles',
      'categories',
      'products',
      'customers',
      'quotations',
      'quotation_items',
      'orders',
      'order_items',
      'inventory_movements',
      'business_settings'
  )
order by tablename;

-- Policies
select
    schemaname,
    tablename,
    policyname,
    permissive,
    roles,
    cmd,
    qual,
    with_check
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

-- SECURITY DEFINER authorization functions
select
    n.nspname as schema_name,
    p.proname,
    p.prosecdef,
    pg_get_userbyid(p.proowner) as owner,
    p.proconfig
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and p.proname in (
      'is_active_admin',
      'is_active_owner',
      'prepare_inventory_movement',
      'apply_inventory_movement',
      'guard_direct_product_stock_update',
      'guard_admin_profile_authorization'
  )
order by p.proname;

-- Trigger inventory
select
    event_object_table,
    trigger_name,
    action_timing,
    event_manipulation,
    action_statement
from information_schema.triggers
where trigger_schema = 'public'
order by event_object_table, trigger_name;

-- Index inventory
select
    tablename,
    indexname,
    indexdef
from pg_indexes
where schemaname = 'public'
order by tablename, indexname;

-- Foreign keys
select
    tc.table_name,
    kcu.column_name,
    ccu.table_name as referenced_table,
    ccu.column_name as referenced_column,
    rc.delete_rule,
    rc.update_rule
from information_schema.table_constraints tc
join information_schema.key_column_usage kcu
  on tc.constraint_name = kcu.constraint_name
 and tc.table_schema = kcu.table_schema
join information_schema.constraint_column_usage ccu
  on ccu.constraint_name = tc.constraint_name
 and ccu.table_schema = tc.table_schema
join information_schema.referential_constraints rc
  on rc.constraint_name = tc.constraint_name
 and rc.constraint_schema = tc.table_schema
where tc.constraint_type = 'FOREIGN KEY'
  and tc.table_schema = 'public'
order by tc.table_name, kcu.column_name;

-- Constraints
select
    table_name,
    constraint_name,
    constraint_type
from information_schema.table_constraints
where table_schema = 'public'
order by table_name, constraint_name;

-- Safe non-destructive inventory consistency review
select
    p.id,
    p.stock_quantity,
    latest.new_quantity as latest_movement_quantity,
    latest.created_at as latest_movement_at
from public.products p
left join lateral (
    select m.new_quantity, m.created_at
    from public.inventory_movements m
    where m.product_id = p.id
    order by m.created_at desc
    limit 1
) latest on true
order by p.product_name;

-- Safe negative-stock and movement type consistency review
select
    id,
    movement_type,
    quantity,
    previous_quantity,
    new_quantity
from public.inventory_movements
where new_quantity < 0
   or quantity <= 0
   or (
        movement_type = 'stock_in'
        and new_quantity <> previous_quantity + quantity
   )
   or (
        movement_type = 'stock_out'
        and new_quantity <> previous_quantity - quantity
   )
   or (
        movement_type = 'adjustment'
        and new_quantity <> quantity
   );
