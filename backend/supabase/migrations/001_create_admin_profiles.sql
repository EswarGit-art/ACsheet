create table if not exists public.admin_profiles (
    id uuid primary key references auth.users(id) on delete cascade,
    full_name text,
    email text,
    role text not null default 'admin',
    is_active boolean not null default true,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    constraint admin_profiles_role_check check (role in ('admin', 'owner'))
);

create index if not exists admin_profiles_active_idx
    on public.admin_profiles (is_active);
