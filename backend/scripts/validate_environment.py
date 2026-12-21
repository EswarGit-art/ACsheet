import os
import sys


REQUIRED_BACKEND = (
    "APP_ENV",
    "CORS_ORIGINS",
    "DATABASE_URL",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
)

OPTIONAL_BACKEND = (
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_STORAGE_BUCKET",
    "GROQ_API_KEY",
    "GROQ_MODEL",
    "AI_PROVIDER",
    "AI_API_KEY",
    "AI_MODEL",
    "AI_BASE_URL",
    "BOOTSTRAP_SECRET",
    "RAZORPAY_KEY_ID",
    "RAZORPAY_KEY_SECRET",
    "RAZORPAY_WEBHOOK_SECRET",
)


def main() -> int:
    missing_required = [name for name in REQUIRED_BACKEND if not os.getenv(name)]
    missing_optional = [name for name in OPTIONAL_BACKEND if not os.getenv(name)]

    for name in missing_required:
        print(f"MISSING REQUIRED: {name}")
    for name in missing_optional:
        print(f"MISSING OPTIONAL: {name}")

    print("Secret values were not printed.")
    return 1 if missing_required else 0


if __name__ == "__main__":
    sys.exit(main())
