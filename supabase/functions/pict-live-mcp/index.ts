import 'jsr:@supabase/functions-js/edge-runtime.d.ts';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { WebStandardStreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js';
import { createClient } from '@supabase/supabase-js';
import { Hono } from 'hono';
import { cors } from 'hono/cors';
import { registerPictTools } from './tools.ts';

const supabaseUrl = Deno.env.get('SUPABASE_URL');
const supabaseKey =
  Deno.env.get('SUPABASE_ANON_KEY') ??
  Deno.env.get('SUPABASE_PUBLISHABLE_KEY');

if (!supabaseUrl || !supabaseKey) {
  throw new Error('Missing SUPABASE_URL or Supabase anon/publishable key.');
}

const database = createClient(supabaseUrl, supabaseKey, {
  auth: {
    autoRefreshToken: false,
    persistSession: false,
    detectSessionInUrl: false,
  },
});

const app = new Hono();

app.use(
  '*',
  cors({
    origin: '*',
    allowMethods: ['GET', 'POST', 'DELETE', 'OPTIONS'],
    allowHeaders: [
      'authorization',
      'content-type',
      'mcp-protocol-version',
      'mcp-session-id',
      'last-event-id',
    ],
    exposeHeaders: ['mcp-session-id', 'mcp-protocol-version'],
  }),
);

app.get('/health', (context) =>
  context.json({
    status: 'ok',
    service: 'pict-live-mcp',
    transport: 'streamable-http',
    authentication: 'disabled',
  })
);

app.all('*', async (context) => {
  // Stateless Edge Function: durable state is in Postgres, not process memory.
  const server = new McpServer({
    name: 'PICT Live MCP',
    version: '1.0.0',
  });
  registerPictTools(server, database);

  const transport = new WebStandardStreamableHTTPServerTransport({
    sessionIdGenerator: undefined,
    enableJsonResponse: true,
  });
  await server.connect(transport);

  try {
    const response = await transport.handleRequest(context.req.raw);
    await transport.close();
    await server.close();
    return response;
  } catch (error) {
    await transport.close().catch(() => undefined);
    await server.close().catch(() => undefined);
    console.error('MCP request failed', error);
    return context.json({ error: 'MCP request failed' }, 500);
  }
});

Deno.serve(app.fetch);
