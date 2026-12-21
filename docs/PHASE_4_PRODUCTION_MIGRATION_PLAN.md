# Phase 4 – Production Migration Safety Plan

## 1. Scope and Evidence Boundary

This document prepares migration `010_security_hardening.sql` for a future
manual Supabase deployment. It does not execute SQL, connect to Supabase,
modify database records, or modify migration files.

The live database is described as the final production database. Therefore,
this migration must be treated as high risk until live object checks and a
verified backup are complete.

## 2. Migration 010 Statements Reviewed

### 2.1 Admin profile policies

Migration 010 removes these policies:

- `Active admins update their profile`
- `Active owners update admin profiles`
- `Active owners insert admin profiles`

It recreates owner-only profile insert and update policies using
`public.is_active_owner()`.

Source: [010_security_hardening.sql lines 6–22](/E:/PR/ACSheet/ROOFVERSE-AI/backend/supabase/migrations/010_security_hardening.sql:6)

The profile authorization trigger protects `role` and `is_active` changes.

Source: [010_security_hardening.sql lines 25–64](/E:/PR/ACSheet/ROOFVERSE-AI/backend/supabase/migrations/010_security_hardening.sql:25)

### 2.2 Inventory synchronization

The migration creates:

- `public.prepare_inventory_movement`
- `public.apply_inventory_movement`
- `public.guard_direct_product_stock_update`
- `prepare_inventory_movement` trigger
- `apply_inventory_movement` trigger
- `guard_direct_product_stock_update` trigger

Source: [010_security_hardening.sql lines 70–196](/E:/PR/ACSheet/ROOFVERSE-AI/backend/supabase/migrations/010_security_hardening.sql:70)

The BEFORE INSERT trigger locks the product, calculates stock and writes movement
snapshot values. The AFTER INSERT trigger updates product stock.

### 2.3 Constraint changes

Migration 010:

- Removes `inventory_quantity_positive` if it exists.
- Adds `inventory_quantity_nonnegative`.
- Adds `inventory_movement_reason_not_blank` if it does not exist.

Source: [010_security_hardening.sql lines 210–249](/E:/PR/ACSheet/ROOFVERSE-AI/backend/supabase/migrations/010_security_hardening.sql:210)

These statements are guarded, but `ALTER TABLE` still has lock and validation
implications.

## 3. Dependencies on Migrations 001–009

Migration 010 requires the following live objects:

| Dependency | Required object |
|---|---|
| Migration 001 | `public.admin_profiles` |
| Migration 002 | `public.categories`, `public.products`, `products.stock_quantity` |
| Migration 006 | `public.inventory_movements` and original quantity constraint |
| Migration 008 | `public.is_active_admin()`, `public.is_active_owner()` |
| Migration 008 | Existing RLS policies for `admin_profiles` |
| Migration 009 | Existing trigger and function conventions |

Additional runtime dependencies:

- Supabase `auth.uid()` must work in authenticated transaction contexts.
- Supabase `auth.jwt()` must exist and expose `role`.
- The active owner must have a matching row in `admin_profiles`.
- Trigger functions must remain callable by their trigger owner.

No migration 010 statement creates missing base tables or helper functions.

## 4. Existing Objects Modified or Replaced

### Policies

The migration removes and recreates:

- `"Active admins update their profile"`
- `"Active owners update admin profiles"`
- `"Active owners insert admin profiles"`

Source: [008_enable_rls.sql lines 133–151](/E:/PR/ACSheet/ROOFVERSE-AI/backend/supabase/migrations/008_enable_rls.sql:133)

The security-correct change is to remove the active-admin self-update policy.

### Functions

Migration 010 replaces or creates:

- `public.guard_admin_profile_authorization`
- `public.prepare_inventory_movement`
- `public.apply_inventory_movement`
- `public.guard_direct_product_stock_update`

### Triggers

Migration 010 replaces:

