export function parseAllowedOrigins(configured: string | undefined): ReadonlySet<string> {
  const origins = (configured ?? '')
    .split(',')
    .map((value) => value.trim())
    .filter(Boolean);

  for (const origin of origins) {
    let parsed: URL;
    try {
      parsed = new URL(origin);
    } catch {
      throw new Error(`Invalid MCP_ALLOWED_ORIGINS entry: ${origin}`);
    }

    if (
      (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') ||
      parsed.origin !== origin
    ) {
      throw new Error(
        `MCP_ALLOWED_ORIGINS entries must be exact HTTP(S) origins without paths or trailing slashes: ${origin}`,
      );
    }
  }

  return new Set(origins);
}

/**
 * Origin-less requests are typical of native and server-to-server clients.
 * They still pass through the normal OAuth authentication middleware.
 */
export function isOriginAllowed(
  origin: string | null | undefined,
  allowedOrigins: ReadonlySet<string>,
): boolean {
  return origin === undefined || origin === null || allowedOrigins.has(origin);
}
