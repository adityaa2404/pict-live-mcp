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

-- Verify every application RPC is private to the Edge Function's service_role client.
do $$
declare
    fn regprocedure;
    protected_functions regprocedure[] := array[
        'public.get_experience(text,text)'::regprocedure,
        'public.search_interviews(text,text,text,text,integer)'::regprocedure,
        'public.list_interview_companies(integer)'::regprocedure,
        'public.count_company_interviews(text)'::regprocedure,
        'public.get_company_interviews(text,integer,integer)'::regprocedure,
        'public.get_pict_data_status()'::regprocedure,
        'public.reserve_company_refresh(text,uuid)'::regprocedure,
        'public.reserve_company_refresh(text,uuid,boolean)'::regprocedure,
        'public.record_company_refresh_run(text,uuid,bigint)'::regprocedure,
        'public.get_company_refresh_run(text)'::regprocedure
    ];
begin
    foreach fn in array protected_functions loop
        if has_function_privilege('anon', fn, 'EXECUTE') then
            raise exception 'anon unexpectedly has EXECUTE on %', fn;
        end if;
        if has_function_privilege('authenticated', fn, 'EXECUTE') then
            raise exception 'authenticated unexpectedly has EXECUTE on %', fn;
        end if;
        if not has_function_privilege('service_role', fn, 'EXECUTE') then
            raise exception 'service_role is missing EXECUTE on %', fn;
        end if;
    end loop;

    if has_function_privilege('anon', 'public.public_interview_payload(jsonb)'::regprocedure, 'EXECUTE')
       or has_function_privilege('authenticated', 'public.public_interview_payload(jsonb)'::regprocedure, 'EXECUTE')
       or has_function_privilege('service_role', 'public.public_interview_payload(jsonb)'::regprocedure, 'EXECUTE') then
        raise exception 'private JSON sanitization helper is executable by an API role';
    end if;
end;
$$;

-- Prove an unauthenticated Data API role cannot invoke an RPC directly.
set local role anon;
do $$
begin
    begin
        perform public.get_pict_data_status();
        raise exception 'anon unexpectedly invoked get_pict_data_status';
    exception
        when insufficient_privilege then null;
    end;

    begin
        perform 1 from public.pages;
        raise exception 'anon unexpectedly has direct SELECT on pages';
    exception
        when insufficient_privilege then null;
    end;
end;
$$;
reset role;

-- A signed-in Data API role is also denied; authentication alone does not bypass MCP.
set local role authenticated;
do $$
begin
    begin
        perform * from public.search_interviews('deadlocks', 'Acme Engineering', 'sde', '2027', 10);
        raise exception 'authenticated unexpectedly invoked search_interviews';
    exception
        when insufficient_privilege then null;
    end;

    begin
        perform 1 from public.interviews;
        raise exception 'authenticated unexpectedly has direct SELECT on interviews';
    exception
        when insufficient_privilege then null;
    end;
end;
$$;
reset role;

-- The trusted Edge Function database role can use the read RPCs.
set local role service_role;
do $$
declare
    v_count bigint;
    v_rows integer;
    v_status jsonb;
    v_experience jsonb;
    v_requester uuid;
begin
    select count(*) into v_rows
      from public.search_interviews('deadlocks', 'Acme Engineering', 'sde', '2027', 10);
    if v_rows <> 1 then
        raise exception 'service_role search_interviews returned %, expected 1', v_rows;
    end if;

    select public.count_company_interviews('Acme Engineering') into v_count;
    if v_count <> 1 then
        raise exception 'service_role count_company_interviews returned %, expected 1', v_count;
    end if;

    select count(*) into v_rows
      from public.get_company_interviews('Acme Engineering', 50, 0);
    if v_rows <> 1 then
        raise exception 'service_role get_company_interviews returned %, expected 1', v_rows;
    end if;

    select count(*) into v_rows
      from public.list_interview_companies(1)
     where company = 'Acme Engineering';
    if v_rows <> 1 then
        raise exception 'service_role list_interview_companies did not return Acme Engineering';
    end if;

    v_status := public.get_pict_data_status();
    if v_status ->> 'experience_count' <> '1' then
        raise exception 'get_pict_data_status has unexpected experience count: %', v_status;
    end if;
    if v_status -> 'pages_by_status' ->> 'parsed' <> '1' then
        raise exception 'get_pict_data_status has unexpected page counts: %', v_status;
    end if;

    v_experience := public.get_experience('ci-smoke-acme', null);
    if v_experience ->> 'id' <> 'ci-smoke-acme' then
        raise exception 'get_experience did not return smoke record';
    end if;
    if (v_experience -> 'data_json') ? 'comments' then
        raise exception 'public projection leaked comments';
    end if;

    if public.reserve_company_refresh('Acme Engineering', '00000000-0000-0000-0000-000000000001') <> 'already_indexed' then
        raise exception 'refresh reserved for an indexed company';
    end if;
    if public.reserve_company_refresh('Acme Engineering', '00000000-0000-0000-0000-000000000002', true) <> 'reserved' then
        raise exception 'an explicit refresh should allow an indexed company';
    end if;
    if public.reserve_company_refresh('Acme Engineering', '00000000-0000-0000-0000-000000000003', true) <> 'recently_requested' then
        raise exception 'an explicit refresh bypassed the shared company cooldown';
    end if;
    perform public.record_company_refresh_run('Acme Engineering', '00000000-0000-0000-0000-000000000002', 123);
    if public.get_company_refresh_run('Acme Engineering') is distinct from 123::bigint then
        raise exception 'the workflow run ID was not recorded';
    end if;
    if public.reserve_company_refresh('Amazon', '00000000-0000-0000-0000-000000000001') <> 'reserved' then
        raise exception 'refresh was not reserved for an absent company';
    end if;
    if public.reserve_company_refresh('Amazon!', '00000000-0000-0000-0000-000000000002') <> 'recently_requested' then
        raise exception 'refresh reservation did not deduplicate requests across users';
    end if;
    if public.reserve_company_refresh('PhonePe', '00000000-0000-0000-0000-000000000001') <> 'reserved' then
        raise exception 'the second request should fit the per-user budget';
    end if;
    if public.reserve_company_refresh('Barclays', '00000000-0000-0000-0000-000000000001') <> 'reserved' then
        raise exception 'the third request should fit the per-user budget';
    end if;
    if public.reserve_company_refresh('Nvidia', '00000000-0000-0000-0000-000000000001') <> 'limit_reached' then
        raise exception 'refresh reservation did not enforce the per-user budget';
    end if;
    for request_number in 2..9 loop
        v_requester := ('00000000-0000-0000-0000-' || lpad(request_number::text, 12, '0'))::uuid;
        if public.reserve_company_refresh('Unindexed Company ' || request_number, v_requester) <> 'reserved' then
            raise exception 'the request should fit the shared budget';
        end if;
    end loop;
    if public.reserve_company_refresh('Nvidia', '00000000-0000-0000-0000-000000000011', true) <> 'limit_reached' then
        raise exception 'refresh reservation did not enforce the shared budget';
    end if;
end;
$$;
reset role;

rollback;
