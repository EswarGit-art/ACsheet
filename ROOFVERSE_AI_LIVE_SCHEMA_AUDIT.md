# ROOFVERSE AI – Live Supabase Schema Audit

## Audit status

**LIVE DATABASE: NOT VERIFIED**

No live Supabase credentials or database connection were available locally.
No SQL has been executed and no database objects or records have been changed.

The only live evidence currently available is that `inventory_movements`
exists and the following two foreign keys have been observed:

- `inventory_movements_created_by_fkey`
- `inventory_movements_product_id_fkey`

Those observations do not establish complete migration 006–009 execution.

## Audit SQL correction

The RLS status query was corrected after Supabase reported:

`ERROR: 42703: column "forcerowsecurity" does not exist`

PostgreSQL exposes RLS flags on `pg_class`, not `pg_tables`.

The corrected query joins `pg_class` with `pg_namespace`:

```sql
select
    n.nspname as schema_name,
    c.relname as table_name,
    c.relrowsecurity as rls_enabled,
    c.relforcerowsecurity as force_rls_enabled
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public'
  and c.relkind = 'r'
order by c.relname;
```

## Read-only audit SQL

Use:

[ROOFVERSE_LIVE_SCHEMA_AUDIT.sql](E:/PR/ACSheet/ROOFVERSE-AI/backend/supabase/verification/ROOFVERSE_LIVE_SCHEMA_AUDIT.sql)

The script contains only `SELECT` statements and catalog queries.
It does not create, alter, drop, insert, update or delete anything.

## Repository-confirmed existing objects

Migrations 001–005 are reported successful by the project status. Migrations
001–005 should not be repeated.

Migration 006 defines:

- `public.inventory_movements`
- UUID primary key
- `product_id` foreign key to `public.products`
- `created_by` foreign key to `public.admin_profiles`
- Movement status and stock constraints

Migration 007 defines:

- `public.business_settings`
- Singleton unique index
- Verified default business settings

Migration 008 defines:

- RLS on ten business tables
- `is_active_admin()` helper
- `is_active_owner()` helper
- Public category and product reads
- Active-admin sensitive-table policies
- Admin-profile read and update policies

Migration 009 defines:

- Table lookup indexes
- `set_updated_at()` function
- Updated-at triggers for core tables

## Live status by migration family

| Area | Repository status | Live status |
|---|---|---|
| Migration 001 admin profiles | Reported applied | NOT VERIFIED |
| Migration 002 categories/products | Reported applied | NOT VERIFIED |
| Migration 003 customers | Reported applied | NOT VERIFIED |
| Migration 004 quotations | Reported applied | NOT VERIFIED |
| Migration 005 orders | Reported applied | NOT VERIFIED |
| Migration 006 inventory | Table and two foreign keys observed | PARTIAL EVIDENCE |
| Migration 007 business settings | Not reported applied | NOT VERIFIED |
| Migration 008 RLS/functions/policies | Not reported applied | NOT VERIFIED |
| Migration 009 indexes/triggers | Not reported applied | NOT VERIFIED |

## Inventory_movements live audit

Existing evidence:

- Table existence is supported by the observed foreign-key catalog rows.
- `inventory_movements_created_by_fkey` exists.
- `inventory_movements_product_id_fkey` exists.

Still unknown:

- Exact columns
- Exact data types and nullability
- UUID primary key
- `movement_type` constraint
- Positive quantity constraint
- Non-negative stock constraints
- Default values
- Indexes
- RLS status
- Existing policies
- Existing triggers
- Existing business rows

The table is not assumed complete.

## Missing object determination

Missing objects cannot be declared until the audit script output is available.

The likely missing-object candidates are:

1. `public.business_settings`
2. Missing RLS enablement on one or more tables
3. Missing `is_active_admin()` helper
4. Missing `is_active_owner()` helper
5. Missing public category/product read policies
6. Missing sensitive-table admin policies
7. Missing owner-profile protection
8. Missing migration 009 indexes
9. Missing migration 009 updated-at triggers
10. Missing inventory constraints or indexes not implied by the two foreign keys

These are candidates, not confirmed findings.

## Security vulnerabilities found in repository SQL

### Critical

