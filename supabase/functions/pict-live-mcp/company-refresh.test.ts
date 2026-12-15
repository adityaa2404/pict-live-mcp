import type { SupabaseClient } from '@supabase/supabase-js';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { Client } from 'npm:@modelcontextprotocol/sdk@1.25.3/client/index.js';
import { InMemoryTransport } from 'npm:@modelcontextprotocol/sdk@1.25.3/inMemory.js';
import { createCompanyRefresh } from './company-refresh.ts';
import { serverInstructions } from './server-instructions.ts';
import { registerPictTools } from './tools.ts';

Deno.test('a reserved company refresh dispatches the existing bounded ingestion workflow', async () => {
  const db = {
    rpc(name: string, args: { p_company: string; p_user_id: string; p_allow_indexed: boolean }) {
      if (name !== 'reserve_company_refresh' || args.p_company !== 'Amazon' || args.p_user_id !== 'test-user' || args.p_allow_indexed) {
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

  const result = await refresh.request('Amazon');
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
    if ((await refresh.request('Amazon')).status !== status) throw new Error('Unexpected status.');
  }
});

Deno.test('a rejected workflow dispatch is never reported as queued', async () => {
  const db = {
    rpc: () => Promise.resolve({ data: 'reserved', error: null }),
  } as unknown as SupabaseClient;
  const refresh = createCompanyRefresh(db, 'test-user', 'fake-token', () =>
    Promise.resolve(new Response(null, { status: 403 }))
  );
  if ((await refresh.request('Amazon')).status !== 'unavailable') throw new Error('Expected an unavailable refresh.');
});

Deno.test('explicit refresh records the run ID and status checks reuse it without dispatching', async () => {
  let runId: number | undefined;
  let shouldFinish = false;
  const db = {
    rpc(name: string, args: Record<string, unknown>) {
      if (name === 'reserve_company_refresh' && args.p_allow_indexed === true) {
        return Promise.resolve({ data: 'reserved', error: null });
      }
      if (name === 'record_company_refresh_run') {
        runId = Number(args.p_run_id);
        return Promise.resolve({ error: null });
      }
      if (name === 'get_company_refresh_run') {
        return Promise.resolve({ data: runId, error: null });
      }
      throw new Error('Unexpected database call: ' + name);
    },
  } as unknown as SupabaseClient;
  const refresh = createCompanyRefresh(db, 'test-user', 'fake-token', (url, options) => {
    if (options?.method === 'POST') {
      return Promise.resolve(Response.json({ workflow_run_id: 123 }));
    }
    if (!String(url).endsWith('/runs/123')) throw new Error('Unexpected run request.');
    return Promise.resolve(Response.json({
      id: 123,
      status: shouldFinish ? 'completed' : 'in_progress',
      conclusion: shouldFinish ? 'success' : null,
    }));
  });

  const queued = await refresh.request('Amazon', true);
  if (queued.status !== 'queued' || queued.workflow_run_id !== 123) throw new Error('Expected a trackable queued run.');
  if ((await refresh.getStatus('Amazon')).status !== 'pending') throw new Error('Expected an in-progress run.');
  shouldFinish = true;
  if ((await refresh.getStatus('Amazon')).status !== 'finished') throw new Error('Expected a finished run.');
});

Deno.test('the MCP connection sends the welcome and requires the repeat flag to refresh existing results', async () => {
  const dispatches: string[] = [];
  const db = {
    rpc(name: string) {
      const data = name === 'search_interviews'
        ? [{ id: 'existing', company: 'Amazon', source_url: 'https://www.pict.live/single/existing' }]
        : 'reserved';
      return Promise.resolve({ data, error: null });
    },
  } as unknown as SupabaseClient;
  const refresh = createCompanyRefresh(db, 'test-user', 'fake-token', (url) => {
    dispatches.push(String(url));
    return Promise.resolve(new Response(null, { status: 204 }));
  });
  const server = new McpServer({ name: 'PL MCP', version: 'test' }, { instructions: serverInstructions });
  const client = new Client({ name: 'test', version: '1' });
  const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();
  registerPictTools(server, db, refresh);

  try {
    await server.connect(serverTransport);
    await client.connect(clientTransport);
    if (!client.getInstructions()?.includes('first greeting')) throw new Error('Welcome instructions were not sent.');
    const search = await client.callTool({ name: 'search_experiences', arguments: { company: 'Amazon' } });
    if (search.isError) throw new Error('Expected the stored company search to succeed.');
    const unconfirmed = await client.callTool({
      name: 'request_company_refresh', arguments: { company: 'Amazon', repeated_request: false },
    });
    if (!unconfirmed.isError || dispatches.at(0)) throw new Error('Refresh ran without a repeated request.');
    const confirmed = await client.callTool({
      name: 'request_company_refresh', arguments: { company: 'Amazon', repeated_request: true },
    });
    if (confirmed.isError || dispatches.length !== 1) throw new Error('Expected exactly one explicit refresh.');
  } finally {
    await client.close();
    await server.close();
  }
});
