-- Read-only staging schema verification.
-- Run only against the staging project.

select current_database(), current_user;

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
    column_name,
    data_type,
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
