# Supabase migration setup

The SQL files in `migrations/` define the ROOFVERSE AI PostgreSQL schema.

Apply migrations only after:

1. Creating or authorizing the intended Supabase project.
2. Confirming the project does not already contain an incompatible schema.
3. Opening the Supabase SQL editor or using an authorized Supabase CLI session.

Run the numbered migration files in order from `001` through `009`.
Do not print or commit credential values.

Environment variables are declared in `../.env.example`:

- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`

The service-role key must be used only by a trusted backend environment.
