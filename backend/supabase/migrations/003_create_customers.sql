create table if not exists public.customers (
    id uuid primary key default gen_random_uuid(),
    full_name text not null,
    phone text,
    email text,
    address text,
    city text,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint customers_full_name_not_blank check (btrim(full_name) <> ''),
    constraint customers_phone_or_email_check check (
        (phone is not null and btrim(phone) <> '')
        or (email is not null and btrim(email) <> '')
    )
);
