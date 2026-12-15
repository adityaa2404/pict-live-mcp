import 'jsr:@supabase/functions-js/edge-runtime.d.ts';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { WebStandardStreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/webStandardStreamableHttp.js';
import { createClient } from '@supabase/supabase-js';
import { withOAuthProtectedResource } from '@supabase/server';
import { Hono } from 'hono';
import { cors } from 'hono/cors';
import { registerPictTools } from './tools.ts';
import { renderOAuthConsentPage } from './oauth-consent.ts';
import { readOAuthAccessTokenClaims } from './auth-claims.ts';
import { isOriginAllowed, parseAllowedOrigins } from './origin-policy.ts';
import { createCompanyRefresh } from './company-refresh.ts';
import { serverInstructions } from './server-instructions.ts';

const supabaseUrl = Deno.env.get('SUPABASE_URL');

function readSupabaseKey(legacyName: string, keysetName: string): string | undefined {
  const legacyKey = Deno.env.get(legacyName)?.trim();
  if (legacyKey) return legacyKey;

  const rawKeyset = Deno.env.get(keysetName);
  if (!rawKeyset) return undefined;

  let keyset: Record<string, unknown>;
  try {
    keyset = JSON.parse(rawKeyset) as Record<string, unknown>;
  } catch {
    throw new Error(`${keysetName} must contain a valid JSON key dictionary.`);
  }

  const defaultKey = keyset.default;
  if (typeof defaultKey === 'string' && defaultKey.trim()) return defaultKey.trim();

  const values = Object.values(keyset).filter(
    (value): value is string => typeof value === 'string' && value.trim().length > 0,
  );
  return values.length === 1 ? values[0] : undefined;
}

const supabaseAnonKey =
  readSupabaseKey('SUPABASE_ANON_KEY', 'SUPABASE_PUBLISHABLE_KEYS') ??
  Deno.env.get('SUPABASE_PUBLISHABLE_KEY');
const supabaseServiceRoleKey =
  readSupabaseKey('SUPABASE_SERVICE_ROLE_KEY', 'SUPABASE_SECRET_KEYS');
const allowedOrigins = parseAllowedOrigins(Deno.env.get('MCP_ALLOWED_ORIGINS'));
const buckets = new Map<string, { count: number; resetAt: number }>();
const WINDOW_MS = 60_000;
const USER_LIMIT = 60;
const MAX_BODY_BYTES = 256 * 1024;
const refreshDispatchToken = Deno.env.get('PICT_REFRESH_GITHUB_TOKEN');
if (!supabaseUrl || !supabaseAnonKey || !supabaseServiceRoleKey) {
  throw new Error('Missing Supabase URL, publishable key, or server-only secret key.');
}

type AppEnv = { Variables: { userId: string } };

const app = new Hono<AppEnv>().basePath('/pict-live-mcp');
// Browser requests must present an explicitly allowed Origin. Native and
// server-to-server clients normally omit Origin and continue to OAuth auth.
app.use('*', async (c, next) => {
  const origin = c.req.header('origin');
  if (!isOriginAllowed(origin, allowedOrigins)) {
    return c.json({ error: 'Origin is not allowed.' }, 403);
  }
  await next();
});
app.use('*', cors({
  origin: (origin) => allowedOrigins.has(origin) ? origin : '',
  allowMethods: ['GET', 'POST', 'DELETE', 'OPTIONS'],
  allowHeaders: ['authorization', 'content-type', 'mcp-protocol-version', 'mcp-session-id', 'last-event-id'],
  exposeHeaders: ['mcp-session-id', 'mcp-protocol-version'],
  maxAge: 600,
}));
// Supabase Auth redirects OAuth authorization requests to this login/consent page.
// It deliberately uses only the public publishable key; the service-role key stays server-side.
app.get('/oauth/consent', () => renderOAuthConsentPage(supabaseUrl!, supabaseAnonKey!));
app.get('/health', (c) => c.json({
  status: 'ok',
  service: 'pl-mcp',
  transport: 'streamable-http',
  authentication: 'supabase-oauth-2.1',
}));

app.use('*', async (c, next) => {
  const authorization = c.req.header('authorization') ?? '';
  const token = authorization.startsWith('Bearer ') ? authorization.slice(7).trim() : '';
  if (!token) return c.json({ error: 'Authentication required. Send a Supabase Auth access token as a Bearer token.' }, 401);
  const authClient = createClient(supabaseUrl!, supabaseAnonKey!, { auth: { autoRefreshToken: false, persistSession: false, detectSessionInUrl: false } });

  // Verify the JWT signature and expiry, then require Supabase's OAuth client_id claim.
  // Regular dashboard/password sessions intentionally cannot call the MCP endpoint directly.
  const { data: claimsData, error: claimsError } = await authClient.auth.getClaims(token);
  const oauthClaims = readOAuthAccessTokenClaims(claimsData?.claims);
  if (claimsError || !oauthClaims) {
    return c.json({ error: 'A valid Supabase OAuth access token is required. Authenticate through your MCP client.' }, 401);
  }

  // Confirm the subject still exists and matches the verified token.
  const { data, error } = await authClient.auth.getUser(token);
  if (error || !data.user || data.user.id !== oauthClaims.sub) {
    return c.json({ error: 'Invalid or expired OAuth access token. Reconnect your MCP client.' }, 401);
  }
  const userId = data.user.id;
  const now = Date.now();
  const bucket = buckets.get(userId);
  if (!bucket || bucket.resetAt <= now) buckets.set(userId, { count: 1, resetAt: now + WINDOW_MS });
  else if (++bucket.count > USER_LIMIT) return c.json({ error: 'Rate limit exceeded. Retry after the current 60-second window.' }, 429, { 'Retry-After': String(Math.ceil((bucket.resetAt - now) / 1000)) });
  if (buckets.size > 10_000) for (const [key, value] of buckets) if (value.resetAt <= now) buckets.delete(key);
  c.set('userId', userId);
  await next();
});

app.all('*', async (c) => {
  const contentLength = Number(c.req.header('content-length') ?? 0);
  if (contentLength > MAX_BODY_BYTES) return c.json({ error: 'Request body exceeds the 256 KiB limit.' }, 413);
  const userId = c.get('userId');
  // This credential is only available inside the Edge Function. Never forward
  // the caller's JWT to Postgres: database RPC execution is reserved for service_role.
  const database = createClient(supabaseUrl!, supabaseServiceRoleKey!, {
    auth: { autoRefreshToken: false, persistSession: false, detectSessionInUrl: false },
  });
  const server = new McpServer({ name: 'PL MCP', version: '1.2.0' }, { instructions: serverInstructions });
  registerPictTools(server, database, createCompanyRefresh(database, userId, refreshDispatchToken));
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
// Publishes RFC 9728 resource metadata and adds WWW-Authenticate to auth failures.
Deno.serve(withOAuthProtectedResource(async (request) => await app.fetch(request)));
