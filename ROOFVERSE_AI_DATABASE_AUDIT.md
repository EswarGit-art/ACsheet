# ROOFVERSE AI – Database Audit

## Status

- Locally verified: migration files and read-only SQL scripts
- Live verified: none
- Blocked: Supabase database access and credentials

## Existing evidence

The live table and foreign keys observed:

- `public.inventory_movements`
- `inventory_movements_created_by_fkey`
- `inventory_movements_product_id_fkey`

Migration 006–009 completeness is not established.

## Required live action

Run the read-only audit scripts in the existing Supabase project:

- `ROOFVERSE_READONLY_CONNECTION_CHECK.sql`
- `006_full_schema_inspection.sql`
- `006_009_live_reconciliation.sql`
- `ROOFVERSE_LIVE_SCHEMA_AUDIT.sql`

No migration or reconciliation script should be executed until results are reviewed.
