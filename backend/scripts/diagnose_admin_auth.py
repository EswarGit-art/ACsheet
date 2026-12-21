"""Diagnostic helper for verifying live admin/owner auth linkage against Supabase.
Does not print secrets or bypass authentication.
"""
import os
import sys

import httpx
from sqlalchemy import create_engine, text


def main() -> int:
    db_url = os.getenv("DATABASE_URL", "").strip()
    sb_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    sb_service = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not db_url:
        print("BLOCKED: DATABASE_URL is not configured.")
        return 1
    if not sb_url or not sb_service:
        print("BLOCKED: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required.")
        return 1

    engine = create_engine(db_url, pool_pre_ping=True)
    with engine.connect() as conn:
        profiles = conn.execute(
            text("select id::text, full_name, email, role, is_active from public.admin_profiles")
        ).mappings().all()

    print(f"Found {len(profiles)} row(s) in public.admin_profiles:")
    for p in profiles:
        print(f" - id={p['id']} full_name={p['full_name']!r} email={p['email']!r} role={p['role']} is_active={p['is_active']}")

    resp = httpx.get(
        f"{sb_url}/auth/v1/admin/users",
        headers={"apikey": sb_service, "Authorization": f"Bearer {sb_service}"},
        timeout=15,
    )
    if resp.status_code != 200:
        print(f"ERROR: Could not query Supabase Auth users (HTTP {resp.status_code}).")
        return 1

    auth_users = {u["id"]: u for u in resp.json().get("users", [])}
    for p in profiles:
        u = auth_users.get(p["id"])
        if not u:
            print(f"MISMATCH: admin_profiles.id={p['id']} has NO matching auth.users row!")
            continue
        if (u.get("email") or "").lower() != (p["email"] or "").lower():
            print(f"MISMATCH: admin_profiles.email ({p['email']!r}) != auth.users.email ({u.get('email')!r})")
        if not u.get("email_confirmed_at"):
            print(f"WARNING: auth.users email is not confirmed for id={p['id']}")
        if (u.get("app_metadata") or {}).get("password_change_required"):
            print(f"INFO: password_change_required=True for id={p['id']} (user must change password on first login)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
