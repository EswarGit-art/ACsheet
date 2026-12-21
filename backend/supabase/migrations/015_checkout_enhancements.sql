-- Additive migration 015: Pay-at-shop option, split online payment methods,
-- and order delivery estimate fields.

alter table public.business_settings
    add column if not exists pay_at_shop_enabled boolean not null default false;

alter table public.orders
    add column if not exists expected_delivery_date date,
    add column if not exists delivery_info text;

do $$
begin
    if exists (
        select 1 from pg_constraint
        where conname = 'orders_payment_method_check'
          and conrelid = 'public.orders'::regclass
    ) then
        alter table public.orders drop constraint orders_payment_method_check;
    end if;

    alter table public.orders
        add constraint orders_payment_method_check check (
            payment_method in (
                'cod',
                'pay_at_shop',
                'razorpay_card',
                'razorpay_debit_card',
                'razorpay_credit_card',
                'razorpay_upi',
                'online_card',
                'upi',
                'enquiry'
            )
        );
end;
$$;
