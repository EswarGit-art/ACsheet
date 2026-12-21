-- Read-only staging RLS verification.
-- Run only against the staging project.

select schemaname, tablename, rowsecurity
from pg_tables
where schemaname = 'public'
order by tablename;

select schemaname, tablename, policyname, permissive, roles, cmd, qual, with_check
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

select p.proname, p.prosecdef, p.proconfig,
       pg_get_userbyid(p.proowner) as owner
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and p.proname in (
      'is_active_admin',
      'is_active_owner',
      'guard_admin_profile_authorization',
      'prepare_inventory_movement',
      'apply_inventory_movement',
      'guard_direct_product_stock_update'
  )
order by p.proname;
