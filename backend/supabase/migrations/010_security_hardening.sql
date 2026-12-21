-- Forward-only security hardening migration.
-- Applies no product, customer, quotation, order, inventory or settings data changes.

-- Remove the broad admin-profile update grant. Authorization fields can only
-- be changed by an owner through an owner-authorized policy.
drop policy if exists "Active admins update their profile" on public.admin_profiles;
drop policy if exists "Active owners update admin profiles" on public.admin_profiles;
drop policy if exists "Active owners insert admin profiles" on public.admin_profiles;

create policy "Active owners insert admin profiles"
    on public.admin_profiles
    for insert
    to authenticated
    with check (public.is_active_owner());

create policy "Active owners update admin profiles"
    on public.admin_profiles
    for update
    to authenticated
    using (public.is_active_owner())
    with check (public.is_active_owner());

-- Defense in depth: ordinary profile updates cannot change role or is_active,
-- even if a future policy accidentally grants profile update access.
create or replace function public.guard_admin_profile_authorization()
returns trigger
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
begin
    if coalesce(auth.jwt() ->> 'role', '') = 'service_role'
       or coalesce(auth.jwt() ->> 'role', '') = 'supabase_admin'
    then
        return new;
    end if;

    if tg_op = 'UPDATE'
       and (
            new.role is distinct from old.role
            or new.is_active is distinct from old.is_active
       )
       and not public.is_active_owner()
    then
        raise exception 'Only an active owner can change admin role or status';
    end if;

    if tg_op = 'INSERT'
       and auth.uid() is not null
       and not public.is_active_owner()
    then
        raise exception 'Only an active owner can insert an admin profile';
    end if;

    return new;
end;
$$;

drop trigger if exists guard_admin_profile_authorization
    on public.admin_profiles;

create trigger guard_admin_profile_authorization
before insert or update on public.admin_profiles
for each row execute function public.guard_admin_profile_authorization();

-- Inventory synchronization.
-- All stock changes through inventory_movements are serialized by locking the
-- product row. stock_in adds quantity, stock_out subtracts quantity, and
-- adjustment sets stock to the quantity value.
create or replace function public.prepare_inventory_movement()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    previous_stock integer;
    calculated_stock integer;
begin
    if coalesce(auth.jwt() ->> 'role', '') <> 'service_role'
       and auth.uid() is not null
       and not public.is_active_admin()
    then
        raise exception 'Only active administrators can create inventory movements';
    end if;

    select p.stock_quantity
      into previous_stock
      from public.products p
     where p.id = new.product_id
     for update;

    if previous_stock is null then
        raise exception 'Product does not exist';
    end if;

    if new.movement_type = 'stock_in' then
        if new.quantity <= 0 then
            raise exception 'Stock-in quantity must be positive';
        end if;
        calculated_stock := previous_stock + new.quantity;
    elsif new.movement_type = 'stock_out' then
        if new.quantity <= 0 then
            raise exception 'Stock-out quantity must be positive';
        end if;
        calculated_stock := previous_stock - new.quantity;
    elsif new.movement_type = 'adjustment' then
        if new.quantity < 0 then
            raise exception 'Adjustment quantity cannot create negative stock';
        end if;
        calculated_stock := new.quantity;
    else
        raise exception 'Unsupported inventory movement type';
    end if;

    if calculated_stock < 0 then
        raise exception 'Inventory operation would create negative stock';
    end if;

    new.previous_quantity := previous_stock;
    new.new_quantity := calculated_stock;
    new.created_by := coalesce(new.created_by, auth.uid());

    perform set_config('app.inventory_syncing', 'true', true);
    return new;
end;
$$;

revoke execute on function public.prepare_inventory_movement() from public;
revoke execute on function public.prepare_inventory_movement() from anon;
revoke execute on function public.prepare_inventory_movement() from authenticated;

create or replace function public.apply_inventory_movement()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
    update public.products
       set stock_quantity = new.new_quantity,
           updated_at = timezone('utc', now())
     where id = new.product_id;

    if not found then
        raise exception 'Product stock could not be synchronized';
    end if;

    perform set_config('app.inventory_syncing', 'false', true);
    return new;
end;
$$;

revoke execute on function public.apply_inventory_movement() from public;
revoke execute on function public.apply_inventory_movement() from anon;
revoke execute on function public.apply_inventory_movement() from authenticated;

drop trigger if exists prepare_inventory_movement
    on public.inventory_movements;
create trigger prepare_inventory_movement
before insert on public.inventory_movements
for each row execute function public.prepare_inventory_movement();

drop trigger if exists apply_inventory_movement
    on public.inventory_movements;
create trigger apply_inventory_movement
after insert on public.inventory_movements
for each row execute function public.apply_inventory_movement();

create or replace function public.guard_direct_product_stock_update()
returns trigger
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
begin
    if new.stock_quantity is distinct from old.stock_quantity
       and coalesce(auth.jwt() ->> 'role', '') <> 'service_role'
    then
        if not (
            coalesce(current_setting('app.inventory_syncing', true), 'false') = 'true'
            and pg_trigger_depth() > 1
        ) then
            raise exception 'Direct product stock changes are prohibited; create an inventory movement';
        end if;
    end if;

    return new;
end;
$$;

drop trigger if exists guard_direct_product_stock_update
    on public.products;
create trigger guard_direct_product_stock_update
before update of stock_quantity on public.products
for each row execute function public.guard_direct_product_stock_update();

revoke execute on function public.guard_direct_product_stock_update() from public;
revoke execute on function public.guard_direct_product_stock_update() from anon;
revoke execute on function public.guard_direct_product_stock_update() from authenticated;

revoke execute on function public.guard_admin_profile_authorization() from public;
revoke execute on function public.guard_admin_profile_authorization() from anon;
revoke execute on function public.guard_admin_profile_authorization() from authenticated;

-- The original migration requires quantity > 0 for every movement.
-- Adjustments to an empty target stock are valid, so replace that constraint
-- with a nonnegative quantity constraint and enforce positive quantity for
-- stock_in/stock_out in the trigger above.
do $$
begin
    if exists (
        select 1
        from pg_constraint
        where conname = 'inventory_quantity_positive'
          and conrelid = 'public.inventory_movements'::regclass
    ) then
        alter table public.inventory_movements
            drop constraint inventory_quantity_positive;
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conname = 'inventory_quantity_nonnegative'
          and conrelid = 'public.inventory_movements'::regclass
    ) then
        alter table public.inventory_movements
            add constraint inventory_quantity_nonnegative
            check (quantity >= 0);
    end if;
end;
$$;

-- Ensure optional reason text is meaningful.
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'inventory_movement_reason_not_blank'
          and conrelid = 'public.inventory_movements'::regclass
    ) then
        alter table public.inventory_movements
            add constraint inventory_movement_reason_not_blank
            check (reason is null or btrim(reason) <> '');
    end if;
end;
$$;
