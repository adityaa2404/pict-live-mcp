-- Admission control is shared by all Edge Function instances. The actual crawl
-- runs in the existing GitHub Actions worker with its source authorization gate.
create table public.company_refresh_requests (
  company_slug text primary key,
  requested_by uuid not null,
  requested_at timestamptz not null
);

alter table public.company_refresh_requests enable row level security;
revoke all on table public.company_refresh_requests from public, anon, authenticated, service_role;

create function public.reserve_company_refresh(p_company text, p_user_id uuid)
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

  -- Serialize budget checks with inserts so parallel MCP calls cannot race.
  perform pg_advisory_xact_lock(hashtext('pict-live-company-refresh'));
  cutoff := clock_timestamp() - interval '24 hours';

  if public.count_company_interviews(p_company) > 0 then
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

revoke all on function public.reserve_company_refresh(text, uuid) from public, anon, authenticated;
grant execute on function public.reserve_company_refresh(text, uuid) to service_role;
