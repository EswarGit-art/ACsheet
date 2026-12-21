create table if not exists public.business_settings (
    id uuid primary key default gen_random_uuid(),
    shop_name text not null,
    owner_name text,
    contact_number text,
    whatsapp_number text,
    address text,
    opening_hours text,
    delivery_information text,
    payment_information text,
    logo_url text,
    updated_at timestamptz not null default timezone('utc', now())
);

create unique index if not exists business_settings_singleton_idx
    on public.business_settings ((true));

insert into public.business_settings (
    shop_name,
    owner_name,
    contact_number,
    whatsapp_number,
    address,
    opening_hours,
    delivery_information,
    payment_information,
    logo_url
)
select
    'OMKARA STEEL ROOFING',
    'A. Marimuthu',
    '9677734563',
    '8270479749',
    '121/2A, Unnipatti Main Road, Kalligudi',
    null,
    null,
    null,
    null
where not exists (select 1 from public.business_settings);
