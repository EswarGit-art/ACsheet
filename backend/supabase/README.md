# Supabase migration setup

The SQL files in `migrations/` define the ROOFVERSE AI PostgreSQL schema.

Apply migrations only after:

1. Creating or authorizing the intended Supabase project.
2. Confirming the project does not already contain an incompatible schema.
3. Opening the Supabase SQL editor or using an authorized Supabase CLI session.

The numbered migration files currently run from `001` through `016`. Before
applying them to an existing project, run the owner-only admin **Production
schema check** and compare the reported tables and columns with the migration
files. Apply only migrations confirmed missing, in numerical order; do not
blindly replay migrations against production or assume the migration ledger is
complete.

The schema check's `missing_migrations` list is a starting point, not permission
to apply SQL automatically. Review the matching migration and confirm its
prerequisites and existing database objects first. Do not print or commit
credential values.

Environment variables are declared in `../.env.example`:

- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`

The service-role key must be used only by a trusted backend environment.
