create index if not exists products_category_id_idx
    on public.products (category_id);
create index if not exists products_slug_idx
    on public.products (slug);
create index if not exists products_is_active_idx
    on public.products (is_active);
create index if not exists categories_slug_idx
    on public.categories (slug);
create index if not exists customers_phone_idx
    on public.customers (phone);
create index if not exists customers_email_idx
    on public.customers (email);
create unique index if not exists customers_phone_unique_idx
    on public.customers (btrim(phone))
    where phone is not null and btrim(phone) <> '';
create unique index if not exists customers_email_unique_idx
    on public.customers (lower(btrim(email)))
    where email is not null and btrim(email) <> '';
create index if not exists quotations_customer_id_idx
    on public.quotations (customer_id);
create index if not exists quotations_status_idx
    on public.quotations (status);
create index if not exists orders_customer_id_idx
    on public.orders (customer_id);
create index if not exists orders_status_idx
    on public.orders (status);
create index if not exists inventory_movements_product_id_idx
    on public.inventory_movements (product_id);
create index if not exists quotation_items_quotation_id_idx
    on public.quotation_items (quotation_id);
create index if not exists order_items_order_id_idx
    on public.order_items (order_id);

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

create trigger set_admin_profiles_updated_at
before update on public.admin_profiles
for each row execute function public.set_updated_at();

create trigger set_categories_updated_at
before update on public.categories
for each row execute function public.set_updated_at();

create trigger set_products_updated_at
before update on public.products
for each row execute function public.set_updated_at();

create trigger set_customers_updated_at
before update on public.customers
for each row execute function public.set_updated_at();

create trigger set_quotations_updated_at
before update on public.quotations
for each row execute function public.set_updated_at();

create trigger set_orders_updated_at
before update on public.orders
for each row execute function public.set_updated_at();

create trigger set_business_settings_updated_at
before update on public.business_settings
for each row execute function public.set_updated_at();
