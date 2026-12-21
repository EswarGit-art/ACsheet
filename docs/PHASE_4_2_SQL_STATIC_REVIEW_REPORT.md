# Phase 4.2 – SQL Static Security Review Report

## 1. Scope

Reviewed files:

- `backend/supabase/migrations/010_security_hardening.sql`
- `backend/supabase/verification/phase_4_1_security_checks.sql`
- `docs/PHASE_4_1_SECURITY_HARDENING_REPORT.md`

No live SQL, Supabase API call, credential check or database modification was
performed.

## 2. Executive Summary

The initial review identified a SQL migration and one migration correction
needed before safe manual submission.

Corrections made locally:

- Added a trigger test to prevent an authenticated user from inserting an
  admin profile without owner authorization.
- Added service-role handling for trusted administrative operations.
- Added positive quantity checks for stock-in and stock-out.
- Allowed zero-valued stock adjustments while preventing negative stock.
- Replaced the original positive inventory movement constraint when present.
- Revoked direct execution of trigger-only functions.
- Strengthened direct-stock-update protection using trigger nesting and a
  transaction-local marker.

**Migration 010 is safe to submit for manual Supabase execution only after
final review.** It has not been executed or live-validated.

## 3. Review Findings

### 3.1 SQL Syntax

**Status: WARNING**

Migration 010 uses standard PostgreSQL/Supabase constructs:

- `DROP POLICY IF EXISTS`
- `CREATE POLICY`
- `CREATE OR REPLACE FUNCTION`
- `CREATE TRIGGER`
- `DROP TRIGGER IF EXISTS`
- `ALTER TABLE`
- `DO` blocks
- `REGCLASS` constraint lookup
- `auth.uid()` and `auth.jwt()`

The static syntax review found no remaining structurally invalid statement.
However, Supabase/PostgreSQL live parsing and role resolution have not been
executed. Live parser verification remains required.

### 3.2 Admin Profile Privilege Escalation

**Status: PASS, with live test requirement**

The broad `"Active admins update their profile"` policy is removed.

Remaining profile privileges:

- The owner-only INSERT policy requires `is_active_owner()`.
- The owner-only UPDATE policy requires `is_active_owner()`.
- The profile authorization trigger blocks authenticated role or active-status
  changes unless the actor is an active owner or trusted service role.
- A normal authenticated user has no profile INSERT policy.
- The previous broad admin UPDATE policy is dropped.

Owner authorization comes from `admin_profiles` matching `auth.uid()`, and
`is_active_owner()` is SECURITY DEFINER with a fixed search path.

Live tests are still required to prove owner/admin/inactive/normal-user behavior.

### 3.3 Owner Authorization Bypass

**Status: PASS, with live test requirement**

The owner-only policy and trigger both call `is_active_owner()`.

They do not trust a frontend role claim. The active owner record is read from
the database.

The trigger permits service-role/authentication infrastructure operations.
This is appropriate only if the service-role key remains backend-only.

### 3.4 SECURITY DEFINER Functions

**Status: PASS, with live test requirement**

Authorization functions `is_active_admin()` and `is_active_owner()` retain:

- `SECURITY DEFINER`
- Fixed `search_path = public, pg_temp`
- Schema-qualified table access
- Revoked public and anon execute
- Authenticated execute

Trigger-only inventory functions are now revoked from public, anon and
authenticated roles:

- `prepare_inventory_movement`
- `apply_inventory_movement`
- `guard_direct_product_stock_update`
- `guard_admin_profile_authorization`

This prevents ordinary users from invoking trigger helper functions directly
through PostgREST or SQL where permissions are enforced.

The inventory and guard functions remain trigger-executable under their owners.

### 3.5 Inventory Synchronization

**Status: PASS, with live test requirement**

The BEFORE INSERT trigger:

1. Locks the product row with `FOR UPDATE`.
2. Reads the current stock quantity.
3. Calculates the new stock snapshot.
4. Writes `previous_quantity` and `new_quantity`.
5. Sets a transaction-local synchronization marker.

The AFTER INSERT trigger updates `products.stock_quantity` and
`products.updated_at`.

The movement row and stock update are in the same transaction.

### 3.6 Concurrent Inventory Operations

**Status: PASS, with live test requirement**

The `FOR UPDATE` product lock serializes concurrent movement inserts for the
same product.

Under PostgreSQL READ COMMITTED behavior, each waiting transaction should re-read
the newly updated stock after lock acquisition.

No application counter or stale frontend value is used to calculate stock.

### 3.7 Duplicate Trigger Execution

**Status: PASS**

The migration drops prepare, apply and stock guard triggers before recreating
them.

This prevents a rerun of migration 010 from producing duplicate triggers.

Each trigger is attached once per supported event.

Existing inventory movement rows are not rewritten or reprocessed.

### 3.8 Double Counting

**Status: PASS, with live test requirement**

Each newly inserted movement causes one stock synchronization update.

