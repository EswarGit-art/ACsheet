-- E-commerce platform migration: customer auth linkage, addresses, carts,
-- extended orders, order status history, payments, and business checkout config.
-- Additive and forward-only; preserves all existing tables and data.

-- 1. Categories display order
alter table public.categories
    add column if not exists display_order integer not null default 0;

create index if not exists categories_display_order_idx
    on public.categories (display_order, name);

-- 2. Products e-commerce fields
alter table public.products
    add column if not exists sku text,
    add column if not exists unit text not null default 'sheet',
    add column if not exists is_purchasable boolean not null default false,
    add column if not exists low_stock_threshold integer not null default 10,
    add column if not exists variants jsonb not null default '{}'::jsonb;

do $$
begin
    if not exists (
        select 1 from pg_constraint
        where conname = 'products_low_stock_threshold_nonnegative'
          and conrelid = 'public.products'::regclass
    ) then
        alter table public.products
            add constraint products_low_stock_threshold_nonnegative
            check (low_stock_threshold >= 0);
    end if;
end;
$$;

create unique index if not exists products_sku_unique_idx
    on public.products (btrim(sku))
    where sku is not null and btrim(sku) <> '';

-- 3. Customers auth linkage
alter table public.customers
    add column if not exists auth_user_id uuid references auth.users(id) on delete set null;

create unique index if not exists customers_auth_user_id_unique_idx
    on public.customers (auth_user_id)
    where auth_user_id is not null;

drop policy if exists "Customers read own profile" on public.customers;
create policy "Customers read own profile"
    on public.customers
    for select
    to authenticated
    using (auth_user_id = auth.uid());

drop policy if exists "Customers insert own profile" on public.customers;
create policy "Customers insert own profile"
    on public.customers
    for insert
    to authenticated
    with check (auth_user_id = auth.uid());

drop policy if exists "Customers update own profile" on public.customers;
create policy "Customers update own profile"
    on public.customers
    for update
    to authenticated
    using (auth_user_id = auth.uid())
    with check (auth_user_id = auth.uid());

-- 4. Customer saved delivery addresses
create table if not exists public.customer_addresses (
    id uuid primary key default gen_random_uuid(),
    customer_id uuid not null references public.customers(id) on delete cascade,
    full_name text not null,
    phone text not null,
    house_building text not null,
    street text not null,
    area text,
    city text not null,
    state text not null,
    pin_code text not null,
    delivery_instructions text,
    is_default boolean not null default false,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint customer_addresses_full_name_not_blank check (btrim(full_name) <> ''),
    constraint customer_addresses_house_not_blank check (btrim(house_building) <> ''),
    constraint customer_addresses_street_not_blank check (btrim(street) <> ''),
    constraint customer_addresses_city_not_blank check (btrim(city) <> ''),
    constraint customer_addresses_state_not_blank check (btrim(state) <> ''),
    constraint customer_addresses_phone_indian_check check (phone ~ '^[6-9][0-9]{9}$'),
    constraint customer_addresses_pin_indian_check check (pin_code ~ '^[1-9][0-9]{5}$')
);

create index if not exists customer_addresses_customer_id_idx
    on public.customer_addresses (customer_id);

create unique index if not exists customer_addresses_one_default_idx
    on public.customer_addresses (customer_id)
    where is_default = true;

alter table public.customer_addresses enable row level security;

drop policy if exists "Active admins manage customer addresses" on public.customer_addresses;
create policy "Active admins manage customer addresses"
    on public.customer_addresses
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Customers manage own addresses" on public.customer_addresses;
create policy "Customers manage own addresses"
    on public.customer_addresses
    for all
    to authenticated
    using (
        exists (
            select 1 from public.customers c
            where c.id = customer_id and c.auth_user_id = auth.uid()
        )
    )
    with check (
        exists (
            select 1 from public.customers c
            where c.id = customer_id and c.auth_user_id = auth.uid()
        )
    );

