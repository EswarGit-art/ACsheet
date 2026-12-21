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

create policy "Public can read active categories"
    on public.categories
    for select
    to anon, authenticated
    using (is_active = true);

create policy "Active admins manage categories"
    on public.categories
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Public can read active available products"
    on public.products
    for select
    to anon, authenticated
    using (is_active = true and is_available = true);

create policy "Active admins manage products"
    on public.products
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins manage customers"
    on public.customers
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins manage quotations"
    on public.quotations
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins manage quotation items"
    on public.quotation_items
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins manage orders"
    on public.orders
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins manage order items"
    on public.order_items
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins manage inventory movements"
    on public.inventory_movements
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins manage business settings"
    on public.business_settings
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

create policy "Active admins read their profile"
    on public.admin_profiles
    for select
    to authenticated
    using (id = auth.uid() and public.is_active_admin());

create policy "Active admins update their profile"
    on public.admin_profiles
    for update
    to authenticated
    using (id = auth.uid() and public.is_active_admin())
    with check (id = auth.uid() and public.is_active_admin());

create policy "Active owners insert admin profiles"
    on public.admin_profiles
    for insert
    to authenticated
    with check (public.is_active_owner());

create policy "Active owners update admin profiles"
    on public.admin_profiles
    for update
    to authenticated
    using (public.is_active_owner())
    with check (public.is_active_owner());