The movement row itself is not updating stock on its own outside the trigger.
The product row is updated once by the AFTER INSERT trigger.

The old migration may leave historical stock inconsistent if product stock was
not maintained by earlier application logic. Migration 010 does not change or
repair existing movement data.

### 3.9 Negative Stock

**Status: PASS, with live test requirement**

The BEFORE trigger calculates stock and raises before the movement insert if:

- A stock-out or stock-in quantity is not positive.
- An adjustment target is negative.
- The resulting stock would be negative.

The original `inventory_quantity_positive` constraint is replaced with a
nonnegative quantity constraint. This allows an adjustment target of zero.

### 3.10 Direct Stock Update Restriction

**Status: PASS, with live test requirement**

Direct authenticated or SQL-editor updates to `stock_quantity` are rejected
unless:

- The JWT role is `service_role`, or
- The update occurs from the inventory synchronization marker at trigger depth
  greater than one.

The trigger nesting and transaction marker must both match. Setting the custom
marker alone from a direct transaction is insufficient.

Service-role operations remain trusted backend operations. This is a deliberate
exception; a service role must never be exposed in frontend code.

### 3.11 Migration 010 Application After 001–009

**Status: WARNING**

Migration 010 assumes:

- `001_create_admin_profiles.sql` created `public.admin_profiles`.
- `002_create_categories_products.sql` created products.
- `006_create_inventory.sql` created inventory movements.
- `008_enable_rls.sql` created `is_active_admin()` and `is_active_owner()`.
- `009_add_indexes_triggers.sql` was applied.
- Supabase exposes `auth.uid()` and `auth.jwt()`.

All assumptions match the supplied migration set.

The migration does not alter existing product, movement or settings records.
It only changes policies, constraints and trigger/function objects.

Live parser, permissions and trigger behavior are still required.

### 3.12 Rerun Safety

**Status: PASS**

Migration 010 uses:

- `DROP POLICY IF EXISTS`
- `DROP TRIGGER IF EXISTS`
- `CREATE OR REPLACE FUNCTION`
- Guarded constraint creation
- Guarded constraint replacement
- One-time policy recreation

The migration can be rerun without creating duplicate policies or triggers.

One caveat: rerunning migration 010 after a partial application is safe only if
the original 001–009 objects exist and no objects have been renamed.

### 3.13 Verification SQL

**Status: PASS**

The verification script contains read-only catalog queries for:

- RLS status
- Policies
- Function security metadata
- Trigger metadata
- Indexes
- Foreign keys
- Table constraints
- Historical inventory inconsistencies

No `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `DROP`, `CREATE`, `ALTER`,
`GRANT` or `REVOKE` statement exists in the verification script.

The foreign-key query is structurally valid, though its live output may contain
only one row per constraint because it joins on constraint name and schema.

The inventory consistency query is appropriate for historical review but does
not replay every movement in chronological order. It should be supplemented
with a full movement replay in a transaction-capable test environment.

## 4. Corrections Prepared

The following local corrections were made to migration 010:

1. Replaced broad profile update authorization with owner-only policies.
2. Added profile INSERT and role/status trigger protection.
3. Added trusted service-role handling.
4. Revoked direct execution of trigger helper functions.
5. Added positive quantity validation for stock-in and stock-out.
6. Allowed zero stock adjustments.
7. Replaced the original quantity-positive constraint with a nonnegative
   constraint.
8. Added trigger nesting and transaction marker checks to direct stock guards.

No existing historical migration file was modified.

## 5. Remaining Static Risks

The following items remain NOT VERIFIED:

- Live PostgreSQL parser acceptance.
- `auth.jwt()` availability and claim shape in the target project.
- Trigger nesting depth behavior with Supabase/PostgreSQL configuration.
- Live RLS behavior under owner, admin, inactive-admin and anon contexts.
- Service-role behavior.
- Historical stock consistency.
- Constraint-name collision or existing manual object drift.
- Full inventory replay behavior under concurrent transactions.

## 6. Final Classification

| Area | Status |
|---|---|
| Migration syntax | WARNING |
| Admin profile privilege escalation | PASS |
| Owner-only bypass protection | PASS |
| SECURITY DEFINER configuration | PASS |
| Inventory synchronization | PASS |
| Transaction safety | PASS |
| Concurrent operations | PASS |
| Duplicate trigger risk | PASS |
| Negative-stock protection | PASS |
| Direct stock restrictions | PASS |
| Migration 010 after 001–009 | WARNING |
| Rerun safety | PASS |
| Verification SQL | PASS |
| Live database verification | NOT VERIFIED |

## 7. Submission Decision

**Migration 010 is safe to submit for manual Supabase execution**, provided:

- The migration is reviewed in the Supabase SQL editor.
- The target project has migrations 001–009 installed.
- The authorized owner profile already exists.
- A live test project or approved test transaction is used before production.
- The service-role key remains backend-only.

No SQL was executed and no database data was changed.
