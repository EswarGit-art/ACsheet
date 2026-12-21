-- ROOFVERSE AI - Consolidated migrations 006-009 reconciliation.
-- Run only in the existing OMKARA STEEL ROOFING Supabase project.
-- Review every statement first. This script is intentionally conditional.

create table if not exists public.inventory_movements (
    id uuid primary key default gen_random_uuid(),
    product_id uuid not null references public.products(id) on delete restrict,
    movement_type text not null,
    quantity integer not null,
    previous_quantity integer not null,
    new_quantity integer not null,
    reason text,
    created_at timestamptz not null default timezone('utc', now()),
    created_by uuid references public.admin_profiles(id) on delete set null,
    constraint inventory_movement_type_check check (
        movement_type in ('stock_in', 'stock_out', 'adjustment')
    ),
    constraint inventory_quantity_positive check (quantity > 0),
    constraint inventory_quantities_nonnegative check (
        previous_quantity >= 0 and new_quantity >= 0
    )
);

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

alter table public.admin_profiles enable row level security;
alter table public.categories enable row level security;
alter table public.products enable row level security;
alter table public.customers enable row level security;
alter table public.quotations enable row level security;
alter table public.quotation_items enable row level security;
alter table public.orders enable row level security;
alter table public.order_items enable row level security;
alter table public.inventory_movements enable row level security;
alter table public.business_settings enable row level security;

create or replace function public.is_active_admin()
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
    select exists (
        select 1
        from public.admin_profiles
        where id = auth.uid()
          and is_active = true
          and role in ('admin', 'owner')
    );
$$;

revoke execute on function public.is_active_admin() from public;
revoke execute on function public.is_active_admin() from anon;
grant execute on function public.is_active_admin() to authenticated;

create or replace function public.is_active_owner()
returns boolean
language sql
stable
security definer
set search_path = public, pg_temp
as $$
    select exists (
        select 1
        from public.admin_profiles
        where id = auth.uid()
          and is_active = true
          and role = 'owner'
    );
$$;

revoke execute on function public.is_active_owner() from public;
revoke execute on function public.is_active_owner() from anon;
grant execute on function public.is_active_owner() to authenticated;

create index if not exists products_category_id_idx on public.products (category_id);
create index if not exists products_slug_idx on public.products (slug);
create index if not exists products_is_active_idx on public.products (is_active);
create index if not exists categories_slug_idx on public.categories (slug);
create index if not exists customers_phone_idx on public.customers (phone);
create index if not exists customers_email_idx on public.customers (email);
create unique index if not exists customers_phone_unique_idx
    on public.customers (btrim(phone))
    where phone is not null and btrim(phone) <> '';
create unique index if not exists customers_email_unique_idx
    on public.customers (lower(btrim(email)))
    where email is not null and btrim(email) <> '';
create index if not exists quotations_customer_id_idx on public.quotations (customer_id);
create index if not exists quotations_status_idx on public.quotations (status);
create index if not exists orders_customer_id_idx on public.orders (customer_id);
create index if not exists orders_status_idx on public.orders (status);
create index if not exists inventory_movements_product_id_idx on public.inventory_movements (product_id);
create index if not exists quotation_items_quotation_id_idx on public.quotation_items (quotation_id);
create index if not exists order_items_order_id_idx on public.order_items (order_id);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
begin
    new.updated_at = timezone('utc', now());
    return new;
end;
$$;

drop policy if exists "Public can read active categories" on public.categories;
create policy "Public can read active categories"
    on public.categories for select to anon, authenticated
    using (is_active = true);

drop policy if exists "Active admins manage categories" on public.categories;
create policy "Active admins manage categories"
    on public.categories for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Public can read active available products" on public.products;
create policy "Public can read active available products"
    on public.products for select to anon, authenticated
    using (is_active = true and is_available = true);

drop policy if exists "Active admins manage products" on public.products;
create policy "Active admins manage products"
    on public.products for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins manage customers" on public.customers;
create policy "Active admins manage customers"
    on public.customers for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins manage quotations" on public.quotations;
create policy "Active admins manage quotations"
    on public.quotations for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins manage quotation items" on public.quotation_items;
create policy "Active admins manage quotation items"
    on public.quotation_items for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins manage orders" on public.orders;
create policy "Active admins manage orders"
    on public.orders for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins manage order items" on public.order_items;
create policy "Active admins manage order items"
    on public.order_items for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins manage inventory movements" on public.inventory_movements;
create policy "Active admins manage inventory movements"
    on public.inventory_movements for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins manage business settings" on public.business_settings;
create policy "Active admins manage business settings"
    on public.business_settings for all to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Active admins read their profile" on public.admin_profiles;
create policy "Active admins read their profile"
    on public.admin_profiles for select to authenticated
    using (id = auth.uid() and public.is_active_admin());

drop policy if exists "Active admins update their profile" on public.admin_profiles;
drop policy if exists "Active owners insert admin profiles" on public.admin_profiles;
create policy "Active owners insert admin profiles"
    on public.admin_profiles for insert to authenticated
    with check (public.is_active_owner());

drop policy if exists "Active owners update admin profiles" on public.admin_profiles;
create policy "Active owners update admin profiles"
    on public.admin_profiles for update to authenticated
    using (public.is_active_owner())
    with check (public.is_active_owner());

do $$
begin
    if not exists (
        select 1 from pg_trigger
        where tgname = 'set_admin_profiles_updated_at'
          and tgrelid = 'public.admin_profiles'::regclass
    ) then
        create trigger set_admin_profiles_updated_at
        before update on public.admin_profiles
        for each row execute function public.set_updated_at();
    end if;

    if not exists (
        select 1 from pg_trigger
        where tgname = 'set_categories_updated_at'
          and tgrelid = 'public.categories'::regclass
    ) then
        create trigger set_categories_updated_at
        before update on public.categories
        for each row execute function public.set_updated_at();
    end if;

    if not exists (
        select 1 from pg_trigger
        where tgname = 'set_products_updated_at'
          and tgrelid = 'public.products'::regclass
    ) then
        create trigger set_products_updated_at
        before update on public.products
        for each row execute function public.set_updated_at();
    end if;

    if not exists (
        select 1 from pg_trigger
        where tgname = 'set_customers_updated_at'
          and tgrelid = 'public.customers'::regclass
    ) then
        create trigger set_customers_updated_at
        before update on public.customers
        for each row execute function public.set_updated_at();
    end if;

    if not exists (
        select 1 from pg_trigger
        where tgname = 'set_quotations_updated_at'
          and tgrelid = 'public.quotations'::regclass
    ) then
        create trigger set_quotations_updated_at
        before update on public.quotations
        for each row execute function public.set_updated_at();
    end if;

    if not exists (
        select 1 from pg_trigger
        where tgname = 'set_orders_updated_at'
          and tgrelid = 'public.orders'::regclass
    ) then
        create trigger set_orders_updated_at
        before update on public.orders
        for each row execute function public.set_updated_at();
    end if;

    if not exists (
        select 1 from pg_trigger
        where tgname = 'set_business_settings_updated_at'
          and tgrelid = 'public.business_settings'::regclass
    ) then
        create trigger set_business_settings_updated_at
        before update on public.business_settings
        for each row execute function public.set_updated_at();
    end if;
end;
$$;
