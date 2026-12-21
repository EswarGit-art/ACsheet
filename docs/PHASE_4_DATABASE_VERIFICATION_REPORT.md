# Phase 4 – Supabase Database Verification Report

## 1. Executive Summary

**Final Phase 4 status: NOT VERIFIED**

All migration files were inspected, but the actual Supabase project was not
available to the local environment. No live database connection credentials,
Supabase URL, anon key, service-role key, or backend `.env` file were configured.
No live table, relationship, RLS, index, trigger, anonymous-access, or
authenticated-admin test was executed.

The migration implementation has been reviewed against the intended schema.
Several security and integrity findings require correction in a new,
forward-only migration before live verification can be considered complete.

**Overall safety result:** The database must not be assumed ready for Phase 5
until the findings below are resolved and live tests are completed.

## 2. Files Inspected

- `backend/.env.example`
- `backend/.gitignore`
- `backend/supabase/README.md`
- `backend/supabase/migrations/001_create_admin_profiles.sql`
- `backend/supabase/migrations/002_create_categories_products.sql`
- `backend/supabase/migrations/003_create_customers.sql`
- `backend/supabase/migrations/004_create_quotations.sql`
- `backend/supabase/migrations/005_create_orders.sql`
- `backend/supabase/migrations/006_create_inventory.sql`
- `backend/supabase/migrations/007_create_business_settings.sql`
- `backend/supabase/migrations/008_enable_rls.sql`
- `backend/supabase/migrations/009_add_indexes_triggers.sql`

## 3. Verification Status Summary

| Area | Status | Evidence |
|---|---|---|
| Migration file inventory | PASS | Nine numbered migration files exist |
| Static table design | WARNING | Tables and columns exist in SQL, but live objects were not queried |
| Relationships | WARNING | Foreign keys are declared; live relationship metadata was not queried |
| Constraints | WARNING | Intended constraints exist; live catalog tests were not executed |
| RLS configuration | WARNING | RLS and policies exist in SQL; live behavior was not tested |
| Indexes | WARNING | Intended indexes exist in SQL; live index metadata was not queried |
| Triggers | WARNING | Updated-at triggers exist in SQL; live trigger behavior was not tested |
| Live connection | NOT VERIFIED | No database URL or credentials were configured |
| Anonymous access | NOT VERIFIED | No live anonymous Supabase request was executed |
| Authorized admin access | NOT VERIFIED | No admin account or live auth context was available |
| Data integrity | NOT VERIFIED | No live records or constraint tests were executed |

## 4. Tables and Intended Columns

The migration files define the following tables:

1. `public.admin_profiles`
2. `public.categories`
3. `public.products`
4. `public.customers`
5. `public.quotations`
6. `public.quotation_items`
7. `public.orders`
8. `public.order_items`
9. `public.inventory_movements`
10. `public.business_settings`

The static migration review found the required fields and relationships defined,
but live column names, nullable flags, defaults, types, and identities remain
NOT VERIFIED.

The business settings migration preloads only the supplied verified values:

- Shop name
- Owner name
- Contact number
- WhatsApp number
- Address

Unknown values remain NULL. No fake product or customer records are inserted.

## 5. Relationships

Declared relationships include:

- `products.category_id -> categories.id`
- `quotations.customer_id -> customers.id`
- `quotation_items.quotation_id -> quotations.id`
- `quotation_items.product_id -> products.id`
- `orders.customer_id -> customers.id`
- `orders.quotation_id -> quotations.id`
- `order_items.order_id -> orders.id`
- `order_items.product_id -> products.id`
- `inventory_movements.product_id -> products.id`
- `inventory_movements.created_by -> admin_profiles.id`
- `admin_profiles.id -> auth.users.id`

Relationship behavior is consistent with the static requirements:

- Historical quotation/order item snapshots use `SET NULL` for products.
- Quotation and order deletion use cascading item deletion.
- Customer deletion is restricted.
- Product category deletion is restricted.
- Admin profile deletion cascades from `auth.users`.

Live foreign-key metadata and ON DELETE/ON UPDATE behavior are NOT VERIFIED.

## 6. Constraint Audit

The migrations contain the following meaningful safeguards:

- UUID primary keys
- Unique category and product slugs
- Unique quotation and order numbers
- Unique partial customer phone and email indexes
- Non-negative product stock and prices
- Positive quotation-item and order-item quantities
- Non-negative quotation, order and item prices
- Valid quotation, order and payment statuses
- Positive inventory movement quantities
- Non-negative inventory quantities
- Nonblank category and product names

Recommended corrections:

1. Quantities in quotation and order items are numeric but have no type-specific
   snapshot-total consistency check.
2. `product_name` in quotation and order items should have a nonblank check.
3. Inventory movement consistency is not enforced across `previous_quantity`,
   `quantity` and `new_quantity`.
4. Product `category_id`, price and specification precision can be tightened if
   business rules later define them.
5. Product and category live constraints should be checked against existing
   manually applied objects.

## 7. RLS Security Audit

RLS is enabled for every sensitive table in migration `008_enable_rls.sql`.

Public reads are explicitly allowed only for active categories and active,
available products.

Sensitive tables have no anonymous SELECT or modification policy:

- Customers
- Quotations
- Quotation items
- Orders
- Order items
- Inventory movements
- Business settings
- Admin profiles

Live RLS behavior was not tested.

### Critical security finding: admin_profiles privilege escalation

The migration grants active admins a policy that allows updating their own
`admin_profiles` row, while a separate owner-only update policy also exists.

