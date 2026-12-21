-- Migration 006 read-only full schema inspection.
-- Run only in the existing OMKARA STEEL ROOFING Supabase SQL Editor.
-- This file does not create, alter, delete or modify any object or row.

-- 1. Table existence
select
    'public.inventory_movements' as object_name,
    to_regclass('public.inventory_movements') is not null as exists;

-- 2. Table columns, types, nullability and defaults
select
    c.column_name,
    c.data_type,
    c.udt_name,
    c.is_nullable,
    c.column_default,
    c.ordinal_position
from information_schema.columns c
where c.table_schema = 'public'
  and c.table_name = 'inventory_movements'
order by c.ordinal_position;

-- 3. Primary key columns
select
    tc.constraint_name,
    kcu.column_name,
    kcu.ordinal_position
from information_schema.table_constraints tc
join information_schema.key_column_usage kcu
  on kcu.constraint_name = tc.constraint_name
 and kcu.table_schema = tc.table_schema
where tc.table_schema = 'public'
  and tc.table_name = 'inventory_movements'
  and tc.constraint_type = 'PRIMARY KEY'
order by kcu.ordinal_position;

-- 4. Every table constraint
select
    c.conname,
    c.contype,
    pg_get_constraintdef(c.oid) as definition,
    c.convalidated
from pg_constraint c
where c.conrelid = 'public.inventory_movements'::regclass
order by c.conname;

-- 5. Every foreign key with source, target and delete/update rules
select
    c.conname,
    source.attname as source_column,
    target.relname as target_table,
    target_column.attname as target_column,
    c.confdeltype,
    c.confupdtype,
    pg_get_constraintdef(c.oid) as definition
from pg_constraint c
join lateral unnest(c.conkey) with ordinality k(attnum, ord)
  on true
join pg_attribute source
  on source.attrelid = c.conrelid
 and source.attnum = k.attnum
join pg_attribute target_column
  on target_column.attrelid = c.confrelid
 and target_column.attnum = c.confkey[k.ord]
join pg_class target
  on target.oid = c.confrelid
where c.conrelid = 'public.inventory_movements'::regclass
  and c.contype = 'f'
order by c.conname, k.ord;

-- 6. Every index on inventory_movements
select
    indexname,
    indexdef
from pg_indexes
where schemaname = 'public'
  and tablename = 'inventory_movements'
order by indexname;

-- 7. Row count and table RLS state
select
    c.relrowsecurity as rls_enabled,
    c.relforcerowsecurity as rls_forced
from pg_class c
where c.oid = 'public.inventory_movements'::regclass;

select count(*) as inventory_movement_row_count
from public.inventory_movements;
