-- PICT Live MCP: managed Postgres schema for the interview dataset.
-- Python ingestion writes through DATABASE_URL. The remote MCP Edge Function
-- validates user sessions, then calls read RPCs with a server-only service_role key.

create schema if not exists extensions;
create extension if not exists pg_trgm with schema extensions;

do $$
declare
    installed_schema text;
begin
    select n.nspname
      into installed_schema
      from pg_extension e
      join pg_namespace n on n.oid = e.extnamespace
     where e.extname = 'pg_trgm';

    if installed_schema is distinct from 'extensions' then
        execute 'alter extension pg_trgm set schema extensions';
    end if;
end;
$$;

create table if not exists public.pages (
    url text primary key,
    status text not null check (status in ('discovered', 'parsed', 'rejected', 'failed')),
    content_hash text,
    fail_count integer not null default 0 check (fail_count >= 0),
    last_error text,
    first_seen_at timestamptz not null default now(),
    last_checked_at timestamptz,
    last_changed_at timestamptz
);

create index if not exists pages_status_checked_idx
    on public.pages (status, last_checked_at);

create table if not exists public.interviews (
    id text primary key,
    source_url text not null unique references public.pages(url) on delete cascade,
    company text not null,
    company_slug text not null,
    role text,
    role_family text,
    employment_type text,
    batch text,
    branch text,
    interview_date text,
    published_at text,
    data_json jsonb not null,
    search_vector tsvector generated always as (
        setweight(to_tsvector('english', coalesce(company, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(role, '')), 'B') ||
        setweight(to_tsvector('english', coalesce(data_json::text, '')), 'C')
    ) stored,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists interviews_company_slug_idx on public.interviews (company_slug);
create index if not exists interviews_company_trgm_idx
    on public.interviews using gin (company extensions.gin_trgm_ops);
create index if not exists interviews_search_vector_idx
    on public.interviews using gin (search_vector);
create index if not exists interviews_batch_idx on public.interviews (batch);
create index if not exists interviews_date_idx on public.interviews (interview_date desc);

create or replace function public.search_interviews(
    search_query text default '',
    filter_company text default null,
    filter_role_family text default null,
    filter_batch text default null,
    match_limit integer default 10
)
returns table (
    id text,
    source_url text,
    company text,
    role text,
    batch text,
    branch text,
    interview_date text,
    technologies jsonb,
    data_json jsonb,
    rank real
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
    with input as (
        select
            lower(trim(both '-' from regexp_replace(lower(coalesce(filter_company, '')), '[^a-z0-9]+', '-', 'g'))) as company_slug,
            websearch_to_tsquery('english', coalesce(nullif(trim(search_query), ''), '')) as tsq
    )
    select
        i.id,
        i.source_url,
        i.company,
        i.role,
        i.batch,
        i.branch,
        i.interview_date,
        coalesce(i.data_json -> 'technologies', '[]'::jsonb),
        i.data_json,
        (
            case when nullif(trim(search_query), '') is null then 0::real
                 else ts_rank_cd(i.search_vector, input.tsq) end
            + case when coalesce(filter_company, '') = '' then 0::real
                   else extensions.similarity(i.company, filter_company) * 0.25 end
        )::real as rank
    from public.interviews i
    cross join input
    where
        (nullif(trim(search_query), '') is null or i.search_vector @@ input.tsq)
        and (
            coalesce(filter_company, '') = ''
            or i.company_slug = input.company_slug
            or i.company_slug like input.company_slug || '%'
            or i.company % filter_company
        )
        and (coalesce(filter_role_family, '') = '' or i.role_family = lower(filter_role_family))
        and (coalesce(filter_batch, '') = '' or i.batch = filter_batch)
    order by 10 desc, i.interview_date desc nulls last, i.company
    limit greatest(1, least(coalesce(match_limit, 10), 50));
$$;

create or replace function public.list_interview_companies(min_count integer default 1)
returns table (company text, company_slug text, experience_count bigint)
language sql
stable
security invoker
set search_path = public
as $$
    select i.company, i.company_slug, count(*)::bigint
    from public.interviews i
    group by i.company, i.company_slug
    having count(*) >= greatest(1, coalesce(min_count, 1))
    order by i.company collate "C";
$$;

create or replace function public.count_company_interviews(p_company text)
returns bigint
language sql
stable
security invoker
set search_path = public, extensions
as $$
    with input as (
        select lower(trim(both '-' from regexp_replace(lower(coalesce(p_company, '')), '[^a-z0-9]+', '-', 'g'))) as slug
    )
    select count(*)::bigint
    from public.interviews i
    cross join input
    where i.company_slug = input.slug
       or i.company_slug like input.slug || '%'
       or i.company % p_company;
$$;

create or replace function public.get_company_interviews(p_company text, p_limit integer default 50)
returns table (
    id text,
    source_url text,
    company text,
    role text,
    batch text,
    interview_date text,
    data_json jsonb
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
    with input as (
        select lower(trim(both '-' from regexp_replace(lower(coalesce(p_company, '')), '[^a-z0-9]+', '-', 'g'))) as slug
    )
    select i.id, i.source_url, i.company, i.role, i.batch, i.interview_date, i.data_json
    from public.interviews i
    cross join input
    where i.company_slug = input.slug
       or i.company_slug like input.slug || '%'
       or i.company % p_company
    order by
        case when i.company_slug = input.slug then 0
             when i.company_slug like input.slug || '%' then 1 else 2 end,
        i.interview_date desc nulls last,
        i.company
    limit greatest(1, least(coalesce(p_limit, 50), 50));
$$;

create or replace function public.get_pict_data_status()
returns jsonb
language sql
stable
security definer
set search_path = public, pg_temp
as $$
    select jsonb_build_object(
        'experience_count', (select count(*) from public.interviews),
        'pages_by_status', coalesce((
            select jsonb_object_agg(status, n)
            from (select status, count(*)::integer as n from public.pages group by status) counts
        ), '{}'::jsonb),
        'last_crawl_at', (select max(last_checked_at) from public.pages)
    );
$$;


create table if not exists public.crawl_runs (
  id bigserial primary key,
  trigger text not null default 'manual' check (trigger in ('manual','schedule','other')),
  started_at timestamptz not null default now(),
  completed_at timestamptz,
  status text not null default 'running' check (status in ('running','succeeded','failed')),
  discovered_count integer not null default 0, parsed_count integer not null default 0,
  rejected_count integer not null default 0, failed_count integer not null default 0,
  error_summary text
);

alter table public.pages enable row level security;
alter table public.interviews enable row level security;
alter table public.crawl_runs enable row level security;

create or replace function public.public_interview_payload(p_data jsonb)
returns jsonb language sql immutable set search_path = pg_catalog
as $$ select coalesce(p_data, '{}'::jsonb) - 'comments' $$;

create or replace function public.get_experience(p_id text default null, p_source_url text default null)
returns jsonb language sql stable security definer set search_path = public, pg_temp
as $$
  select jsonb_build_object('id', i.id, 'source_url', i.source_url, 'company', i.company,
    'role', i.role, 'batch', i.batch, 'branch', i.branch, 'interview_date', i.interview_date,
    'data_json', public.public_interview_payload(i.data_json))
  from public.interviews i
  where (p_id is not null and i.id = p_id) or (p_source_url is not null and i.source_url = p_source_url)
  limit 1;
$$;

create or replace function public.search_interviews(
  search_query text default '', filter_company text default null, filter_role_family text default null,
  filter_batch text default null, match_limit integer default 10
)
returns table (id text, source_url text, company text, role text, batch text, branch text,
  interview_date text, technologies jsonb, data_json jsonb, rank real)
language sql stable security definer set search_path = public, extensions, pg_temp
as $$
  with input as (
    select lower(trim(both '-' from regexp_replace(lower(coalesce(filter_company, '')), '[^a-z0-9]+', '-', 'g'))) as company_slug,
      websearch_to_tsquery('english', coalesce(nullif(trim(search_query), ''), '')) as tsq
  )
  select i.id, i.source_url, i.company, i.role, i.batch, i.branch, i.interview_date,
    coalesce(i.data_json -> 'technologies', '[]'::jsonb), public.public_interview_payload(i.data_json),
    (case when nullif(trim(search_query), '') is null then 0::real else ts_rank_cd(i.search_vector, input.tsq) end
      + case when coalesce(filter_company, '') = '' then 0::real else extensions.similarity(i.company, filter_company) * 0.25 end)::real
  from public.interviews i cross join input
  where (nullif(trim(search_query), '') is null or i.search_vector @@ input.tsq)
    and (coalesce(filter_company, '') = '' or i.company_slug = input.company_slug
      or i.company_slug like input.company_slug || '%' or i.company % filter_company)
    and (coalesce(filter_role_family, '') = '' or i.role_family = lower(filter_role_family))
    and (coalesce(filter_batch, '') = '' or i.batch = filter_batch)
  order by 10 desc, i.interview_date desc nulls last, i.company
  limit greatest(1, least(coalesce(match_limit, 10), 50));
$$;

create or replace function public.list_interview_companies(min_count integer default 1)
returns table (company text, company_slug text, experience_count bigint)
language sql stable security definer set search_path = public, pg_temp
as $$
  select i.company, i.company_slug, count(*)::bigint from public.interviews i
  group by i.company, i.company_slug having count(*) >= greatest(1, coalesce(min_count, 1))
  order by i.company collate "C" limit 500;
$$;

create or replace function public.count_company_interviews(p_company text)
returns bigint language sql stable security definer set search_path = public, extensions, pg_temp
as $$
  with input as (select lower(trim(both '-' from regexp_replace(lower(coalesce(p_company, '')), '[^a-z0-9]+', '-', 'g'))) as slug)
  select count(*)::bigint from public.interviews i cross join input
  where i.company_slug = input.slug or i.company_slug like input.slug || '%' or i.company % p_company;
$$;

drop function if exists public.get_company_interviews(text, integer);

create or replace function public.get_company_interviews(p_company text, p_limit integer default 50, p_offset integer default 0)
returns table (id text, source_url text, company text, role text, batch text, interview_date text, data_json jsonb)
language sql stable security definer set search_path = public, extensions, pg_temp
as $$
  with input as (select lower(trim(both '-' from regexp_replace(lower(coalesce(p_company, '')), '[^a-z0-9]+', '-', 'g'))) as slug)
  select i.id, i.source_url, i.company, i.role, i.batch, i.interview_date, public.public_interview_payload(i.data_json)
  from public.interviews i cross join input
  where i.company_slug = input.slug or i.company_slug like input.slug || '%' or i.company % p_company
  order by case when i.company_slug = input.slug then 0 when i.company_slug like input.slug || '%' then 1 else 2 end,
    i.interview_date desc nulls last, i.company
  limit greatest(1, least(coalesce(p_limit, 50), 50)) offset greatest(0, least(coalesce(p_offset, 0), 10000));
$$;

create or replace function public.get_pict_data_status()
returns jsonb language sql stable security definer set search_path = public, pg_temp
as $$
  select jsonb_build_object(
    'experience_count', (select count(*) from public.interviews),
    'pages_by_status', coalesce((select jsonb_object_agg(status, n) from
      (select status, count(*)::integer as n from public.pages group by status) counts), '{}'::jsonb),
    'last_crawl_at', (select max(completed_at) from public.crawl_runs where status = 'succeeded'),
    'last_run', (select to_jsonb(r) - 'id' - 'error_summary' from public.crawl_runs r order by started_at desc limit 1)
  );
$$;

revoke all on public.pages, public.interviews, public.crawl_runs from anon, authenticated;
revoke all on all functions in schema public from public;
revoke execute on function public.get_experience(text,text) from anon, authenticated;
revoke execute on function public.search_interviews(text,text,text,text,integer) from anon, authenticated;
revoke execute on function public.list_interview_companies(integer) from anon, authenticated;
revoke execute on function public.count_company_interviews(text) from anon, authenticated;
revoke execute on function public.get_company_interviews(text,integer,integer) from anon, authenticated;
revoke execute on function public.get_pict_data_status() from anon, authenticated;
grant execute on function public.get_experience(text,text) to service_role;
grant execute on function public.search_interviews(text,text,text,text,integer) to service_role;
grant execute on function public.list_interview_companies(integer) to service_role;
grant execute on function public.count_company_interviews(text) to service_role;
grant execute on function public.get_company_interviews(text,integer,integer) to service_role;
grant execute on function public.get_pict_data_status() to service_role;
revoke all on function public.public_interview_payload(jsonb) from public, anon, authenticated, service_role;

-- New public-schema functions must be explicitly granted to service_role.
alter default privileges for role postgres
  revoke execute on functions from public;
alter default privileges for role postgres in schema public
  revoke execute on functions from anon, authenticated, service_role;
