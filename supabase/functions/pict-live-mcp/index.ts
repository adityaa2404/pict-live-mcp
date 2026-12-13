import 'jsr:@supabase/functions-js/edge-runtime.d.ts';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { WebStandardStreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js';
import { createClient } from '@supabase/supabase-js';
import { Hono } from 'hono';
import { cors } from 'hono/cors';
import { registerPictTools } from './tools.ts';

const supabaseUrl = Deno.env.get('SUPABASE_URL');
const supabaseAnonKey = Deno.env.get('SUPABASE_ANON_KEY') ?? Deno.env.get('SUPABASE_PUBLISHABLE_KEY');
const allowedOrigins = new Set(
  (Deno.env.get('MCP_ALLOWED_ORIGINS') ?? '').split(',').map((v) => v.trim()).filter(Boolean),
);
if (allowedOrigins.size === 0) {
  throw new Error('MCP_ALLOWED_ORIGINS must contain at least one explicit browser origin.');
}
for (const origin of allowedOrigins) {
  let parsed: URL;
  try {
    parsed = new URL(origin);
  } catch {
    throw new Error(`Invalid MCP_ALLOWED_ORIGINS entry: ${origin}`);
  }
  if ((parsed.protocol !== 'https:' && parsed.protocol !== 'http:') || parsed.origin !== origin) {
    throw new Error(`MCP_ALLOWED_ORIGINS entries must be exact HTTP(S) origins without paths or trailing slashes: ${origin}`);
  }
}
const buckets = new Map<string, { count: number; resetAt: number }>();
const WINDOW_MS = 60_000;
const USER_LIMIT = 60;
const MAX_BODY_BYTES = 256 * 1024;
if (!supabaseUrl || !supabaseAnonKey) throw new Error('Missing Supabase URL or publishable key.');

type AppEnv = { Variables: { userId: string; accessToken: string } };

const app = new Hono<AppEnv>();
app.use('*', cors({
  origin: (origin) => !origin ? '' : (allowedOrigins.has(origin) ? origin : ''),
  allowMethods: ['GET', 'POST', 'DELETE', 'OPTIONS'],
  allowHeaders: ['authorization', 'content-type', 'mcp-protocol-version', 'mcp-session-id', 'last-event-id'],
  exposeHeaders: ['mcp-session-id', 'mcp-protocol-version'],
  maxAge: 600,
}));
app.get('/health', (c) => c.json({ status: 'ok', service: 'pict-live-mcp', transport: 'streamable-http', authentication: 'supabase-jwt' }));

app.use('*', async (c, next) => {
  const authorization = c.req.header('authorization') ?? '';
  const token = authorization.startsWith('Bearer ') ? authorization.slice(7).trim() : '';
  if (!token) return c.json({ error: 'Authentication required. Send a Supabase Auth access token as a Bearer token.' }, 401);
  const authClient = createClient(supabaseUrl!, supabaseAnonKey!, { auth: { autoRefreshToken: false, persistSession: false, detectSessionInUrl: false } });
  const { data, error } = await authClient.auth.getUser(token);
  if (error || !data.user) return c.json({ error: 'Invalid or expired access token. Sign in again and retry.' }, 401);
  const userId = data.user.id;
  const now = Date.now();
  const bucket = buckets.get(userId);
  if (!bucket || bucket.resetAt <= now) buckets.set(userId, { count: 1, resetAt: now + WINDOW_MS });
  else if (++bucket.count > USER_LIMIT) return c.json({ error: 'Rate limit exceeded. Retry after the current 60-second window.' }, 429, { 'Retry-After': String(Math.ceil((bucket.resetAt - now) / 1000)) });
  if (buckets.size > 10_000) for (const [key, value] of buckets) if (value.resetAt <= now) buckets.delete(key);
  c.set('userId', userId);
  c.set('accessToken', token);
  await next();
});

app.all('*', async (c) => {
  const contentLength = Number(c.req.header('content-length') ?? 0);
  if (contentLength > MAX_BODY_BYTES) return c.json({ error: 'Request body exceeds the 256 KiB limit.' }, 413);
  const userId = c.get('userId');
  const token = c.get('accessToken');
  const database = createClient(supabaseUrl!, supabaseAnonKey!, {
    auth: { autoRefreshToken: false, persistSession: false, detectSessionInUrl: false },
    global: { headers: { Authorization: 'Bearer ' + token, 'x-mcp-user-id': userId } },
  });
  const server = new McpServer({ name: 'PICT Live MCP', version: '1.1.0' });
  registerPictTools(server, database);
  const transport = new WebStandardStreamableHTTPServerTransport({ sessionIdGenerator: undefined, enableJsonResponse: true });
  await server.connect(transport);
  try {
    const response = await transport.handleRequest(c.req.raw);
    await transport.close(); await server.close();
    return response;
  } catch (error) {
    await transport.close().catch(() => undefined); await server.close().catch(() => undefined);
    console.error('MCP request failed', { userId, error: String(error) });
    return c.json({ error: 'MCP request failed. Check tool parameters and retry.' }, 500);
  }
});
Deno.serve(app.fetch);
