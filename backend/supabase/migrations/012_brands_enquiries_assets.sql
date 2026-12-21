create table if not exists public.brands (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    slug text not null,
    description text,
    logo_url text,
    is_active boolean not null default true,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint brands_slug_unique unique (slug),
    constraint brands_name_not_blank check (btrim(name) <> ''),
    constraint brands_slug_not_blank check (btrim(slug) <> '')
);

create table if not exists public.enquiries (
    id uuid primary key default gen_random_uuid(),
    full_name text not null,
    phone text not null,
    email text,
    location text,
    message text not null,
    status text not null default 'pending',
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint enquiries_status_check check (
        status in ('pending', 'contacted', 'closed')
    )
);

create table if not exists public.product_images (
    id uuid primary key default gen_random_uuid(),
    product_id uuid not null references public.products(id) on delete cascade,
    image_url text not null,
    alt_text text,
    sort_order integer not null default 0,
    is_primary boolean not null default false,
    created_at timestamptz not null default timezone('utc', now()),
    constraint product_images_sort_order_nonnegative check (sort_order >= 0)
);

alter table public.business_settings
    add column if not exists maps_url text,
    add column if not exists delivery_information text,
    add column if not exists installation_policy text,
    add column if not exists warranty_policy text,
    add column if not exists payment_information text,
    add column if not exists owner_confirmation_status text;

alter table public.brands enable row level security;
alter table public.enquiries enable row level security;
alter table public.product_images enable row level security;

drop policy if exists "Public can read active brands" on public.brands;
create policy "Public can read active brands"
    on public.brands
    for select
    to anon, authenticated
    using (is_active = true);

drop policy if exists "Active admins manage brands" on public.brands;
create policy "Active admins manage brands"
    on public.brands
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Customers can submit enquiries" on public.enquiries;
create policy "Customers can submit enquiries"
    on public.enquiries
    for insert
    to anon, authenticated
    with check (btrim(full_name) <> '' and btrim(phone) <> '' and btrim(message) <> '');

drop policy if exists "Active admins manage enquiries" on public.enquiries;
create policy "Active admins manage enquiries"
    on public.enquiries
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Public can read product images" on public.product_images;
create policy "Public can read product images"
    on public.product_images
    for select
    to anon, authenticated
    using (
        exists (
            select 1
            from public.products p
            where p.id = product_id
              and p.is_active = true
              and p.is_available = true
        )
    );

drop policy if exists "Active admins manage product images" on public.product_images;
create policy "Active admins manage product images"
    on public.product_images
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());
