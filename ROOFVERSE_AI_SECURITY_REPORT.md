# ROOFVERSE AI – Security Report

## Implemented locally

- Supabase Auth password login
- Bearer access-token validation
- Active admin profile authorization
- Owner/admin role checks
- Protected frontend routes
- Backend-only Groq key handling
- Public category/product restrictions
- RLS migration prepared
- Provider-independent hosted AI key handling
- AI connection test endpoint
- Backend-only bootstrap secret
- Owner bootstrap cannot run without an active bootstrap secret
- Active admin/owner role checks
- Unsafe admin-profile update policy identified

## Live security status

- Live RLS: blocked
- Live owner profile: blocked
- Live login/logout: blocked
- Live service-role test: blocked
- Live anon/private-table test: blocked
- Secret exposure: no secrets found in source

No live security test is claimed.
