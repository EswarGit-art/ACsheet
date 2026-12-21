-- Destructive only in staging. Use temporary test records and rollback.
-- Do not run against production.

begin;

-- Test data is temporary and must be rolled back.
insert into public.categories (name, slug, is_active)
values ('STAGING TEST CATEGORY', 'staging-test-category', true);

insert into public.products (
    category_id,
    product_name,
    slug,
    price,
    stock_quantity,
    is_available,
    is_active
)
select
    c.id,
    'STAGING TEST PRODUCT',
    'staging-test-product',
    0,
    10,
    true,
    true
from public.categories c
where c.slug = 'staging-test-category';

-- Stock addition
insert into public.inventory_movements (
    product_id,
    movement_type,
    quantity,
    previous_quantity,
    new_quantity,
    reason
)
select id, 'stock_in', 5, 10, 15, 'STAGING TEST STOCK IN'
from public.products
where slug = 'staging-test-product';

-- Stock reduction
insert into public.inventory_movements (
    product_id,
    movement_type,
    quantity,
    previous_quantity,
    new_quantity,
    reason
)
select id, 'stock_out', 3, 15, 12, 'STAGING TEST STOCK OUT'
from public.products
where slug = 'staging-test-product';

-- Negative stock and direct stock updates should fail if executed separately.
-- They are intentionally left commented because the transaction should stop
-- only as an explicit staging test.
-- insert into public.inventory_movements (...) values (... stock_out ...);
-- update public.products set stock_quantity = 999 where slug = 'staging-test-product';

select p.slug, p.stock_quantity,
       m.movement_type, m.previous_quantity, m.new_quantity
from public.products p
left join public.inventory_movements m on m.product_id = p.id
where p.slug = 'staging-test-product'
order by m.created_at;

rollback;
