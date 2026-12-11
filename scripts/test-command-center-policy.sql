begin;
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

set constraints all deferred;
insert into public.aaa_command_center_private(owner_user_id,snapshot) values ('d5591101-5421-43ba-b3a1-cbd6e72519d1', '{"schemaVersion":1,"asOf":"2026-12-11T19:00:00Z","test":true}');
do $$
begin
  if has_table_privilege('anon','public.aaa_command_center_private','select') then raise exception 'anon table select'; end if;
  if has_function_privilege('anon','public.aaa_command_center_snapshot()','execute') then raise exception 'anon execute'; end if;
  if has_table_privilege('authenticated','public.aaa_command_center_private','INSERT,UPDATE,DELETE') then raise exception 'client write'; end if;
  if has_function_privilege('service_role','public.aaa_command_center_snapshot()','execute') then raise exception 'service_role explicit call'; end if;
  if not (select relrowsecurity and relforcerowsecurity from pg_class where oid='public.aaa_command_center_private'::regclass) then raise exception 'RLS missing'; end if;
  if (select prosecdef from pg_proc where oid='public.aaa_command_center_snapshot()'::regprocedure) then raise exception 'definer'; end if;
end $$;
set local role authenticated;
select set_config('request.jwt.claim.sub','d5591101-5421-43ba-b3a1-cbd6e72519d2',true),
       set_config('request.jwt.claims','{"sub":"d5591101-5421-43ba-b3a1-cbd6e72519d2","role":"authenticated","is_anonymous":false}',true);
do $$begin
  if public.aaa_command_center_snapshot() is not null then raise exception 'non-owner RPC returned row'; end if;
  if (select count(*) from public.aaa_command_center_private) <> 0 then raise exception 'non-owner direct table returned row'; end if;
end$$;
select set_config('request.jwt.claim.sub','d5591101-5421-43ba-b3a1-cbd6e72519d1',true),
       set_config('request.jwt.claims','{"sub":"d5591101-5421-43ba-b3a1-cbd6e72519d1","role":"authenticated","is_anonymous":true}',true);
do $$begin
  if public.aaa_command_center_snapshot() is not null then raise exception 'anonymous JWT returned row'; end if;
end$$;
select set_config('request.jwt.claims','{"sub":"d5591101-5421-43ba-b3a1-cbd6e72519d1","role":"authenticated","is_anonymous":false}',true);
do $$begin
  if (public.aaa_command_center_snapshot()->>'test') = 'false' then raise exception 'owner missing row'; end if;
  if (select count(*) from public.aaa_command_center_private) <> 1 then raise exception 'owner direct visibility wrong'; end if;
end$$;
rollback;
select '11 privilege and RLS assertions executed inside rolled-back fixture; no production data written' as test, to_regclass('public.aaa_command_center_private') is null as table_absent, to_regprocedure('public.aaa_command_center_snapshot()') is null as rpc_absent;
