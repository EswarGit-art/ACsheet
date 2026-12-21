# ROOFVERSE AI – One-Time External Production Setup

This guide is the only owner setup list. No database migration or deployment
will be executed until the owner completes the external actions and authorizes
the production step.

## 1. Supabase database review

Use the existing Supabase project. Do not create another project or database.

Run these read-only scripts in the Supabase SQL Editor:

1. `backend/supabase/verification/ROOFVERSE_READONLY_CONNECTION_CHECK.sql`
2. `backend/supabase/verification/006_full_schema_inspection.sql`
3. `backend/supabase/verification/006_009_live_reconciliation.sql`
4. `backend/supabase/verification/ROOFVERSE_LIVE_SCHEMA_AUDIT.sql`

Do not execute:

- `consolidated_migrations_006_009.sql`
- Migration 010
- Any migration until the live output is reviewed

## 2. Owner account

In Supabase Authentication:

1. Invite or create the owner account.
2. Let A. Marimuthu set the password in Supabase's secure flow.
3. Copy only the generated Auth UUID.
4. Insert the matching owner profile using:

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

Do not provide passwords or Auth secrets in chat.

## 3. Backend environment

Create `backend/.env` locally only if local API testing is needed.

Required backend variables:

```text
APP_ENV
CORS_ORIGINS
DATABASE_URL
SUPABASE_URL
SUPABASE_ANON_KEY
```

Optional or feature-specific backend variables:

```text
SUPABASE_SERVICE_ROLE_KEY
GROQ_API_KEY
GROQ_MODEL
```

Do not configure `JWT_SECRET_KEY`: the current backend validates Supabase Auth
tokens through Supabase.

Run:

```powershell
cd E:\PR\ACSheet\ROOFVERSE-AI\backend
python scripts\validate_environment.py
```

The validator prints only variable names and missing status.

## 4. Render

Create or open the existing Render web service.

Use:

- Root directory: repository root
- Build command: `cd backend && pip install -r requirements.txt`
- Start command: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check: `/health`

Set backend environment variables:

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

The service-role and Groq keys must never be added to Vercel.

## 5. Customer Vercel

Root directory:

```text
customer-frontend
```

Environment variables:

```text
VITE_API_BASE_URL=https://api.roofverse.com
VITE_APP_NAME=ROOFVERSE AI
```

Build:

```text
npm run build
```

Output:

```text
dist
```

## 6. Admin Vercel

Root directory:

```text
admin-frontend
```

Environment variables:

```text
VITE_API_BASE_URL=https://api.roofverse.com
VITE_APP_NAME=ROOFVERSE ADMIN
```

Build:

```text
npm run build
```

Output:

```text
dist
```

## 7. Groq

1. Create or use an authorized Groq API key.
2. Store it only in Render as `GROQ_API_KEY`.
3. Set `GROQ_MODEL` to an explicitly available model.
4. Do not add Groq credentials to frontend projects.
5. Verify `/api/ai/chat` after database and product context is configured.

## 8. Custom domain and DNS

Configure:

- `roofverse.com` to the customer Vercel project
- `www.roofverse.com` to the customer project or canonical redirect
- `api.roofverse.com` to Render

For `/admin`, do not assume two Vercel projects share the path.

Use one of these supported routing approaches:

1. Reverse-proxy or CDN route `/admin/*` to the admin Vercel project.
2. A custom-domain rewrite in the selected DNS/Vercel routing layer.
3. A separate host such as `admin.roofverse.com` before `/admin` routing is
   fully prepared.

DNS changes must be made only in the existing provider account.

## 9. Production verification

After values are configured and migration reconciliation is approved:

1. Verify `/health`.
2. Verify `/health/config`.
3. Verify `/health/database`.
4. Login as the owner.
5. Verify `/api/auth/me`.
6. Verify logout and invalid/expired token rejection.
7. Run category and product CRUD.
8. Run inventory movement verification.
9. Run quotation generation.
10. Run quotation status updates.
11. Run order/payment status updates.
12. Run RLS checks.
13. Run Groq response verification.
14. Verify customer and admin builds and routing.

Use read-only SQL for database checks until data-changing tests are explicitly
authorized.
