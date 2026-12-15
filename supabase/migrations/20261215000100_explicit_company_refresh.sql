-- Explicit refreshes share the existing queue budget and cooldown with search misses.
alter table public.company_refresh_requests add column workflow_run_id bigint;

create function public.reserve_company_refresh(p_company text, p_user_id uuid, p_allow_indexed boolean)
returns text
language plpgsql security definer
set search_path = public, extensions, pg_temp
as $$
declare
  company_key text := trim(both '-' from regexp_replace(lower(btrim(p_company)), '[^a-z0-9]+', '-', 'g'));
  cutoff timestamptz;
begin
  if p_user_id is null or company_key is null or company_key = '' or char_length(p_company) > 120 then
    return 'invalid_company';
  end if;

  perform pg_advisory_xact_lock(hashtext('pict-live-company-refresh'));
  cutoff := clock_timestamp() - interval '24 hours';

  if p_allow_indexed is not true and public.count_company_interviews(p_company) > 0 then
    return 'already_indexed';
  end if;

  delete from public.company_refresh_requests where requested_at <= cutoff;

  if exists (select 1 from public.company_refresh_requests where company_slug = company_key) then
    return 'recently_requested';
  end if;

  if (select count(*) from public.company_refresh_requests) >= 12
     or (select count(*) from public.company_refresh_requests where requested_by = p_user_id) >= 3 then
    return 'limit_reached';
  end if;

  insert into public.company_refresh_requests (company_slug, requested_by, requested_at)
  values (company_key, p_user_id, clock_timestamp());
  return 'reserved';
end;
$$;

-- Keep older Edge Function deployments working during rollout.
create or replace function public.reserve_company_refresh(p_company text, p_user_id uuid)
returns text
language sql security definer
set search_path = public, pg_temp
as $$
  select public.reserve_company_refresh(p_company, p_user_id, false);
$$;

create function public.record_company_refresh_run(p_company text, p_user_id uuid, p_run_id bigint)
returns void
language sql security definer
set search_path = public, pg_temp
as $$
  update public.company_refresh_requests
  set workflow_run_id = p_run_id
  where company_slug = trim(both '-' from regexp_replace(lower(btrim(p_company)), '[^a-z0-9]+', '-', 'g'))
    and requested_by = p_user_id
    and workflow_run_id is null
    and p_run_id > 0;
$$;

create function public.get_company_refresh_run(p_company text)
returns bigint
language sql security definer stable
set search_path = public, pg_temp
as $$
  select workflow_run_id
  from public.company_refresh_requests
  where company_slug = trim(both '-' from regexp_replace(lower(btrim(p_company)), '[^a-z0-9]+', '-', 'g'))
    and requested_at > now() - interval '24 hours';
$$;

revoke all on function public.reserve_company_refresh(text, uuid, boolean) from public, anon, authenticated;
revoke all on function public.record_company_refresh_run(text, uuid, bigint) from public, anon, authenticated;
revoke all on function public.get_company_refresh_run(text) from public, anon, authenticated;
grant execute on function public.reserve_company_refresh(text, uuid, boolean) to service_role;
grant execute on function public.record_company_refresh_run(text, uuid, bigint) to service_role;
grant execute on function public.get_company_refresh_run(text) to service_role;
