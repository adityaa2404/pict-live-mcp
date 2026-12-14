import { renderOAuthConsentPage } from './oauth-consent.ts';

Deno.test('OAuth consent page exposes sign-in and explicit approval controls', async () => {
  const response = renderOAuthConsentPage('https://pict-test.supabase.co', 'sb_publishable_test_key');
  const html = await response.text();
  if (response.status !== 200) throw new Error('Expected HTTP 200.');
  if (!response.headers.get('content-type')?.includes('text/html')) throw new Error('Expected HTML.');
  if (!html.includes('PL MCP')) throw new Error('Expected PL MCP product branding.');
  if (html.includes('PICT Live')) throw new Error('The source website name must not be used as the MCP product brand.');
  for (const required of [
    'signInWithPassword', 'signUp', 'signInWithOtp', 'shouldCreateUser: true',
    'Create an account', 'Confirm password', 'getAuthorizationDetails',
    'approveAuthorization', 'denyAuthorization', 'authorization_id',
  ]) {
    if (!html.includes(required)) throw new Error('Missing consent flow feature: ' + required);
  }
  if (html.includes('SERVICE_ROLE') || html.includes('sb_secret_')) {
    throw new Error('The consent page must never include a server secret.');
  }
});

Deno.test('OAuth consent page escapes embedded values and sets browser security headers', async () => {
  const response = renderOAuthConsentPage(
    'https://pict-test.supabase.co',
    'public-key-</script><script>alert(1)</script>',
  );
  const html = await response.text();
  if (html.includes('public-key-</script>')) throw new Error('Unescaped configuration in script.');
  if (!response.headers.get('content-security-policy')?.includes("frame-ancestors 'none'")) {
    throw new Error('Expected frame protection.');
  }
  if (response.headers.get('cache-control') !== 'no-store, max-age=0') {
    throw new Error('Expected no-store caching.');
  }
});