- `guard_admin_profile_authorization`
- `prepare_inventory_movement`
- `apply_inventory_movement`
- `guard_direct_product_stock_update`

It drops each trigger by name before recreation. It does not drop or recreate
the historical `set_updated_at` triggers.

### Constraints

Migration 010 drops `inventory_quantity_positive` if found.

It conditionally adds:

- `inventory_quantity_nonnegative`
- `inventory_movement_reason_not_blank`

It does not alter existing data values.

## 5. Lock and Interruption Analysis

The migration is small in object count but not risk-free.

### Policy changes

Dropping and creating policies requires locks on `admin_profiles`.
The lock duration should be short, but active profile requests may queue if the
relation is busy.

### Trigger changes

Dropping and creating triggers requires table locking on:

- `admin_profiles`
- `inventory_movements`
- `products`

`CREATE TRIGGER` may take ShareRowExclusiveLock and block concurrent writes to
the target table until the statement completes.

### Constraint changes

Dropping and adding inventory constraints requires DDL locks on
`inventory_movements`.

Adding `inventory_quantity_nonnegative` and
`inventory_movement_reason_not_blank` validates existing rows and may require
a table scan. `ALTER TABLE ADD CONSTRAINT` can block reads and writes while
applying and validating the constraint.

If many historical inventory movements exist, the constraint operations may take
longer and hold stronger locks.

### Runtime behavior

After trigger installation, every inventory movement insert will lock the
product row before calculating stock.

This is deliberate concurrency control but can cause application waits if many
movement inserts target the same product.

## 6. Rollback Limitations

Migration 010 is not fully reversible with a metadata-only rollback.

After deployment, rollback must:

1. Drop the three inventory triggers.
2. Drop the profile authorization trigger.
3. Restore the previous profile policies.
4. Remove or preserve migration-010 constraint changes depending on existing
   inventory rows.
5. Recreate or remove migration-010 functions.

Inventory rollback is especially limited:

- Removing the synchronization triggers does not rewrite or reconcile
  inventory_movements or product stock history.
- If movement rows were inserted while migration 010 was active, stock values
  may already have been synchronized.
- Removing triggers does not reverse synchronized stock.
- Re-adding the old positive quantity constraint may fail if adjustment rows
  with zero or nonpositive quantities exist.
- Restoring the old broad profile UPDATE policy would reintroduce the
  privilege-escalation risk.

Therefore, rollback should restore the known-secure previous policy state
described in migration 008, not the broad unsafe profile behavior. A full
inventory rollback requires explicit row reconciliation and operator approval.

## 7. Data Preservation

Migration 010 is designed not to update existing business rows directly.

It can change catalog metadata, trigger behavior and constraints, but it does
not contain:

- Product updates
- Category updates
- Customer updates
- Quotation updates
- Order updates
- Existing inventory movement updates
- Business setting updates
- Test data inserts

The migration does perform future movement-trigger stock synchronization only
when an inventory movement is inserted after deployment.

Existing stock values and movement history are not backfilled or rewritten.

Before applying, snapshot row counts and key stock totals. After applying,
confirm those snapshots are unchanged apart from future approved operations.

## 8. Pre-Migration Read-Only Verification

Run these checks only in Supabase SQL Editor or an approved read-only database
session. Do not print credentials.

