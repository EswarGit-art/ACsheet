-- ROOFVERSE AI - Read-only live Supabase schema audit.
-- Run only in the existing OMKARA STEEL ROOFING Supabase SQL Editor.
-- This script contains SELECT and catalog-only queries. It changes no data or objects.

select
    current_database() as database_name,
    current_user as database_user,
    current_setting('request.jwt.claim.role', true) as jwt_role;

select table_name
from information_schema.tables
where table_schema = 'public'
  and table_name in (
      'admin_profiles','categories','products','customers','quotations',
      'quotation_items','orders','order_items','inventory_movements',
      'business_settings'
  )
order by table_name;

select
    table_name,
    ordinal_position,
    column_name,
    data_type,
    udt_name,
    is_nullable,
    column_default
from information_schema.columns
where table_schema = 'public'
  and table_name in (
      'admin_profiles','categories','products','customers','quotations',
      'quotation_items','orders','order_items','inventory_movements',
      'business_settings'
  )
order by table_name, ordinal_position;

select
    tc.table_name,
    tc.constraint_name,
    tc.constraint_type,
    kcu.column_name,
    kcu.ordinal_position
from information_schema.table_constraints tc
left join information_schema.key_column_usage kcu
  on kcu.constraint_name = tc.constraint_name
 and kcu.table_schema = tc.table_schema
where tc.table_schema = 'public'
  and tc.constraint_type in ('PRIMARY KEY', 'UNIQUE', 'CHECK')
  and tc.table_name in (
      'admin_profiles','categories','products','customers','quotations',
      'quotation_items','orders','order_items','inventory_movements',
      'business_settings'
  )
order by tc.table_name, tc.constraint_name, kcu.ordinal_position;

select
    tc.table_name,
    tc.constraint_name,
    pg_get_constraintdef(pc.oid) as definition,
    pc.convalidated
from information_schema.table_constraints tc
join pg_constraint pc
  on pc.conname = tc.constraint_name
 and pc.conrelid = to_regclass('public.' || tc.table_name)
where tc.table_schema = 'public'
  and tc.table_name in (
      'admin_profiles','categories','products','customers','quotations',
      'quotation_items','orders','order_items','inventory_movements',
      'business_settings'
  )
order by tc.table_name, tc.constraint_name;

select
    tc.table_name,
    tc.constraint_name,
    kcu.column_name,
    ccu.table_name as referenced_table,
    ccu.column_name as referenced_column,
    rc.delete_rule,
    rc.update_rule
from information_schema.table_constraints tc
join information_schema.key_column_usage kcu
  on tc.constraint_name = kcu.constraint_name
 and kcu.table_schema = tc.table_schema
join information_schema.constraint_column_usage ccu
  on ccu.constraint_name = tc.constraint_name
 and ccu.table_schema = tc.table_schema
join information_schema.referential_constraints rc
  on rc.constraint_name = tc.constraint_name
 and rc.constraint_schema = tc.table_schema
where tc.table_schema = 'public'
  and tc.constraint_type = 'FOREIGN KEY'
order by tc.table_name, tc.constraint_name, kcu.ordinal_position;

select
    n.nspname as schema_name,
    c.relname as table_name,
    c.relrowsecurity as rls_enabled,
    c.relforcerowsecurity as force_rls_enabled
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public'
  and c.relkind = 'r'
order by c.relname;

select schemaname, tablename, policyname, permissive, roles, cmd, qual, with_check
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

select schemaname, tablename, policyname, count(*) as policy_count
from pg_policies
where schemaname = 'public'
group by schemaname, tablename, policyname
having count(*) > 1;

select schemaname, tablename, indexname, indexdef
from pg_indexes
where schemaname = 'public'
order by tablename, indexname;

select tablename, indexdef, count(*) as duplicate_count
from pg_indexes
where schemaname = 'public'
group by tablename, indexdef
having count(*) > 1;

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
    p.proconfig,
    pg_get_userbyid(p.proowner) as owner
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and p.proname in (
      'is_active_admin',
      'is_active_owner',
      'set_updated_at'
  )
order by p.proname;

select
    ap.role,
    ap.is_active,
    count(*) as profile_count,
    count(u.id) as auth_user_match_count
from public.admin_profiles ap
left join auth.users u on u.id = ap.id
group by ap.role, ap.is_active
order by ap.role, ap.is_active;
