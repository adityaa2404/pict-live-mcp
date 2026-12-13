import { readOAuthAccessTokenClaims } from './auth-claims.ts';

Deno.test('accepts verified Supabase OAuth claims with subject and client ID', () => {
  const claims = readOAuthAccessTokenClaims({
    sub: 'user-123',
    client_id: 'oauth-client-456',
    role: 'authenticated',
    aud: 'authenticated',
  });

  if (!claims) throw new Error('Expected OAuth claims to be accepted.');
  if (claims.sub !== 'user-123') throw new Error('Unexpected user subject.');
  if (claims.client_id !== 'oauth-client-456') throw new Error('Unexpected OAuth client ID.');
});

Deno.test('rejects a regular Supabase session without OAuth client ID', () => {
  const claims = readOAuthAccessTokenClaims({
    sub: 'user-123',
    role: 'authenticated',
    aud: 'authenticated',
  });

  if (claims !== null) throw new Error('A non-OAuth session must not pass the OAuth gate.');
});

Deno.test('rejects missing, empty or malformed OAuth claims', () => {
  const invalid: unknown[] = [
    null,
    undefined,
    'not-an-object',
    {},
    { client_id: 'client-only' },
    { sub: 'user-123', client_id: '' },
    { sub: ' ', client_id: 'client-123' },
    { sub: 'user-123', client_id: 123 },
  ];

  for (const value of invalid) {
    if (readOAuthAccessTokenClaims(value) !== null) {
      throw new Error('Malformed OAuth claims were accepted.');
    }
  }
});
