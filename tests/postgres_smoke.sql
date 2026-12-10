begin;

insert into public.pages (
    url, status, content_hash, first_seen_at, last_checked_at, last_changed_at
) values (
    'https://www.pict.live/single/ci-smoke-acme',
    'parsed',
    'smoke-hash',
    now(),
    now(),
    now()
);

insert into public.interviews (
    id, source_url, company, company_slug, role, role_family, batch,
    data_json
) values (
    'ci-smoke-acme',
    'https://www.pict.live/single/ci-smoke-acme',
    'Acme Engineering',
    'acme-engineering',
    'Software Developer',
    'sde',
    '2027',
    '{"id":"ci-smoke-acme","source_url":"https://www.pict.live/single/ci-smoke-acme","company":"Acme Engineering","role":"Software Developer","batch":"2027","rounds":[{"round_number":1,"round_name":"Technical Round","description":"Discussed database indexing and deadlocks.","questions":["Explain database deadlocks."]}],"questions":["Explain database deadlocks."],"technologies":["PostgreSQL"],"tips":[],"comments":[]}'::jsonb
);

set local role anon;

do $$
declare
    v_count bigint;
    v_rows integer;
    v_status jsonb;
begin
    select count(*) into v_rows
      from public.search_interviews('deadlocks', 'Acme Engineering', 'sde', '2027', 10);
    if v_rows <> 1 then
        raise exception 'search_interviews returned %, expected 1', v_rows;
    end if;

    select public.count_company_interviews('Acme Engineering') into v_count;
    if v_count <> 1 then
        raise exception 'count_company_interviews returned %, expected 1', v_count;
    end if;

    select count(*) into v_rows
      from public.get_company_interviews('Acme Engineering', 50);
    if v_rows <> 1 then
        raise exception 'get_company_interviews returned %, expected 1', v_rows;
    end if;

    select count(*) into v_rows
      from public.list_interview_companies(1)
     where company = 'Acme Engineering';
    if v_rows <> 1 then
        raise exception 'list_interview_companies did not return Acme Engineering';
    end if;

    v_status := public.get_pict_data_status();
    if v_status ->> 'experience_count' <> '1' then
        raise exception 'get_pict_data_status has unexpected experience count: %', v_status;
    end if;
    if v_status -> 'pages_by_status' ->> 'parsed' <> '1' then
        raise exception 'get_pict_data_status has unexpected page counts: %', v_status;
    end if;

    begin
        perform 1 from public.pages;
        raise exception 'anon unexpectedly has direct SELECT on pages';
    exception
        when insufficient_privilege then
            null;
    end;

    begin
        insert into public.pages(url, status)
        values ('https://www.pict.live/single/anon-write-attempt', 'discovered');
        raise exception 'anon unexpectedly has INSERT on pages';
    exception
        when insufficient_privilege then
            null;
    end;
    begin
        perform 1 from public.interviews;
        raise exception 'anon unexpectedly has direct SELECT on interviews';
    exception when insufficient_privilege then null;
    end;
    begin
        perform 1 from public.crawl_runs;
        raise exception 'anon unexpectedly has direct SELECT on crawl_runs';
    exception when insufficient_privilege then null;
    end;
    if public.get_experience('ci-smoke-acme', null) ->> 'id' <> 'ci-smoke-acme' then
        raise exception 'get_experience did not return smoke record';
    end if;
    if (public.get_experience('ci-smoke-acme', null) -> 'data_json') ? 'comments' then
        raise exception 'public projection leaked comments';
    end if;
end;
$$;

rollback;
