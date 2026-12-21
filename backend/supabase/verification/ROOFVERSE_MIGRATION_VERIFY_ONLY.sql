-- Read-only migration verification for migrations 001-009.
-- No migration is executed and no data or object is modified.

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
    tc.table_name,
    tc.constraint_name,
    tc.constraint_type,
    pg_get_constraintdef(pc.oid) as definition
from information_schema.table_constraints tc
join pg_constraint pc
  on pc.conname = tc.constraint_name
 and pc.conrelid = to_regclass('public.' || tc.table_name)
where tc.table_schema = 'public'
order by tc.table_name, tc.constraint_name;

select schemaname, tablename, rowsecurity
from pg_tables
where schemaname = 'public'
order by tablename;

select schemaname, tablename, policyname, roles, cmd, qual, with_check
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

select schemaname, tablename, indexname, indexdef
from pg_indexes
where schemaname = 'public'
order by tablename, indexname;

select event_object_table, trigger_name, action_timing,
       event_manipulation, action_statement
from information_schema.triggers
where trigger_schema = 'public'
order by event_object_table, trigger_name;
