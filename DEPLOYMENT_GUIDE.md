# ROOFVERSE AI — Deployment Guide

## 1. Existing Supabase Database (Migrations 001–013)

1. Run read-only schema audit (`backend/supabase/verification/ROOFVERSE_LIVE_SCHEMA_AUDIT.sql`) in the Supabase SQL Editor before applying changes.
2. Verify existing `admin_profiles` owner row (`email`, `full_name`, `role='owner'`, `is_active=true`) and `auth.users` linkage using `backend/scripts/diagnose_admin_auth.py`.
3. Apply `backend/supabase/migrations/013_ecommerce_platform.sql` after authorizing any pending earlier migrations (`010`–`012`). Never reset or delete production tables.
4. Optional media uploads: create a public Supabase Storage bucket named `product-images` (or set `SUPABASE_STORAGE_BUCKET`).

## 2. Render Backend

- Root: repository root
- Build: `cd backend && pip install -r requirements.txt`
- Start: `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health check: `/health`

Required backend environment variables (Render Secret Store):
- `APP_ENV=production`
- `CORS_ORIGINS=https://roofverse.com,https://www.roofverse.com,https://admin.roofverse.com` (set exact deployed customer + admin origins)
- `DATABASE_URL`
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY` (backend-only; accepts the legacy `service_role` JWT or a newer `sb_secret_...` key)
- `BOOTSTRAP_SECRET` (backend-only!)

The backend sends legacy JWT keys as both `apikey` and `Authorization: Bearer` headers. New `sb_secret_...` keys are sent only as `apikey`, because they are not JWTs. Keep the environment variable name `SUPABASE_SERVICE_ROLE_KEY`; the backend does not currently read `SUPABASE_SECRET_KEY`.

Optional / Feature environment variables:
- `SUPABASE_STORAGE_BUCKET=product-images`
- `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` (only when Razorpay card/UPI checkout is activated)
- `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL` (or `GROQ_API_KEY`, `GROQ_MODEL`)
- Customer enquiry and order-confirmation email (configure in the Render Secret Store to enable notifications):
  - `SMTP_HOST` — the SMTP host from your email provider
  - `SMTP_PORT=587` — the backend connects with STARTTLS
  - `SMTP_USER` and `SMTP_PASSWORD` — provider-approved SMTP credentials (use an app password if the provider requires one)
  - `SMTP_FROM_EMAIL` — optional; defaults to `SMTP_USER`

Without `SMTP_HOST`, `SMTP_USER`, and `SMTP_PASSWORD`, the API still records customer enquiries but returns an explicit notification failure; it does not queue or automatically retry the email. After adding or changing these Render secrets, restart/redeploy the backend and submit a new test enquiry to verify delivery. Do not put SMTP credentials in this repository, frontend settings, or chat messages.

## 3. Customer Frontend (Vercel Project 1)

- Root Directory: `customer-frontend`
- Build Command: `npm run build`
- Output Directory: `dist`
- SPA Rewrite: `customer-frontend/vercel.json` (`/(.*) -> /index.html`)
- Environment Variables:
  - `VITE_API_BASE_URL=https://api.roofverse.com` (deployed Render URL)
  - `VITE_APP_NAME=OMKARA STEEL ROOFING | ROOFVERSE AI`

## 4. Admin Frontend (Vercel Project 2)

- Root Directory: `admin-frontend`
- Build Command: `npm run build`
- Output Directory: `dist`
- SPA Rewrite: `admin-frontend/vercel.json` (`/(.*) -> /index.html`)
- Environment Variables:
  - `VITE_API_BASE_URL=https://api.roofverse.com` (same deployed Render URL)
  - `VITE_APP_NAME=ROOFVERSE ADMIN`

## 5. Admin Routing & DNS

Two separate Vercel projects do not share `/admin` automatically:
- **Recommended**: Point a dedicated subdomain `admin.roofverse.com` (CNAME to Vercel) to the Admin Vercel project, and `roofverse.com` / `www.roofverse.com` to the Customer Vercel project. Include both origins in Render `CORS_ORIGINS`.
- **Alternative**: If `/admin` on `roofverse.com` is required, add a proxy rewrite in `customer-frontend/vercel.json` pointing `/admin` and `/admin/:path*` to the deployed Admin Vercel hostname.