An active admin can issue an update against their own row because the policy
WITH CHECK is based on `public.is_active_admin()`, which evaluates from the
`admin_profiles` row. The migration does not prevent the same update from
changing `role` or `is_active`.

This creates a privilege-escalation risk: an active admin could attempt to set
their own role to `owner` or otherwise alter authorization fields.

**Recommended correction:** replace broad profile update grants with owner-only
profile administration and add a safe field-level or application-level rule.
PostgreSQL RLS cannot restrict individual columns, so:

- Owners may update profile rows with a dedicated owner policy.
- The application must not expose role or active-status fields to ordinary
  profile updates.
- Prefer an owner-only RPC or backend service operation for role changes.
- Do not permit active admins to insert or update arbitrary profile rows.

### Security function review

`is_active_admin()` and `is_active_owner()` are SECURITY DEFINER functions with
a fixed, safe search path of `public, pg_temp`.

They do not read a role supplied by the frontend. They read the database profile
matching `auth.uid()`.

Recommended follow-up checks:

- Confirm both functions are `SECURITY DEFINER`, not accidentally recreated
  differently.
- Confirm `anon` and `public` execute permissions remain revoked.
- Confirm no recursive RLS dependency is introduced.
- Confirm `authenticated` receive only the intended execute grants.

## 8. Public Access Review

The public product policy requires:

- `is_active = true`
- `is_available = true`

This is more restrictive than merely active public products and does not expose
inactive or unavailable products.

The public category policy requires `is_active = true`.

No live anonymous request has been executed, so public exposure is NOT VERIFIED.

## 9. Index Verification

The migration defines expected foreign-key and lookup indexes for:

- Products category and slug
- Product active state
- Category slug
- Customer phone and email
- Quotation customer and status
- Order customer and status
- Inventory movement product
- Quotation and order item parent IDs

Unique partial customer indexes provide duplicate protection.

Live catalog, duplicate, or unused-index inspection was not possible.

## 10. Trigger and Function Verification

Migration `009` defines:

- `public.set_updated_at()` with `SECURITY INVOKER`
- Updated-at triggers for profiles, categories, products, customers,
  quotations, orders and business settings

Static review did not identify trigger recursion or a fabricated execution.

Live trigger functions and behavior were not executed.

Inventory movement does not appear to update `products.stock_quantity`
automatically. This is a possible integrity warning: application and database
logic must prevent stock from diverging unless a stock-update trigger or
service transaction is deliberately implemented.

## 11. Migration Quality Findings

### `IF NOT EXISTS` is incomplete

Most tables use `CREATE TABLE IF NOT EXISTS`, but RLS policies use
`CREATE POLICY` without rerun protection. Reapplying migration `008` after
partial setup or against an existing project could fail on duplicate policies.

### Migration rerun behavior

The migrations are not fully idempotent:

- Policies are not guarded.
- Triggers are not guarded.
- Business settings insert is guarded.

A migration runner or verification test should be used in an isolated project
before any production rerun.

### Live object drift

Because manual SQL execution was used, actual objects may differ from the files
if any migration produced partial changes or if tables already existed.

The live catalog must be queried before reporting completion.

## 12. Connection Verification

No live connection details were available:

- No backend `.env` file exists.
- `DATABASE_URL` is not configured locally.
- `SUPABASE_URL` is not configured locally.
- `SUPABASE_ANON_KEY` is not configured locally.
- `SUPABASE_SERVICE_ROLE_KEY` is not configured locally.
- Supabase CLI is not installed.
- No Supabase MCP project connection was available.
- Docker/PostgreSQL command-line validation was unavailable.

Actual credentials must be configured outside chat and terminal output.
The service-role key must never be placed in frontend configuration or printed.

## 13. Recommended Safe Correction

Before Phase 5:

1. Add a new forward-only migration for profile authorization hardening.
2. Remove the active-admin profile update policy or replace it with an owner-only
   policy.
3. Add nonblank checks for quotation and order item product names.
4. Define inventory consistency behavior either through one database transaction,
   a stock-update trigger, or a backend function.
5. Define and enforce total-price consistency for historical line items if that
   is a required business rule.
6. Decide whether public business settings should be readable by anonymous
   visitors.
7. Run migrations in an isolated Supabase test project and capture the resulting
   catalog queries.
8. Test:
   - Anonymous category and product reads
   - Anonymous customer, quotation, order and inventory denial
   - Active owner access
   - Active admin access
   - Inactive admin denial
   - Profile role-change denial
   - Constraint rejection cases
   - Updated-at trigger updates
   - Inventory stock consistency

## 14. Missing Manual Information

Required for live verification:

- Authorized Supabase project URL or direct database connection
- A backend-only environment file with real values, without reporting secrets
- An active owner auth user and matching `admin_profiles` record
- Optional read-only Supabase CLI login or approved MCP connection

The actual project ID, URLs and credentials must not be invented or requested
inside chat or source files.

## 15. Final Status

**Tables:** NOT VERIFIED  
**Columns and types:** NOT VERIFIED  
**Relationships:** NOT VERIFIED  
**Constraints:** NOT VERIFIED  
**RLS:** NOT VERIFIED  
**Indexes:** NOT VERIFIED  
**Triggers:** NOT VERIFIED  
**Anonymous access:** NOT VERIFIED  
**Authorized admin access:** NOT VERIFIED  
**Live connection:** FAIL — credentials and tooling absent

**PHASE 4 – SUPABASE DATABASE SETUP: NOT VERIFIED**

It is not safe to proceed to Phase 5 until the live schema and RLS behavior are
verified and the admin profile privilege-escalation finding is corrected.
