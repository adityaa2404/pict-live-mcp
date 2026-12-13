-- Route all interview-data RPC access through the authenticated MCP Edge Function.
-- The initial migration may already have been applied with anon/authenticated grants;
-- revoke those existing privileges as well as PostgreSQL's default PUBLIC execute grant.

revoke execute on function public.get_experience(text,text) from public, anon, authenticated;
revoke execute on function public.search_interviews(text,text,text,text,integer) from public, anon, authenticated;
revoke execute on function public.list_interview_companies(integer) from public, anon, authenticated;
revoke execute on function public.count_company_interviews(text) from public, anon, authenticated;
revoke execute on function public.get_company_interviews(text,integer,integer) from public, anon, authenticated;
revoke execute on function public.get_pict_data_status() from public, anon, authenticated;

grant execute on function public.get_experience(text,text) to service_role;
grant execute on function public.search_interviews(text,text,text,text,integer) to service_role;
grant execute on function public.list_interview_companies(integer) to service_role;
grant execute on function public.count_company_interviews(text) to service_role;
grant execute on function public.get_company_interviews(text,integer,integer) to service_role;
grant execute on function public.get_pict_data_status() to service_role;

-- Keep the JSON sanitization helper private; SECURITY DEFINER RPCs call it as their owner.
revoke all on function public.public_interview_payload(jsonb) from public, anon, authenticated, service_role;

-- Remove an unnecessary helper grant left by the original public-read migration.
revoke execute on function extensions.similarity(text,text) from anon, authenticated;

-- Prevent future functions created by the migration owner from becoming PUBLIC-callable.
alter default privileges for role postgres
  revoke execute on functions from public;
alter default privileges for role postgres in schema public
  revoke execute on functions from anon, authenticated, service_role;
