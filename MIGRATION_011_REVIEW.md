# ROOFVERSE AI – Migration 011 Review

## Migration purpose

Migration 011 creates a singleton `public.ai_settings` table with:

- Provider
- Model
- Base URL
- Enabled flag
- RAG enabled flag
- Updated timestamp

## Dependencies

Requires:

- Migration 008 `public.is_active_owner()`
- Supabase Auth
- Existing `public.admin_profiles`

## Recommended status

**NEEDS CHANGES — live database evidence unavailable**

Reasons:

- Live migration 006–009 status is not verified.
- Migration 011 now adds an updated-at trigger but still must be checked against
  live migration 008 and existing object names.
- Migration 011 has no `updated_at` trigger.
- AI secrets are correctly not stored in this table, but the provider/base
  model settings should be validated against live application configuration.
- The table is not referenced by backend code; provider configuration currently
  uses environment variables.
- Duplicate singleton/index checks must run against live schema.
- Migration 011 should not be applied until migrations 006–009 and owner profile
  policy are verified.

## Safety

No existing table or record is modified by migration 011 while it is pending.

Do not apply migration 011 in production until live schema evidence is available.
