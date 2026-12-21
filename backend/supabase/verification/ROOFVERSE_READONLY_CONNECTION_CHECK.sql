-- Read-only Supabase connection verification.
-- Run in the existing OMKARA STEEL ROOFING production SQL Editor.

select
    current_database() as database_name,
    current_user as database_user,
    inet_server_addr() as server_address,
    inet_server_port() as server_port,
    version() as postgres_version;

select count(*) as public_table_count
from information_schema.tables
where table_schema = 'public';

select
    table_name,
    column_name,
    data_type,
    is_nullable
from information_schema.columns
where table_schema = 'public'
  and table_name in (
      'admin_profiles','categories','products','customers','quotations',
      'quotation_items','orders','order_items','inventory_movements',
      'business_settings'
  )
order by table_name, ordinal_position;
