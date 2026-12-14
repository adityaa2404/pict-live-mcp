import type { SupabaseClient } from '@supabase/supabase-js';
import { createCompanyRefresh } from './company-refresh.ts';

Deno.test('a reserved company refresh dispatches the existing bounded ingestion workflow', async () => {
  const db = {
    rpc(name: string, args: { p_company: string; p_user_id: string }) {
      if (name !== 'reserve_company_refresh' || args.p_company !== 'Amazon' || args.p_user_id !== 'test-user') {
        throw new Error('Unexpected reservation.');
      }
      return Promise.resolve({ data: 'reserved', error: null });
    },
  } as unknown as SupabaseClient;

  const refresh = createCompanyRefresh(db, 'test-user', 'fake-token', (_url, options) => {
    const request = JSON.parse(String(options?.body));
    if (request.ref !== 'main' || request.inputs.company !== 'Amazon') {
      throw new Error('Unexpected workflow payload.');
    }
    return Promise.resolve(new Response(null, { status: 204 }));
  });

  const result = await refresh('Amazon');
  if (result.status !== 'queued') throw new Error('Expected the refresh to be queued.');
});

Deno.test('an indexed, duplicate, or rate-limited company does not dispatch', async () => {
  for (const status of ['already_indexed', 'recently_requested', 'limit_reached']) {
    const db = {
      rpc: () => Promise.resolve({ data: status, error: null }),
    } as unknown as SupabaseClient;
    const refresh = createCompanyRefresh(db, 'test-user', 'fake-token', () => {
      throw new Error('This refresh must not dispatch.');
    });
    if ((await refresh('Amazon')).status !== status) throw new Error('Unexpected status.');
  }
});

Deno.test('a rejected workflow dispatch is never reported as queued', async () => {
  const db = {
    rpc: () => Promise.resolve({ data: 'reserved', error: null }),
  } as unknown as SupabaseClient;
  const refresh = createCompanyRefresh(db, 'test-user', 'fake-token', () =>
    Promise.resolve(new Response(null, { status: 403 }))
  );
  if ((await refresh('Amazon')).status !== 'unavailable') throw new Error('Expected an unavailable refresh.');
});
