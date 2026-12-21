-- Staging-only inventory tests. Every test uses temporary records and rollback.
-- Do not run against production.

begin;

insert into public.categories (name, slug, is_active)
values ('STAGING INVENTORY TEST', 'staging-inventory-test', true)
on conflict (slug) do update set name = excluded.name;

insert into public.products (
    category_id,
    product_name,
    slug,
    stock_quantity,
    is_available,
    is_active
)
select c.id, 'STAGING INVENTORY TEST PRODUCT',
       'staging-inventory-test-product', 10, true, true
from public.categories c
where c.slug = 'staging-inventory-test'
on conflict (slug) do update
set stock_quantity = 10,
    product_name = excluded.product_name;

-- Test stock addition.
insert into public.inventory_movements (
    product_id, movement_type, quantity,
    previous_quantity, new_quantity, reason
)
select id, 'stock_in', 5, 10, 15,
       'STAGING TEST stock addition'
from public.products
where slug = 'staging-inventory-test-product';

-- Test stock reduction.
insert into public.inventory_movements (
    product_id, movement_type, quantity,
    previous_quantity, new_quantity, reason
)
select id, 'stock_out', 3, 15, 12,
       'STAGING TEST stock reduction'
from public.products
where slug = 'staging-inventory-test-product';

-- Verify synchronized stock.
select p.slug, p.stock_quantity,
       count(m.id) as movement_count,
       max(m.created_at) as latest_movement
from public.products p
left join public.inventory_movements m on m.product_id = p.id
where p.slug = 'staging-inventory-test-product'
group by p.slug, p.stock_quantity;

-- Duplicate trigger prevention: exactly one prepare and apply trigger may exist.
select event_object_table, trigger_name, count(*)
from information_schema.triggers
where trigger_schema = 'public'
  and trigger_name in (
      'prepare_inventory_movement',
      'apply_inventory_movement'
  )
group by event_object_table, trigger_name;

-- Negative-stock test must be observed as an expected transaction failure.
-- Run this statement in a savepoint or separate transaction:
-- insert into public.inventory_movements (
--     product_id, movement_type, quantity,
--     previous_quantity, new_quantity, reason
-- )
-- select id, 'stock_out', 100, 12, -88,
--        'STAGING TEST expected negative stock failure'
-- from public.products
-- where slug = 'staging-inventory-test-product';

-- Direct stock-update test must be denied:
-- update public.products
-- set stock_quantity = 999
-- where slug = 'staging-inventory-test-product';

rollback;
