import { isOriginAllowed, parseAllowedOrigins } from './origin-policy.ts';

Deno.test('accepts origin-less native and server-to-server requests without an allowlist', () => {
  const allowedOrigins = parseAllowedOrigins(undefined);

  if (!isOriginAllowed(undefined, allowedOrigins)) {
    throw new Error('A request without an Origin header should be allowed.');
  }
  if (!isOriginAllowed(null, allowedOrigins)) {
    throw new Error('A null Origin should be treated as absent.');
  }
  if (isOriginAllowed('https://client.example', allowedOrigins)) {
    throw new Error('A browser origin must not be allowed when the allowlist is empty.');
  }
});

Deno.test('allows exact configured browser origins', () => {
  const allowedOrigins = parseAllowedOrigins(
    'https://claude.ai, https://chatgpt.com, http://localhost:3000',
  );

  for (const origin of [
    'https://claude.ai',
    'https://chatgpt.com',
    'http://localhost:3000',
  ]) {
    if (!isOriginAllowed(origin, allowedOrigins)) {
      throw new Error(`Expected configured origin to be allowed: ${origin}`);
    }
  }
});

Deno.test('rejects origins that are not in the allowlist', () => {
  const allowedOrigins = parseAllowedOrigins('https://client.example');

  if (isOriginAllowed('https://unlisted.example', allowedOrigins)) {
    throw new Error('An unlisted browser origin must be rejected.');
  }
  if (isOriginAllowed('', allowedOrigins)) {
    throw new Error('An empty Origin header must not be treated as absent.');
  }
});

Deno.test('rejects wildcard, non-HTTP(S), path, and trailing-slash allowlist entries', () => {
  const invalidValues = [
    '*',
    'ftp://client.example',
    'https://client.example/',
    'https://client.example/path',
  ];

  for (const value of invalidValues) {
    let rejected = false;
    try {
      parseAllowedOrigins(value);
    } catch {
      rejected = true;
    }
    if (!rejected) {
      throw new Error(`Expected invalid allowlist value to be rejected: ${value}`);
    }
  }
});

Deno.test('an empty configured allowlist is valid', () => {
  if (parseAllowedOrigins('').size !== 0 || parseAllowedOrigins(' , ').size !== 0) {
    throw new Error('An empty allowlist should produce an empty set.');
  }
});
