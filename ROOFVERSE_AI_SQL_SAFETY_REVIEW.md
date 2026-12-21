# ROOFVERSE AI – SQL Safety Review

## Review Scope

Reviewed read-only and migration files:

- `backend/supabase/verification/006_full_schema_inspection.sql`
- `backend/supabase/verification/006_009_live_reconciliation.sql`
- `backend/supabase/consolidated_migrations_006_009.sql`
- `006_create_inventory.sql`
- `007_create_business_settings.sql`
- `008_enable_rls.sql`
- `009_add_indexes_triggers.sql`

No SQL was executed and no database object or record was changed.

## Overall Execution Decision

**NO-GO for blind execution**

The consolidated script must not be executed against production until live
catalog results prove exactly which objects are missing or drifted.

The original migration files should not be repeated blindly if migrations
001–005 are known to be applied and migration 006–009 status is uncertain.

## 1. Read-only Inspection SQL

### `006_full_schema_inspection.sql`

**Status: SAFE**

Contains only `SELECT` statements.

Potential warning:

- It casts `public.inventory_movements` through `::regclass` in several queries.
- If the table is absent, those statements fail instead of returning a safe
  inventory-missing result.
- It is still read-only, but it is not a complete existence-safe preflight.

It must be run with migrations 006–009 reconciliation SQL only after confirming
that `public.inventory_movements` exists.

### `006_009_live_reconciliation.sql`

**Status: SAFE**

Contains only catalog `SELECT` queries.

It does not create, alter, drop, insert, update or delete anything.

It can be executed in Supabase SQL Editor for inspection.

It does not itself decide missing versus existing objects. The output must be
compared manually or through separate review logic.

## 2. Consolidated Migration SQL

### Safe statements

These statements are conditionally safe or low-risk because they preserve
existing table and record data:

- `CREATE TABLE IF NOT EXISTS public.inventory_movements`
- `CREATE TABLE IF NOT EXISTS public.business_settings`
- `CREATE UNIQUE INDEX IF NOT EXISTS business_settings_singleton_idx`
- `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`
- `CREATE OR REPLACE FUNCTION public.is_active_admin`
- `CREATE OR REPLACE FUNCTION public.is_active_owner`
- `CREATE OR REPLACE FUNCTION public.set_updated_at`
- `CREATE INDEX IF NOT EXISTS` statements
- Most unique partial index statements

`CREATE TABLE IF NOT EXISTS` has an important limitation:

- If the table exists with drifted or missing columns, constraints or foreign
  keys, it does nothing.
- It does not reconcile existing schema differences.

`CREATE OR REPLACE FUNCTION` replaces function definitions. It is not a data
change, but live function behavior must be inspected before and after.

### Conditional statements

#### Business settings insert

```sql
insert into public.business_settings (...)
select ... where not exists (select 1 from public.business_settings);
```

Classification: **CONDITIONAL**

It inserts verified business settings only when the table is empty.

Safety concerns:

- The table did not previously exist and has no seed requirement conflict.
- If it already has one or more rows, no insert occurs.
- If it contains only an existing singleton, no update occurs.
- It does not overwrite existing settings.

It does not delete or modify existing records.

#### Trigger creation through catalog guard

The consolidated script checks `pg_trigger` and creates missing updated-at
triggers.

Classification: **CONDITIONAL / SAFE**

Potential risk:

- It assumes each target table exists.
- It assumes `public.set_updated_at()` already exists.
- Trigger names can collide on the same table.

The script checks exact trigger names and table OIDs.

#### RLS enable

Classification: **SAFE security action, but operationally sensitive**

`ALTER TABLE ... ENABLE ROW LEVEL SECURITY` can change application behavior
immediately.

It does not disable RLS and does not change existing records.

However, if policies are missing, application access can become blocked until
policies are created.

#### Policy recreation

Classification: **REVIEW REQUIRED**

The script uses:

```sql
drop policy if exists ...
create policy ...
```

Policy recreation is metadata replacement.

Safety concerns:

- It removes existing policy definitions by name.
- It recreates a fixed policy set.
- It can overwrite custom policy behavior with the repository policy.
- It can expose or block access depending on the exact live policy set.

Before execution, compare every live policy name and definition.

Do not use this consolidated script blindly until the policy set is known.

#### Active admin profile update policy removal

The script explicitly drops:

- `Active admins update their profile`

It recreates owner-only insert/update policies.

Classification: **SAFETY-CRITICAL / MANUAL REVIEW**

This is a security improvement, but it may break current admin profile updates.
Profile updates must be owner-authorized after this change.

Before execution:

- Confirm an active owner profile exists.
- Confirm an owner `auth.users` mapping exists.
- Confirm no application currently relies on ordinary admin profile updates.

#### Customer unique indexes

Classification: **CONDITIONAL / VALIDATION RISK**