```sql
-- Verify required base tables
select table_name
from information_schema.tables
where table_schema = 'public'
  and table_name in (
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
order by table_name;

-- Verify authorization helpers
select proname, prosecdef, proconfig
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and proname in ('is_active_admin', 'is_active_owner')
order by proname;

-- Verify active owner identity
select id, full_name, email, role, is_active
from public.admin_profiles
where role = 'owner'
  and is_active = true;

-- Snapshot profile policy state
select policyname, cmd, roles, qual, with_check
from pg_policies
where schemaname = 'public'
  and tablename = 'admin_profiles'
order by policyname;

-- Snapshot existing migration-010 trigger names
select event_object_table, trigger_name, action_timing,
       event_manipulation, action_statement
from information_schema.triggers
where trigger_schema = 'public'
  and trigger_name in (
      'guard_admin_profile_authorization',
      'prepare_inventory_movement',
      'apply_inventory_movement',
      'guard_direct_product_stock_update'
  )
order by event_object_table, trigger_name;

-- Snapshot inventory constraints
select conname, pg_get_constraintdef(oid) as definition
from pg_constraint
where conrelid = 'public.inventory_movements'::regclass
order by conname;

-- Snapshot row counts without fabricating data
select
    (select count(*) from public.admin_profiles) as admin_profiles,
    (select count(*) from public.categories) as categories,
    (select count(*) from public.products) as products,
    (select count(*) from public.customers) as customers,
    (select count(*) from public.quotations) as quotations,
    (select count(*) from public.quotation_items) as quotation_items,
    (select count(*) from public.orders) as orders,
    (select count(*) from public.order_items) as order_items,
    (select count(*) from public.inventory_movements) as inventory_movements,
    (select count(*) from public.business_settings) as business_settings;

-- Detect current negative-stock or malformed movement records
select id, movement_type, quantity, previous_quantity, new_quantity
from public.inventory_movements
where quantity <= 0
   or previous_quantity < 0
   or new_quantity < 0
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

-- Compare latest recorded stock with product stock
select
    p.id,
    p.product_name,
    p.stock_quantity,
    latest.new_quantity as latest_movement_stock
from public.products p
left join lateral (
    select m.new_quantity
    from public.inventory_movements m
    where m.product_id = p.id
    order by m.created_at desc, m.id desc
    limit 1
) latest on true
where latest.new_quantity is distinct from p.stock_quantity;
```

## 9. Backup and Recovery

Before any production action:

1. Open Supabase project backup settings.
2. Confirm point-in-time recovery is available and enabled.
3. Record the planned migration start time and recovery window.
4. Create or confirm a recent database backup and test that it is restorable.
5. Export read-only schema metadata and policy snapshots.
6. Record row counts and inventory/stock snapshots.
7. Confirm a database restore test can be performed outside the live execution
   window if needed.
8. Confirm the service-role key remains outside frontend code and local chat.

Do not use the migration as a database backup substitute.

If PITR or a verified backup is unavailable, migration 010 must remain NO-GO.

## 10. Production Execution Sequence

### Phase A – Stop direct stock changes

Before migration:

1. Identify every application or manual process that can update
   `products.stock_quantity`.
2. Confirm those processes will use inventory movements or be paused.
3. Verify no scheduled inventory sync is running during the migration window.
4. Confirm active owner identity exists.

### Phase B – Precheck

1. Run all pre-migration read-only queries.
2. Confirm required tables, policies and helper functions exist.
3. Confirm no migration-010 trigger names are unexpectedly duplicated.
4. Confirm no existing negative or malformed movement data is present.
5. Confirm backup and PITR status.
6. Record application API and admin status.

### Phase C – Controlled deployment

1. Use the Supabase SQL Editor or an approved migration runner.
2. Submit migration 010 once in the maintenance window.
3. Wrap execution in the migration transaction; do not partially apply pieces.
4. Do not rerun migration statements ad hoc after partial failure.
5. Keep database and application monitoring open.

### Phase D – Immediate postcheck

1. Run all post-migration read-only queries.
2. Confirm trigger names are unique.
3. Confirm policies and RLS states.
4. Confirm the constraint definitions.
5. Confirm existing row counts are unchanged.
6. Confirm no stock values changed as a side effect of migration 010.

### Phase E – Isolated behavior test

If an approved test environment or transaction exists:

1. Test owner profile update authorization.
2. Test normal authenticated profile role-change denial.
3. Test active/admin inventory movement behavior.
4. Test stock-in, stock-out and adjustment calculations.
5. Test negative stock rejection.
6. Test direct stock update rejection.
7. Roll back every test transaction.

Do not insert fake business records into production.

