create table if not exists public.ai_settings (
    id uuid primary key default gen_random_uuid(),
    provider text not null default 'not_configured',
    model text,
    base_url text,
    enabled boolean not null default false,
    rag_enabled boolean not null default false,
    updated_at timestamptz not null default timezone('utc', now()),
    constraint ai_settings_provider_check check (
        provider in ('not_configured', 'groq', 'openrouter', 'huggingface', 'openai_compatible')
    )
);

create unique index if not exists ai_settings_singleton_idx
    on public.ai_settings ((true));

alter table public.ai_settings enable row level security;

drop policy if exists "Active owners manage AI settings" on public.ai_settings;
create policy "Active owners manage AI settings"
    on public.ai_settings
    for all
    to authenticated
    using (public.is_active_owner())
    with check (public.is_active_owner());

create or replace function public.set_ai_settings_updated_at()
returns trigger
language plpgsql
security invoker
set search_path = public, pg_temp
as $$
begin
    new.updated_at = timezone('utc', now());
    return new;
end;
$$;

drop trigger if exists set_ai_settings_updated_at on public.ai_settings;
create trigger set_ai_settings_updated_at
before update on public.ai_settings
for each row execute function public.set_ai_settings_updated_at();