The script creates partial unique indexes for phone and email.

Before execution, verify existing customer values do not contain duplicates
after trimming or lowercasing.

If duplicates exist, index creation fails and no migration should continue.

The script does not delete duplicates.

## 3. Unsafe Statements

No statement in the consolidated SQL deliberately deletes or truncates data.

The script does not contain:

- `DELETE`
- `TRUNCATE`
- `DROP TABLE`
- `DROP COLUMN`
- `UPDATE` on business data
- `DISABLE ROW LEVEL SECURITY`
- `ALTER TABLE DROP CONSTRAINT`

Potentially unsafe execution patterns:

1. Blind execution with unknown live policies.
2. Blind policy replacement.
3. Blind `CREATE TABLE IF NOT EXISTS` when the table exists with drift.
4. Blind unique-index creation with duplicate customer records.
5. Blinded RLS enablement before required policies are verified.
6. Running the full script before migrations 001–005 dependency verification.

These are risks, not destructive SQL statements.

## 4. Original Migration Safety

### Migration 006

`CREATE TABLE IF NOT EXISTS public.inventory_movements`

Safe for an absent table.

Not sufficient to reconcile an existing table with missing or conflicting:

- Columns
- Primary key
- Foreign keys
- Constraints
- Defaults
- Indexes

If the table already exists, the entire table statement does nothing.

### Migration 007

Creates `business_settings` if absent and inserts verified seed settings only
when the table is empty.

Safe from data overwrite.

It does not reconcile extra or missing columns if the table already exists.

### Migration 008

Creates RLS helper functions and many policies.

Not rerun-safe for policies:

- Original statements use `CREATE POLICY` without `DROP POLICY IF EXISTS`.
- Re-executing 008 in a project with existing policies will fail on duplicate
  policy names.

RLS enablement is idempotent.

It includes the broad admin-profile update policy. Its privilege implication
must be resolved before production use.

### Migration 009

Creates indexes and functions with some rerun protection.

Index statements are mostly rerun-safe.

`CREATE TRIGGER` is not rerun-safe.

Re-executing 009 would fail if triggers already exist.

## 5. Foreign-key Dependencies

Required existing objects:

- `public.products`
- `public.admin_profiles`
- `public.categories`
- `public.customers`
- `public.quotations`
- `public.quotation_items`
- `public.orders`
- `public.order_items`

Inventory foreign keys:

- `inventory_movements.product_id -> products.id`
  - DELETE RESTRICT
- `inventory_movements.created_by -> admin_profiles.id`
  - DELETE SET NULL

The consolidated script assumes migrations 001–005 created all required tables.

Do not execute 006–009 until that dependency check passes.

## 6. Owner Authorization

The consolidated script preserves:

- `is_active_admin()`
- `is_active_owner()`
- Owner-only profile insert/update policy names

It removes the broad active-admin profile update policy.

Before execution:

- Confirm `admin_profiles.id` references `auth.users.id`.
- Confirm exactly one active owner profile exists.
- Confirm owner Supabase Auth UUID matches `admin_profiles.id`.
- Confirm no normal user is marked owner or active admin.

Do not create or modify owner credentials in SQL.

## 7. Exact Safe Execution Order

1. Run read-only [006_full_schema_inspection.sql].
2. Run read-only [006_009_live_reconciliation.sql].
3. Confirm migrations 001–005 dependencies exist.
4. Compare live inventory, business settings and RLS objects.
5. Identify which 006–009 objects are missing.
6. Apply migration 006 only if the inventory table and compatible schema are
   missing or drifted in a known-safe way.
7. Apply migration 007 only if business settings is missing or incomplete.
8. Apply migration 008 only after policy review and owner verification.
9. Apply migration 009 only after index and trigger drift review.
10. Re-run read-only reconciliation checks.
11. Test anon, owner and normal authenticated users.

Do not execute the consolidated script in one blind run until live inspection
results are known.

## 8. Manual Action Required

Manual actions:

- Run read-only inspection in the existing Supabase SQL Editor.
- Review live policy output.
- Review live inventory/business-settings schema.
- Verify no duplicate customer phone or email values.
- Verify active owner exists.
- Backup or PITR snapshot before metadata changes.
- Apply individual, reviewed missing migration statements only.
- Record the exact result of every execution.

No SQL is recommended for execution yet.

## Final Safety Classification

- Schema inspection SQL: **SAFE**
- Live reconciliation SQL: **SAFE**
- Consolidated migration script: **NOT SAFE FOR BLIND EXECUTION**
- Original migration 006: **SAFE IF TABLE IS ABSENT**
- Original migration 007: **SAFE IF TABLE IS ABSENT / EMPTY**
- Original migration 008: **REVIEW REQUIRED**
- Original migration 009: **CONDITIONAL**

**Production execution status: HOLD**
