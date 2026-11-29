create table public.profiles (
    id uuid primary key default auth.uid() references auth.users (id) on delete cascade,
    display_name text not null check (char_length(btrim(display_name)) between 1 and 100)
);

alter table public.profiles enable row level security;

revoke all on public.profiles from public, anon, authenticated, service_role;
grant select, insert (display_name), update (display_name) on public.profiles to authenticated;

create policy profiles_select_own on public.profiles
    for select to authenticated using (id = (select auth.uid()));

create policy profiles_insert_own on public.profiles
    for insert to authenticated with check (id = (select auth.uid()));

create policy profiles_update_own on public.profiles
    for update to authenticated
    using (id = (select auth.uid()))
    with check (id = (select auth.uid()));
