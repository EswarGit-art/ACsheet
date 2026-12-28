-- Additive migration 017: customer-entered UPI references and admin review.

alter table public.business_settings
    add column if not exists manual_upi_enabled boolean not null default false,
    add column if not exists manual_upi_qr_image_url text,
    add column if not exists manual_upi_id text,
    add column if not exists manual_upi_mobile text,
    add column if not exists manual_upi_receiver_name text,
    add column if not exists manual_upi_instructions text;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'business_manual_upi_configuration_check'
          and conrelid = 'public.business_settings'::regclass
    ) then
        alter table public.business_settings
            add constraint business_manual_upi_configuration_check check (
                not manual_upi_enabled
                or (
                    nullif(btrim(manual_upi_qr_image_url), '') is not null
                    and nullif(btrim(manual_upi_id), '') is not null
                    and nullif(btrim(manual_upi_mobile), '') is not null
                    and nullif(btrim(manual_upi_receiver_name), '') is not null
                    and nullif(btrim(manual_upi_instructions), '') is not null
                )
            );
    end if;
end;
$$;

alter table public.payments
    add column if not exists utr_reference text,
    add column if not exists manual_verification_status text not null default 'not_applicable',
    add column if not exists manual_reviewed_by uuid references public.admin_profiles(id) on delete set null,
    add column if not exists manual_reviewed_at timestamptz,
    add column if not exists manual_review_note text;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'payments_manual_verification_status_check'
          and conrelid = 'public.payments'::regclass
    ) then
        alter table public.payments
            add constraint payments_manual_verification_status_check check (
                manual_verification_status in ('not_applicable', 'pending', 'verified', 'rejected')
            );
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conname = 'payments_manual_review_audit_check'
          and conrelid = 'public.payments'::regclass
    ) then
        alter table public.payments
            add constraint payments_manual_review_audit_check check (
                (
                    manual_verification_status in ('not_applicable', 'pending')
                    and manual_reviewed_by is null
                    and manual_reviewed_at is null
                )
                or (
                    manual_verification_status in ('verified', 'rejected')
                    and manual_reviewed_by is not null
                    and manual_reviewed_at is not null
                )
            );
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conname = 'payments_manual_utr_reference_check'
          and conrelid = 'public.payments'::regclass
    ) then
        alter table public.payments
            add constraint payments_manual_utr_reference_check check (
                utr_reference is null
                or (
                    utr_reference = btrim(utr_reference)
                    and length(utr_reference) between 6 and 64
                    and utr_reference ~ '^[A-Za-z0-9][A-Za-z0-9-]*$'
                )
            );
    end if;
end;
$$;

create unique index if not exists payments_manual_utr_reference_unique_idx
    on public.payments (lower(btrim(utr_reference)))
    where utr_reference is not null;

do $$
declare
    existing_expression text;
begin
    select pg_get_expr(conbin, conrelid, true)
    into existing_expression
    from pg_constraint
    where conname = 'orders_payment_method_check'
      and conrelid = 'public.orders'::regclass;

    if existing_expression is not null then
        if position('manual_upi' in existing_expression) = 0 then
            alter table public.orders
                drop constraint orders_payment_method_check;
            execute format(
                'alter table public.orders add constraint orders_payment_method_check '
                'check ((%s) or payment_method = ''manual_upi''::text)',
                existing_expression
            );
        end if;
    else
        alter table public.orders
            add constraint orders_payment_method_check check (
                payment_method is null or payment_method in (
                    'cod',
                    'pay_at_shop',
                    'razorpay_card',
                    'razorpay_debit_card',
                    'razorpay_credit_card',
                    'razorpay_upi',
                    'online_card',
                    'upi',
                    'enquiry',
                    'manual_upi'
                )
            );
    end if;
end;
$$;
