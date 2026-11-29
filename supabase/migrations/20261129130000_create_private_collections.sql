create table public.collections (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
    name text not null check (length(btrim(name)) > 0),
    created_at timestamptz not null default now(),
    unique (id, owner_id)
);

create table public.predictions (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users (id) on delete cascade,
    source text not null check (source in ('catalog', 'manual')),
    player_id text,
    player_name text,
    snapshot_details jsonb not null default '{}'::jsonb
        check (jsonb_typeof(snapshot_details) = 'object'),
    snapshot_date date not null,
    forecast_date date not null,
    snapshot_value_eur numeric not null,
    predicted_value_eur numeric not null,
    model_version text not null,
    created_at timestamptz not null default now(),
    unique (id, owner_id)
);

create table public.collection_items (
    collection_id uuid not null,
    prediction_id uuid not null,
    owner_id uuid not null default auth.uid(),
    created_at timestamptz not null default now(),
    primary key (collection_id, prediction_id),
    foreign key (collection_id, owner_id)
        references public.collections (id, owner_id) on delete cascade,
    foreign key (prediction_id, owner_id)
        references public.predictions (id, owner_id) on delete cascade
);

create index collections_owner_idx on public.collections (owner_id);
create index predictions_owner_idx on public.predictions (owner_id);
create index collection_items_prediction_owner_idx
    on public.collection_items (prediction_id, owner_id);

alter table public.collections enable row level security;
alter table public.predictions enable row level security;
alter table public.collection_items enable row level security;

-- Replace the project's default grants with the privileges ScoutX uses.
revoke all on public.collections, public.predictions, public.collection_items
    from public, anon, authenticated, service_role;

grant select, insert, delete on public.collections to authenticated;
grant update (name) on public.collections to authenticated;
grant select, insert, delete on public.collection_items to authenticated;
grant select, delete on public.predictions to authenticated;
grant insert, select on public.predictions to service_role;

create policy collections_select_own on public.collections
    for select to authenticated using (owner_id = (select auth.uid()));

create policy collections_insert_own on public.collections
    for insert to authenticated with check (owner_id = (select auth.uid()));

create policy collections_update_own on public.collections
    for update to authenticated
    using (owner_id = (select auth.uid()))
    with check (owner_id = (select auth.uid()));

create policy collections_delete_own on public.collections
    for delete to authenticated using (owner_id = (select auth.uid()));

create policy predictions_select_own on public.predictions
    for select to authenticated using (owner_id = (select auth.uid()));

create policy predictions_delete_own on public.predictions
    for delete to authenticated using (owner_id = (select auth.uid()));

create policy collection_items_select_own on public.collection_items
    for select to authenticated using (owner_id = (select auth.uid()));

create policy collection_items_insert_own on public.collection_items
    for insert to authenticated with check (owner_id = (select auth.uid()));

create policy collection_items_delete_own on public.collection_items
    for delete to authenticated using (owner_id = (select auth.uid()));
