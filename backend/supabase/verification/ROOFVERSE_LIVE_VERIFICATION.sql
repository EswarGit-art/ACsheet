-- ROOFVERSE AI - Live verification checklist queries.
-- Run only after approved configuration and migration completion.
-- Review every result; this script does not create test data.

select count(*) as product_count from public.products;
select count(*) as category_count from public.categories;
select count(*) as customer_count from public.customers;
select count(*) as quotation_count from public.quotations;
select count(*) from public.quotation_items;
select count(*) as order_count from public.orders;
select count(*) from public.order_items;
select count(*) as inventory_movement_count from public.inventory_movements;
select count(*) as business_settings_count from public.business_settings;

select
    schemaname,
    tablename,
    policyname,
    roles,
    cmd,
    qual,
    with_check
from pg_policies
where schemaname = 'public'
order by tablename, policyname;

select id, full_name, email, role, is_active
from public.admin_profiles
order by role, full_name;
