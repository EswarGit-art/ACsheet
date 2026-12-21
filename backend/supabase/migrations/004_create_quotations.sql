create table if not exists public.quotations (
    id uuid primary key default gen_random_uuid(),
    quotation_number text not null,
    customer_id uuid not null references public.customers(id) on delete restrict,
    quotation_date date not null default (timezone('utc', now()))::date,
    valid_until date,
    subtotal numeric not null default 0,
    discount numeric not null default 0,
    tax numeric not null default 0,
    total_amount numeric not null default 0,
    status text not null default 'draft',
    notes text,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint quotations_number_unique unique (quotation_number),
    constraint quotations_status_check check (
        status in ('draft', 'pending', 'approved', 'rejected', 'expired')
    ),
    constraint quotations_monetary_nonnegative check (
        subtotal >= 0 and discount >= 0 and tax >= 0 and total_amount >= 0
    ),
    constraint quotations_valid_until_check check (
        valid_until is null or valid_until >= quotation_date
    )
);

create table if not exists public.quotation_items (
    id uuid primary key default gen_random_uuid(),
    quotation_id uuid not null references public.quotations(id) on delete cascade,
    product_id uuid references public.products(id) on delete set null,
    product_name text not null,
    quantity numeric not null,
    unit_price numeric not null,
    total_price numeric not null,
    created_at timestamptz not null default timezone('utc', now()),
    constraint quotation_items_quantity_positive check (quantity > 0),
    constraint quotation_items_prices_nonnegative check (
        unit_price >= 0 and total_price >= 0
    )
);
