-- Staging-only authorization tests.
-- Run each context with a real temporary Supabase Auth user in the staging project.
-- Roll back test changes after each test.

-- 1. Catalog view: verify profile and policy objects before context tests.
select id, full_name, email, role, is_active
from public.admin_profiles
order by created_at;

select policyname, cmd, roles, qual, with_check
from pg_policies
where schemaname = 'public'
  and tablename = 'admin_profiles'
order by policyname;

-- 2. Normal authenticated user: execute as that user's JWT.
-- Expected: INSERT on admin_profiles is denied.
-- Expected: UPDATE of role or is_active is denied.
-- Expected: SELECT of other admin profiles is denied.

-- 3. Active admin:
-- Expected: normal business table access works according to migration 008.
-- Expected: profile role/status changes are denied.

-- 4. Active owner:
-- Expected: authorized profile INSERT and UPDATE may work.
-- Expected: role/status changes are allowed only through owner authorization.

-- 5. Inactive admin:
-- Expected: admin helper functions return false.
-- Expected: admin business policies deny access.

-- 6. Anon:
-- Expected: sensitive tables return no rows.
-- Expected: active public categories/products only return public rows.

-- No fake or real credential values are included here.
