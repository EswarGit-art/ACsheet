-- Read-only reconciliation for migrations 006-009 in the existing database.
-- Run in the existing Supabase SQL Editor. It creates no objects and changes no rows.

select table_name
from information_schema.tables
where table_schema = 'public'
  and table_name in (
      'inventory_movements',
      'business_settings',
      'admin_profiles',
      'categories',
      'products',
      'customers',
      'quotations',
      'quotation_items',
      'orders',
      'order_items'
  )
order by table_name;

select
    table_name,
    column_name,
    data_type,
    is_nullable,
    column_default,
    ordinal_position
from information_schema.columns
where table_schema = 'public'
  and table_name in (
      'inventory_movements',
      'business_settings'
  )
order by table_name, ordinal_position;

select
    tc.table_name,
    tc.constraint_name,
    tc.constraint_type,
    pg_get_constraintdef(pc.oid) as definition
from information_schema.table_constraints tc
join pg_constraint pc
  on pc.conname = tc.constraint_name
where tc.table_schema = 'public'
  and tc.table_name in ('inventory_movements', 'business_settings')
order by tc.table_name, tc.constraint_name;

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

select schemaname, tablename, rowsecurity
from pg_tables
where schemaname = 'public'
order by tablename;

select schemaname, tablename, policyname, permissive, roles, cmd, qual, with_check
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

select
    schemaname,
    tablename,
    indexname,
    indexdef
from pg_indexes
where schemaname = 'public'
order by tablename, indexname;

select
    event_object_table,
    trigger_name,
    action_timing,
    event_manipulation,
    action_statement
from information_schema.triggers
where trigger_schema = 'public'
order by event_object_table, trigger_name;

select
    n.nspname as schema_name,
    p.proname,
    p.prosecdef,
    p.proconfig
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and p.proname in (
      'is_active_admin',
      'is_active_owner',
      'set_updated_at'
  )
order by p.proname;
