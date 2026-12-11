-- AAA private Command Center: operator-owned current snapshot, no browser writes.
-- Deploy only after an administrator has independently verified the intended Auth owner.
create table public.aaa_command_center_private (
  owner_user_id uuid primary key references auth.users(id) on delete cascade deferrable initially immediate,
  snapshot jsonb not null
    check (jsonb_typeof(snapshot) = 'object')
    check (snapshot ? 'schemaVersion' and snapshot -> 'schemaVersion' = '1'::jsonb)
    check (snapshot ? 'asOf' and jsonb_typeof(snapshot -> 'asOf') = 'string')
    check (octet_length(snapshot::text) <= 262144),
  written_at timestamptz not null default now()
);
create unique index aaa_command_center_one_owner on public.aaa_command_center_private ((true));
alter table public.aaa_command_center_private enable row level security;
alter table public.aaa_command_center_private force row level security;
revoke all on table public.aaa_command_center_private from public, anon, authenticated, service_role;
grant select on table public.aaa_command_center_private to authenticated;
create policy aaa_command_center_owner_select on public.aaa_command_center_private
  for select to authenticated
  using ((select auth.uid()) = owner_user_id
    and ((select auth.jwt()) ->> 'is_anonymous') = 'false');
create function public.aaa_command_center_snapshot()
returns jsonb
language sql stable security invoker
set search_path = ''
as $body$
  select s.snapshot
  from public.aaa_command_center_private s
  where s.owner_user_id = (select auth.uid())
$body$;
revoke all on function public.aaa_command_center_snapshot() from public, anon, authenticated, service_role;
grant execute on function public.aaa_command_center_snapshot() to authenticated;
comment on table public.aaa_command_center_private is
  'Single owner-only snapshot. Written by audited project operators; never export into Pages builds.';