The migration 008 policy `"Active admins update their profile"` allows an active
admin to update their own profile.

It does not prevent changing `role` or `is_active`.

This is a privilege-escalation risk. It must not be retained.

Correction:

- Remove `"Active admins update their profile"`.
- Keep active-owner-only profile insert/update policies.
- Add owner/active-status trigger defense if migration 010 is separately
  approved.

### High

Customer, quotation, order, inventory and business-settings tables must have
RLS enabled and no anon policies.

Live policy output is required before this can be marked PASS.

### Medium

The broad `"Active admins manage ..."` policies are `FOR ALL` policies.

They are based on database profile authorization, not a frontend role claim.
This is safer than a frontend role, but the live owner/admin profile must be
checked.

### Medium

Public product reads require `is_active = true AND is_available = true`.

Public category reads require `is_active = true`.

These restrictions are consistent with the intended public exposure.

## Duplicate object risk

Known duplicate risks:

- Re-running migration 008 policies can fail because original policy statements
  use `CREATE POLICY` without drop guards.
- Re-running migration 009 triggers can fail because `CREATE TRIGGER` is not
  rerun-safe.
- Unique customer phone/email indexes can fail if existing duplicate normalized
  values exist.
- Policy names or trigger names can collide with existing custom objects.
- Existing inventory constraints or foreign keys can differ by name or definition.

No duplicate object is confirmed until the live catalog output is available.

## Exact SQL statements for missing objects

Only apply a statement after live inspection proves it is missing.

### Business settings table

```sql
create table if not exists public.business_settings (
    id uuid primary key default gen_random_uuid(),
    shop_name text not null,
    owner_name text,
    contact_number text,
    whatsapp_number text,
    address text,
    opening_hours text,
    delivery_information text,
    payment_information text,
    logo_url text,
    updated_at timestamptz not null default timezone('utc', now())
);

create unique index if not exists business_settings_singleton_idx
    on public.business_settings ((true));
```

Do not insert or update existing settings until live singleton state is reviewed.

### Missing RLS enablement

```sql
alter table public.admin_profiles enable row level security;
alter table public.categories enable row level security;
alter table public.products enable row level security;
alter table public.customers enable row level security;
alter table public.quotations enable row level security;
alter table public.quotation_items enable row level security;
alter table public.orders enable row level security;
alter table public.order_items enable row level security;
alter table public.inventory_movements enable row level security;
alter table public.business_settings enable row level security;
```

Do not execute unless live RLS output confirms missing or partial RLS.

### Missing owner-profile security policy correction

```sql
drop policy if exists "Active admins update their profile" on public.admin_profiles;

drop policy if exists "Active owners insert admin profiles" on public.admin_profiles;
create policy "Active owners insert admin profiles"
    on public.admin_profiles
    for insert
    to authenticated
    with check (public.is_active_owner());

drop policy if exists "Active owners update admin profiles" on public.admin_profiles;
create policy "Active owners update admin profiles"
    on public.admin_profiles
    for update
    to authenticated
    using (public.is_active_owner())
    with check (public.is_active_owner());
```

Only apply after active owner verification.

### Missing indexes

Apply individual missing migration 009 index statements only.

Do not blindly create duplicate customer phone/email indexes if duplicate
normalized values exist.

### Missing updated-at triggers

Apply only exact missing trigger names after confirming target tables exist.

Do not rerun migration 009 against existing matching triggers.

## Recommended execution order

1. Run the live audit SQL and save the exact output.
2. Confirm migrations 001–005 dependencies.
3. Confirm inventory table structure and constraints.
4. Apply only missing migration 007 objects.
5. Remove unsafe profile update policy.
6. Apply missing migration 008 policies individually.
7. Apply missing migration 009 indexes individually.
8. Apply missing migration 009 triggers individually.
9. Re-run the live audit SQL.
10. Test anon, normal authenticated, active admin and active owner access.

Do not execute the consolidated migration script as a blind production run.

## Final status

**LIVE AUDIT: NOT VERIFIED**

**Migration 006: PARTIAL LIVE EVIDENCE ONLY**

**Migration 007: NOT VERIFIED**

**Migration 008: NOT VERIFIED**

**Migration 009: NOT VERIFIED**

**Production modification: NONE**
