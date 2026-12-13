export interface OAuthAccessTokenClaims {
  sub: string;
  client_id: string;
}

/**
 * Supabase OAuth access tokens include both the authenticated user subject
 * and the OAuth client that obtained the token. Regular Supabase session JWTs
 * do not include client_id and must not be accepted by the remote MCP endpoint.
 *
 * The caller must first cryptographically verify the JWT with Supabase Auth.
 */
export function readOAuthAccessTokenClaims(value: unknown): OAuthAccessTokenClaims | null {
  if (typeof value !== 'object' || value === null) return null;

  const claims = value as Record<string, unknown>;
  if (
    typeof claims.sub !== 'string' ||
    claims.sub.trim().length === 0 ||
    typeof claims.client_id !== 'string' ||
    claims.client_id.trim().length === 0
  ) {
    return null;
  }

  return {
    sub: claims.sub,
    client_id: claims.client_id,
  };
}
