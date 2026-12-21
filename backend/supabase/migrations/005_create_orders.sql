create table if not exists public.orders (
    id uuid primary key default gen_random_uuid(),
    order_number text not null,
    customer_id uuid not null references public.customers(id) on delete restrict,
    quotation_id uuid references public.quotations(id) on delete set null,
    order_date date not null default (timezone('utc', now()))::date,
    total_amount numeric not null default 0,
    status text not null default 'pending',
    payment_status text not null default 'unpaid',
    notes text,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint orders_number_unique unique (order_number),
    constraint orders_status_check check (
        status in ('pending', 'confirmed', 'processing', 'completed', 'cancelled')
    ),
    constraint orders_payment_status_check check (
        payment_status in ('unpaid', 'partially_paid', 'paid', 'refunded')
    ),
    constraint orders_total_nonnegative check (total_amount >= 0)
);

create table if not exists public.order_items (
    id uuid primary key default gen_random_uuid(),
    order_id uuid not null references public.orders(id) on delete cascade,
    product_id uuid references public.products(id) on delete set null,
    product_name text not null,
    quantity numeric not null,
    unit_price numeric not null,
    total_price numeric not null,
    created_at timestamptz not null default timezone('utc', now()),
    constraint order_items_quantity_positive check (quantity > 0),
    constraint order_items_prices_nonnegative check (
        unit_price >= 0 and total_price >= 0
    )
);
