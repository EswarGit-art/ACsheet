-- Additive migration 014: Guest checkout support & secure guest order tracking.
-- Preserves all existing tables, data, and admin RLS policies.

alter table public.orders
    add column if not exists guest_access_token_hash text,
    add column if not exists customer_name text,
    add column if not exists customer_email text,
    add column if not exists customer_phone text;

create unique index if not exists orders_guest_token_hash_unique_idx
    on public.orders (guest_access_token_hash)
    where guest_access_token_hash is not null;