-- 5. Shopping carts & cart items
create table if not exists public.carts (
    id uuid primary key default gen_random_uuid(),
    customer_id uuid not null unique references public.customers(id) on delete cascade,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.cart_items (
    id uuid primary key default gen_random_uuid(),
    cart_id uuid not null references public.carts(id) on delete cascade,
    product_id uuid not null references public.products(id) on delete cascade,
    quantity integer not null,
    selected_options jsonb not null default '{}'::jsonb,
    option_signature text not null default '',
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint cart_items_quantity_positive check (quantity > 0)
);

create unique index if not exists cart_items_unique_variant_idx
    on public.cart_items (cart_id, product_id, option_signature);

create index if not exists cart_items_cart_id_idx
    on public.cart_items (cart_id);

alter table public.carts enable row level security;
alter table public.cart_items enable row level security;

drop policy if exists "Active admins manage carts" on public.carts;
create policy "Active admins manage carts"
    on public.carts
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Customers manage own cart" on public.carts;
create policy "Customers manage own cart"
    on public.carts
    for all
    to authenticated
    using (
        exists (
            select 1 from public.customers c
            where c.id = customer_id and c.auth_user_id = auth.uid()
        )
    )
    with check (
        exists (
            select 1 from public.customers c
            where c.id = customer_id and c.auth_user_id = auth.uid()
        )
    );

drop policy if exists "Active admins manage cart items" on public.cart_items;
create policy "Active admins manage cart items"
    on public.cart_items
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Customers manage own cart items" on public.cart_items;
create policy "Customers manage own cart items"
    on public.cart_items
    for all
    to authenticated
    using (
        exists (
            select 1
            from public.carts ca
            join public.customers cu on cu.id = ca.customer_id
            where ca.id = cart_id and cu.auth_user_id = auth.uid()
        )
    )
    with check (
        exists (
            select 1
            from public.carts ca
            join public.customers cu on cu.id = ca.customer_id
            where ca.id = cart_id and cu.auth_user_id = auth.uid()
        )
    );

-- 6. Extend orders & order_items for full checkout, delivery, and lifecycle tracking
alter table public.orders
    add column if not exists subtotal numeric(12,2) not null default 0,
    add column if not exists delivery_charge numeric(12,2) not null default 0,
    add column if not exists tax_amount numeric(12,2) not null default 0,
    add column if not exists discount_amount numeric(12,2) not null default 0,
    add column if not exists payment_method text not null default 'cod',
    add column if not exists delivery_method text,
    add column if not exists delivery_address_snapshot jsonb,
    add column if not exists idempotency_key text,
    add column if not exists cancellation_reason text,
    add column if not exists cancelled_at timestamptz;

alter table public.order_items
    add column if not exists selected_options jsonb not null default '{}'::jsonb,
    add column if not exists sku text;

do $$
begin
    if exists (
        select 1 from pg_constraint
        where conname = 'orders_status_check'
          and conrelid = 'public.orders'::regclass
    ) then
        alter table public.orders drop constraint orders_status_check;
    end if;

    alter table public.orders
        add constraint orders_status_check check (
            status in (
                'pending',
                'pending_confirmation',
                'confirmed',
                'processing',
                'ready_for_dispatch',
                'shipped',
                'out_for_delivery',
                'delivered',
                'completed',
                'cancelled'
            )
        );

    if exists (
        select 1 from pg_constraint
        where conname = 'orders_payment_status_check'
          and conrelid = 'public.orders'::regclass
    ) then
        alter table public.orders drop constraint orders_payment_status_check;
    end if;

    alter table public.orders
        add constraint orders_payment_status_check check (
            payment_status in ('pending', 'unpaid', 'partially_paid', 'paid', 'failed', 'refunded')
        );

    if not exists (
        select 1 from pg_constraint
        where conname = 'orders_payment_method_check'
          and conrelid = 'public.orders'::regclass
    ) then
        alter table public.orders
            add constraint orders_payment_method_check check (
                payment_method in ('cod', 'razorpay_card', 'razorpay_upi', 'online_card', 'upi', 'enquiry')
            );
    end if;
end;
$$;

create unique index if not exists orders_idempotency_key_unique_idx
    on public.orders (idempotency_key)
    where idempotency_key is not null;

drop policy if exists "Customers read own orders" on public.orders;
create policy "Customers read own orders"
    on public.orders
    for select
    to authenticated
    using (
        exists (
            select 1 from public.customers c
            where c.id = customer_id and c.auth_user_id = auth.uid()
        )
    );

drop policy if exists "Customers read own order items" on public.order_items;
create policy "Customers read own order items"
    on public.order_items
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.orders o
            join public.customers c on c.id = o.customer_id
            where o.id = order_id and c.auth_user_id = auth.uid()
        )
    );

-- 7. Order status history
create table if not exists public.order_status_history (
    id uuid primary key default gen_random_uuid(),
    order_id uuid not null references public.orders(id) on delete cascade,
    status text not null,
    note text,
    changed_by uuid,
    actor_type text not null default 'system',
    created_at timestamptz not null default timezone('utc', now()),
    constraint order_status_history_actor_check check (
        actor_type in ('system', 'admin', 'customer', 'payment_gateway')
    )
);

