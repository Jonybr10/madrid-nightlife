\set ON_ERROR_STOP on
-- Isolated psql fixture only. Never run on hosted Supabase or against a production database.
begin;
do $$begin
  if inet_server_addr() is not null or current_database() <> 'aaa_policy_fixture' then
    raise exception 'Command Center fixture requires named isolated Unix-socket database';
  end if;
end$$;
-- Use the exact source policy instead of copying stale DDL into a test.
\ir ../database/command-center-owner-policy.sql

set constraints all deferred;
insert into public.aaa_command_center_private(owner_user_id,snapshot) values ('d5591101-5421-43ba-b3a1-cbd6e72519d1', '{"schemaVersion":1,"asOf":"2026-12-11T19:00:00Z","test":true}');
do $$
begin
  if has_table_privilege('anon','public.aaa_command_center_private','select') then raise exception 'anon table select'; end if;
  if has_function_privilege('anon','public.aaa_command_center_snapshot()','execute') then raise exception 'anon execute'; end if;
  if has_table_privilege('authenticated','public.aaa_command_center_private','INSERT,UPDATE,DELETE') then raise exception 'client write'; end if;
  if has_function_privilege('service_role','public.aaa_command_center_snapshot()','execute') then raise exception 'service_role explicit call'; end if;
  if (select relrowsecurity and relforcerowsecurity from pg_class where oid='public.aaa_command_center_private'::regclass) is distinct from true then raise exception 'RLS missing'; end if;
  if (select prosecdef from pg_proc where oid='public.aaa_command_center_snapshot()'::regprocedure) is distinct from false then raise exception 'not security invoker'; end if;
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
  if (select count(*) from public.aaa_command_center_private) <> 0 then raise exception 'anonymous JWT direct table returned row'; end if;
end$$;
select set_config('request.jwt.claims','{"sub":"d5591101-5421-43ba-b3a1-cbd6e72519d1","role":"authenticated"}',true);
do $$begin
  if public.aaa_command_center_snapshot() is not null then raise exception 'missing anonymous claim returned row'; end if;
  if (select count(*) from public.aaa_command_center_private) <> 0 then raise exception 'missing anonymous claim direct table returned row'; end if;
end$$;
select set_config('request.jwt.claims','{"sub":"d5591101-5421-43ba-b3a1-cbd6e72519d1","role":"authenticated","is_anonymous":false}',true);
do $$begin
  if (public.aaa_command_center_snapshot()->>'test') is distinct from 'true' then raise exception 'owner missing or incorrect row'; end if;
  if (select count(*) from public.aaa_command_center_private) <> 1 then raise exception 'owner direct visibility wrong'; end if;
end$$;
rollback;
do $$begin
  if to_regclass('public.aaa_command_center_private') is not null then raise exception 'fixture table still exists'; end if;
  if to_regprocedure('public.aaa_command_center_snapshot()') is not null then raise exception 'fixture RPC still exists'; end if;
end$$;
select '16 privilege/RLS/rollback assertions passed; synthetic local fixture only' as test;