## 11. Post-Migration Read-Only Verification

```sql
-- RLS status
select schemaname, tablename, rowsecurity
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

-- Profile policy verification
select policyname, cmd, roles, qual, with_check
from pg_policies
where schemaname = 'public'
  and tablename = 'admin_profiles'
order by policyname;

-- Migration-010 trigger verification
select event_object_table, trigger_name, action_timing,
       event_manipulation, action_statement
from information_schema.triggers
where trigger_schema = 'public'
  and trigger_name in (
      'guard_admin_profile_authorization',
      'prepare_inventory_movement',
      'apply_inventory_movement',
      'guard_direct_product_stock_update'
  )
order by event_object_table, trigger_name;

-- Function security metadata
select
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
      'guard_admin_profile_authorization',
      'prepare_inventory_movement',
      'apply_inventory_movement',
      'guard_direct_product_stock_update'
  )
order by p.proname;

-- Constraint verification
select conname, contype, pg_get_constraintdef(oid) as definition
from pg_constraint
where conrelid = 'public.inventory_movements'::regclass
order by conname;

-- Row counts after migration
select
    (select count(*) from public.admin_profiles) as admin_profiles,
    (select count(*) from public.categories) as categories,
    (select count(*) from public.products) as products,
    (select count(*) from public.customers) as customers,
    (select count(*) from public.quotations) as quotations,
    (select count(*) from public.quotation_items) as quotation_items,
    (select count(*) from public.orders) as orders,
    (select count(*) from public.order_items) as order_items,
    (select count(*) from public.inventory_movements) as inventory_movements,
    (select count(*) from public.business_settings) as business_settings;

-- Confirm no migration-010 stock changes occurred
select
    p.id,
    p.product_name,
    p.stock_quantity,
    latest.new_quantity as latest_movement_stock
from public.products p
left join lateral (
    select m.new_quantity
    from public.inventory_movements m
    where m.product_id = p.id
    order by m.created_at desc, m.id desc
    limit 1
) latest on true
where latest.new_quantity is distinct from p.stock_quantity;
```

## 12. Required Before GO

The following must all be satisfied:

1. Live database connection and read-only catalog evidence are available.
2. Every 001–009 dependency exists exactly as expected.
3. An active owner profile is confirmed.
4. `auth.uid()` and `auth.jwt()` work in the live project.
5. All migration-010 object names match the live schema.
6. The backup and PITR restore path are verified.
7. The migration SQL parses successfully in the live SQL editor.
8. Existing inventory constraints and triggers are inventoried.
9. No direct application stock update path exists outside the movement trigger.
10. No ongoing inventory writes will conflict with table locks.
11. A live test transaction or isolated test project has passed owner, RLS,
    stock and negative-stock tests.
12. Rollback responsibility and stop criteria are assigned.

## 13. NO-GO Conditions

Migration 010 must not proceed if any of these apply:

- Live database evidence is unavailable.
- The active owner profile cannot be confirmed.
- `auth.jwt()` behavior is not verified.
- Migration 001–009 objects are missing or drifted.
- Backup/PITR is unavailable or unverified.
- Existing direct stock updates are still in use.
- Live inventory rows fail the planned constraint or consistency checks.
- Trigger names or constraints already exist with incompatible behavior.
- The SQL parser reports an error.
- Any required test remains unexecuted.

## 14. Explicit Recommendation

**GO / NO-GO: NO-GO for production**

Migration 010 is not currently cleared for the live OMKARA STEEL ROOFING
database.

The remaining blockers are evidence and deployment conditions, not proof of
malicious intent:

- The live database has not been inspected.
- Live migration-object drift is unknown.
- Backup/PITR status is unknown.
- Active owner identity is not live-verified.
- Inventory trigger behavior is not live-tested.
- No concurrent transaction or lock window test has occurred.

After all required evidence is obtained and the migration is tested in an
isolated environment or approved live test transaction, this recommendation
must be reconsidered in a new deployment review.
