# Phase 4.3 – Supabase Staging Setup Guide

## Purpose

Create a separate staging Supabase project for migrations 001–010 and temporary
security tests. Never use the OMKARA STEEL ROOFING production project for staging
tests.

## Create the staging project

1. Open the authorized Supabase dashboard.
2. Create a new project with a name that clearly includes `ROOFVERSE-AI-STAGING`.
3. Use a separate database password and backup configuration.
4. Do not copy production project credentials.
5. Record project identity only in an approved secret or environment location.
6. Do not place project IDs, URLs or keys in migration files or documentation.

## Project identity check

Before running SQL:

```sql
select
    current_database() as database_name,
    inet_server_addr() as server_address,
    current_user as database_user;
```

Confirm the database identity was intentionally provisioned as staging.
Do not continue if the project name or database cannot be distinguished from
production.

## Migration execution

Run only in this empty staging project:

1. `001_create_admin_profiles.sql`
2. `002_create_categories_products.sql`
3. `003_create_customers.sql`
4. `004_create_quotations.sql`
5. `005_create_orders.sql`
6. `006_create_inventory.sql`
7. `007_create_business_settings.sql`
8. `008_enable_rls.sql`
9. `009_add_indexes_triggers.sql`
10. `010_security_hardening.sql`

Record migration success or exact SQL error after each file.

## Staging environment variables

Copy `backend/.env.staging.example` to a local backend secret file that is
ignored by Git. Fill it only with staging values:

- `APP_ENV=staging`
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`

Never use production values in staging.

## Avoiding accidental production connections

- Start with an allowlist that contains no production URL.
- Compare staging URL and database identity before every session.
- Use separate shell environment names.
- Do not copy `.env.production.example` values into staging.
- Store the service-role key only in backend secret storage.
- Rotate staging credentials if any staging value is accidentally exposed.

## Credential protection

- Never commit `.env`, `.env.local` or `.env.*.local`.
- Never place the service-role key in `VITE_*` variables.
- Never print credentials in SQL editor output or reports.
- Never place credentials in migration SQL.
- Do not use the service-role key for browser or frontend testing.

## Staging completion

The staging project is usable only after migration, RLS, admin, inventory,
rollback and recovery tests are recorded. Production remains NO-GO until this
evidence exists.
