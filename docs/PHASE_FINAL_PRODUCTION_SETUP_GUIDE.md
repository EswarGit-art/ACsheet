# ROOFVERSE AI – Final Production Setup Guide

## 1. Database reconciliation

Use the existing Supabase project only.

Before applying the reconciliation script:

1. Open the existing project SQL Editor.
2. Run `backend/supabase/verification/006_full_schema_inspection.sql`.
3. Confirm:
   - `public.inventory_movements` exists.
   - The intended columns exist.
   - `id` is the primary key.
   - Both foreign keys exist.
   - Existing constraints are compatible.
   - Existing indexes are not contradictory.
4. Run `backend/supabase/consolidated_migrations_006_009.sql`.

The script preserves existing tables and records. It only:

- Creates missing migration 006–007 tables.
- Enables RLS.
- Creates or replaces helper functions.
- Recreates known policies.
- Creates missing indexes.
- Creates missing updated-at triggers.

Do not rerun migrations 001–005.

## 2. Owner account setup

In Supabase Authentication:

1. Open **Authentication > Users**.
2. Add the owner user securely.
3. Use an owner-controlled email address.
4. Set a strong temporary password through Supabase or invite flow.
5. Require the owner to change it according to the selected auth flow.
6. Copy the new Auth user UUID.
7. Run this SQL with the UUID substituted only inside the SQL editor:

```sql
insert into public.admin_profiles (
    id,
    full_name,
    email,
    role,
    is_active
)
values (
    '<AUTH_USER_UUID>',
    'A. Marimuthu',
    '<OWNER_EMAIL>',
    'owner',
    true
)
on conflict (id) do update
set full_name = excluded.full_name,
    email = excluded.email,
    role = 'owner',
    is_active = true,
    updated_at = timezone('utc', now());
```

Do not place the password or owner email in repository files.

## 3. Local backend environment

Create `backend/.env` from `backend/.env.example`.

Set values locally:

```text
APP_ENV=development
CORS_ORIGINS=http://localhost:5173,http://localhost:5174
DATABASE_URL=<SUPABASE_POSTGRES_CONNECTION_URL>
SUPABASE_URL=<SUPABASE_PROJECT_URL>
SUPABASE_ANON_KEY=<SUPABASE_ANON_KEY>
SUPABASE_SERVICE_ROLE_KEY=<SUPABASE_SERVICE_ROLE_KEY>
GROQ_API_KEY=<GROQ_API_KEY>
GROQ_MODEL=<VERIFIED_GROQ_MODEL>
```

The service-role key and Groq key belong only in the backend environment.

Never place them in Vite variables or source code.

Run:

```powershell
cd E:\PR\ACSheet\ROOFVERSE-AI\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

## 4. Render backend environment

Configure these variables in the Render service dashboard:

```text
APP_ENV=production
CORS_ORIGINS=https://roofverse.com,https://www.roofverse.com
DATABASE_URL
SUPABASE_URL
SUPABASE_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY
GROQ_API_KEY
GROQ_MODEL
```

Render start command:

```text
cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Health path:

```text
/health
```

## 5. Customer Vercel project

Set:

```text
VITE_API_BASE_URL=https://api.roofverse.com
VITE_APP_NAME=ROOFVERSE AI
```

No Supabase, service-role or Groq secret belongs in this project.

## 6. Admin Vercel project

Set:

```text
VITE_API_BASE_URL=https://api.roofverse.com
VITE_APP_NAME=ROOFVERSE ADMIN
```

No database password, service-role key or Groq key belongs here.

## 7. Groq

In the Groq console:

1. Create or use an authorized API key.
2. Store it only as `GROQ_API_KEY` in the backend environment.
3. Select and test an available hosted model.
4. Set `GROQ_MODEL` to that exact model name.
5. Call `/api/ai/chat` only after the backend is configured.

The assistant currently uses database category and product records as factual context.
It must not answer from unavailable facts.

## 8. Custom-domain routing

Customer domain:

- `roofverse.com`
- `www.roofverse.com`

Admin path:

- `roofverse.com/admin`

API subdomain:

- `api.roofverse.com`

Cross-domain routing requires DNS and Vercel/Render configuration. The existing
Vercel SPA rewrites support direct React routes.

For the admin `/admin` path on a custom domain, the deployment architecture
must route that path to the admin Vercel project. This cannot be inferred
from two independent Vercel projects alone.

## 9. Production verification

After values are configured:

1. Check `/health`.
2. Check `/health/config`.
3. Check `/health/database`.
4. Login as the owner.
5. Call `/api/auth/me`.
6. Test category create/read/update.
7. Test product create/read/update.
8. Test one inventory movement.
9. Test one real quotation with a verified product price.
10. Verify RLS with anon and authenticated contexts.
11. Test `/api/ai/chat` with a published product fact.
12. Verify frontend routes and mobile layouts.
