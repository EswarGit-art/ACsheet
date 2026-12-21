# Phase 4.1 – Database Security Hardening Report

## 1. Root Cause

Migration `008_enable_rls.sql` allowed active admins to update their own
`admin_profiles` row. The same policy checked authorization dynamically and did
not protect the `role` and `is_active` columns. PostgreSQL RLS cannot restrict
individual columns, so a broad profile UPDATE policy could permit an ordinary
admin to change protected authorization fields.

Inventory migration `006_create_inventory.sql` recorded movement snapshots but
did not synchronize `products.stock_quantity`. It also allowed movement rows to
carry values that were not independently recomputed, which could cause
double-counting or stock drift.

Historical migrations contain some non-idempotent statements:

- `CREATE POLICY` statements are not rerun-safe.
- `CREATE TRIGGER` statements are not rerun-safe.
- Some indexes and functions are safer, but the migration set was designed for
  one-time execution rather than repeated deployment.

## 2. Security Risk

An authenticated admin could potentially update `role` or `is_active` because
the previous self-profile UPDATE policy did not isolate protected columns.

Inventory movements could diverge from product stock, permit direct stock
mutation, or create inconsistent snapshots under concurrent updates.

## 3. Proposed Correction

The forward-only migration `010_security_hardening.sql`:

- Removes the broad active-admin profile UPDATE policy.
- Retains active-owner profile INSERT/UPDATE authorization.
- Keeps active profiles readable by their own authenticated user.
- Adds a trigger that prevents ordinary users from changing `role` or
  `is_active`.
- Adds a trigger that locks and synchronizes the product row during inventory
  movement insertion.
- Prevents direct product stock updates outside the inventory synchronization
  trigger.
- Prevents negative stock for stock additions, reductions and adjustments.
- Uses a row lock so concurrent movement transactions are serialized.
- Sets movement snapshot fields from the locked product state.
- Keeps movement and stock updates in the same database transaction.

## 4. Inventory Behavior

The database defines the following behavior:

- `stock_in`: `new_quantity = previous_quantity + quantity`
- `stock_out`: `new_quantity = previous_quantity - quantity`
- `adjustment`: `new_quantity = quantity`

For adjustments, `quantity` represents the final target stock value rather than
a signed delta.

Stock-out and adjustment operations that would result in negative stock raise
an exception and roll back the movement transaction.

Concurrent operations lock the product row before reading and updating stock,
preventing lost updates.

Direct updates to `products.stock_quantity` raise an exception unless the
update is executed by the inventory synchronization trigger. The transaction
setting used by the synchronization trigger is local to the database transaction.

## 5. Migration Idempotency

The new migration is designed for safe rerun:

- Policies are removed with `DROP POLICY IF EXISTS` before recreation.
- Triggers are removed with `DROP TRIGGER IF EXISTS` before recreation.
- Functions use `CREATE OR REPLACE`.
- Indexes retain `IF NOT EXISTS` behavior.
- The reason constraint is created through a catalog guard.

Historical migrations `001` through `009` are not rewritten. They remain the
record of the original deployed schema.

The historical migration set still contains rerun limitations:

- `CREATE POLICY` is not rerun-safe.
- `CREATE TRIGGER` is not rerun-safe.
- Table constraints in `CREATE TABLE IF NOT EXISTS` may not be added if the
  historical table already exists.

Future migrations must be forward-only and applied once.

## 6. Files Changed

Created:

- `backend/supabase/migrations/010_security_hardening.sql`
- `backend/supabase/verification/phase_4_1_security_checks.sql`
- `docs/PHASE_4_1_SECURITY_HARDENING_REPORT.md`

No existing migration file was overwritten.

No frontend, backend application, customer, admin or database record was
modified.

## 7. SQL Changes Prepared

### Admin authorization

- Dropped the broad active-admin profile UPDATE policy.
- Added owner-only profile INSERT and UPDATE policies.
- Added a trigger defending `role` and `is_active`.
- Retained profile SELECT ownership for active admins.

### Inventory synchronization

- Added a BEFORE INSERT inventory trigger.
- Added an AFTER INSERT inventory trigger.
- Added a product stock guard trigger.
- Added a safe optional movement-reason constraint.

## 8. Verification Script

`backend/supabase/verification/phase_4_1_security_checks.sql` contains
read-only checks for:

- RLS status
- Policies
- SECURITY DEFINER functions
- Triggers
- Indexes
- Foreign keys
- Table constraints
- Movement consistency
- Negative stock records
- Latest movement-to-stock consistency

The script does not insert, update or delete business data.

## 9. Test Results

Static migration review: completed.

No live SQL test was executed because:

- No Supabase database URL or credentials are configured locally.
- No live Supabase MCP or CLI connection is available.
- No approved test project was available.
- Docker/PostgreSQL validation was unavailable.

No live test result is claimed.

## 10. Remaining Risks

- The migration has not yet been applied to a real Supabase project.
- Live RLS behavior must be tested with an authenticated owner, admin and
  anonymous user.
- An owner identity and matching `admin_profiles` record must already exist
  before owner-only profile operations can be used.
- Inventory movement authorization assumes `auth.uid()` and the active profile
  helper remain intact.
- Service-role inventory operations are allowed in the trigger; the trusted
  backend must remain the only place this credential is used.
- Direct product stock updates are blocked, but bulk or API updates must use
  `inventory_movements` to preserve synchronization.

## 11. Required Approval

The SQL in migration `010_security_hardening.sql` must be reviewed and then
explicitly approved before applying it in Supabase SQL Editor.

No database-changing SQL was executed during Phase 4.1.
