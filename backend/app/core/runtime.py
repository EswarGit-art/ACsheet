from typing import Any

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.engine import Engine


def supabase_admin_headers(
    service_key: str,
    content_type: str = "application/json",
) -> dict[str, str]:
    headers = {
        "apikey": service_key,
        "Content-Type": content_type,
    }
    if not service_key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {service_key}"
    return headers


def get_main():
    import app.main as main_module
    return main_module


def get_settings():
    return get_main().settings


def get_engine() -> Engine | None:
    return get_main().engine


def require_database(request: Request) -> Engine:
    return get_main().public_database(request)


def optional_database() -> Engine | None:
    return get_main().optional_database()


def require_configured_engine() -> Engine:
    db = get_engine()
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database integration pending: DATABASE_URL is not configured.",
        )
    return db


async def get_supabase_user(request: Request) -> dict[str, Any]:
    main_module = get_main()
    credentials = await main_module.security(request)
    return await main_module.get_supabase_user(credentials)


async def get_admin_profile(
    user: dict[str, Any] = Depends(get_supabase_user),
) -> dict[str, Any]:
    return await get_main().get_admin_profile(user)


async def get_current_customer(
    user: dict[str, Any] = Depends(get_supabase_user),
) -> dict[str, Any]:
    db = require_configured_engine()
    user_id = str(user.get("id") or "").strip()
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid customer session.")

    email = (user.get("email") or "").strip().lower() or None
    user_meta = user.get("user_metadata") or {}
    full_name = str(user_meta.get("full_name") or "").strip() or (email.split("@")[0] if email else "Customer")
    phone = str(user_meta.get("phone") or "").strip() or None

    with db.begin() as connection:
        existing = connection.execute(
            text(
                """
                select id::text, auth_user_id::text, full_name, phone, email, address, city, created_at
                from public.customers
                where auth_user_id = cast(:user_id as uuid)
                limit 1
                """
            ),
            {"user_id": user_id},
        ).mappings().first()
        if existing is not None:
            return dict(existing)

        if email:
            by_email = connection.execute(
                text(
                    """
                    select id::text, auth_user_id::text
                    from public.customers
                    where lower(btrim(email)) = lower(btrim(:email))
                    limit 1
                    """
                ),
                {"email": email},
            ).mappings().first()
            if by_email is not None:
                if by_email["auth_user_id"] and by_email["auth_user_id"] != user_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Account linkage conflict. Contact support.",
                    )
                updated = connection.execute(
                    text(
                        """
                        update public.customers
                        set auth_user_id = cast(:user_id as uuid),
                            updated_at = timezone('utc', now())
                        where id = cast(:customer_id as uuid)
                        returning id::text, auth_user_id::text, full_name, phone, email, address, city, created_at
                        """
                    ),
                    {"user_id": user_id, "customer_id": by_email["id"]},
                ).mappings().first()
                return dict(updated)

        if not email and not phone:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Customer email or phone is required to initialize profile.",
            )

        created = connection.execute(
            text(
                """
                insert into public.customers (auth_user_id, full_name, phone, email)
                values (cast(:user_id as uuid), :full_name, :phone, :email)
                returning id::text, auth_user_id::text, full_name, phone, email, address, city, created_at
                """
            ),
            {
                "user_id": user_id,
                "full_name": full_name,
                "phone": phone,
                "email": email,
            },
        ).mappings().first()
        return dict(created)
