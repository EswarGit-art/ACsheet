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