create index if not exists order_status_history_order_id_idx
    on public.order_status_history (order_id, created_at);

alter table public.order_status_history enable row level security;

drop policy if exists "Active admins manage order status history" on public.order_status_history;
create policy "Active admins manage order status history"
    on public.order_status_history
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Customers read own order status history" on public.order_status_history;
create policy "Customers read own order status history"
    on public.order_status_history
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.orders o
            join public.customers c on c.id = o.customer_id
            where o.id = order_id and c.auth_user_id = auth.uid()
        )
    );

-- 8. Payments table
create table if not exists public.payments (
    id uuid primary key default gen_random_uuid(),
    order_id uuid not null references public.orders(id) on delete cascade,
    customer_id uuid not null references public.customers(id) on delete restrict,
    provider text not null,
    payment_method text not null,
    gateway_order_id text,
    gateway_payment_id text,
    gateway_signature text,
    amount numeric(12,2) not null,
    currency text not null default 'INR',
    status text not null default 'pending',
    refund_status text not null default 'none',
    refund_reference text,
    metadata jsonb not null default '{}'::jsonb,
    collected_by uuid references public.admin_profiles(id) on delete set null,
    collected_at timestamptz,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint payments_amount_nonnegative check (amount >= 0),
    constraint payments_provider_check check (provider in ('cod', 'razorpay', 'manual')),
    constraint payments_status_check check (
        status in ('pending', 'authorized', 'captured', 'paid', 'failed', 'refunded')
    ),
    constraint payments_refund_status_check check (
        refund_status in ('none', 'pending', 'processed', 'failed')
    )
);

create index if not exists payments_order_id_idx
    on public.payments (order_id);

create index if not exists payments_customer_id_idx
    on public.payments (customer_id);

create unique index if not exists payments_gateway_payment_id_unique_idx
    on public.payments (gateway_payment_id)
    where gateway_payment_id is not null;

alter table public.payments enable row level security;

drop policy if exists "Active admins manage payments" on public.payments;
create policy "Active admins manage payments"
    on public.payments
    for all
    to authenticated
    using (public.is_active_admin())
    with check (public.is_active_admin());

drop policy if exists "Customers read own payments" on public.payments;
create policy "Customers read own payments"
    on public.payments
    for select
    to authenticated
    using (
        exists (
            select 1 from public.customers c
            where c.id = customer_id and c.auth_user_id = auth.uid()
        )
    );

-- 9. Business settings checkout, tax, delivery, and payment configuration
alter table public.business_settings
    add column if not exists tax_enabled boolean not null default false,
    add column if not exists tax_rate_percent numeric(5,2) not null default 0,
    add column if not exists tax_label text not null default 'GST',
    add column if not exists gst_number text,
    add column if not exists delivery_enabled boolean not null default false,
    add column if not exists delivery_charge numeric(12,2) not null default 0,
    add column if not exists free_delivery_threshold numeric(12,2),
    add column if not exists serviceable_pincodes text,
    add column if not exists pickup_enabled boolean not null default true,
    add column if not exists cod_enabled boolean not null default false,
    add column if not exists cod_max_amount numeric(12,2),
    add column if not exists upi_enabled boolean not null default false,
    add column if not exists online_card_enabled boolean not null default false,
    add column if not exists discount_enabled boolean not null default false,
    add column if not exists discount_percent numeric(5,2) not null default 0,
    add column if not exists allow_customer_cancellation_until text not null default 'ready_for_dispatch';

-- 10. Updated-at triggers for new tables (reusing public.set_updated_at if present)
do $$
begin
    if exists (
        select 1 from pg_proc p
        join pg_namespace n on n.oid = p.pronamespace
        where n.nspname = 'public' and p.proname = 'set_updated_at'
    ) then
        drop trigger if exists set_customer_addresses_updated_at on public.customer_addresses;
        create trigger set_customer_addresses_updated_at
        before update on public.customer_addresses
        for each row execute function public.set_updated_at();

        drop trigger if exists set_carts_updated_at on public.carts;
        create trigger set_carts_updated_at
        before update on public.carts
        for each row execute function public.set_updated_at();

        drop trigger if exists set_cart_items_updated_at on public.cart_items;
        create trigger set_cart_items_updated_at
        before update on public.cart_items
        for each row execute function public.set_updated_at();

        drop trigger if exists set_payments_updated_at on public.payments;
        create trigger set_payments_updated_at
        before update on public.payments
        for each row execute function public.set_updated_at();
    end if;
end;
$$;
