import { createClient } from '@supabase/supabase-js';
import type { Session, SupabaseClient } from '@supabase/supabase-js';
import { useEffect, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { AuthHeader, ConsentPanel, ErrorPanel, LoadingPanel, SignInPanel, SuccessPanel } from './AuthPanels';
import type { ConsentDetails, Permission } from './AuthPanels';
import { Footer } from './Shell';
import { mcpEndpoint as endpoint, supabaseUrl } from './config';

const publicKey = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY?.trim();

const checkingSession = 'Checking your Supabase session and loading OAuth client details...';
const missingId = {
  title: 'Missing authorization request',
  message: 'No authorization_id parameter was found in the URL. Start the connection again from your MCP client (Claude, ChatGPT, or VS Code) so Supabase can issue a fresh authorization request.',
};

const scopeDescriptions: Record<string, string> = {
  openid: 'Verify your identity via OpenID Connect',
  profile: 'Read your basic profile details',
  email: 'Read your email address',
  'mcp:read': 'Query stored PICT Live interview experiences and evidence packs',
  'mcp:tools': 'Invoke PL MCP search, company overview, and comparison tools',
  offline_access: 'Maintain access without asking you to sign in again',
};

type View =
  | { kind: 'loading'; message: string }
  | { kind: 'error'; title: string; message: string; retry?: boolean }
  | { kind: 'signin' }
  | { kind: 'consent'; details: ConsentDetails }
  | { kind: 'success'; redirectUrl: string };

type Action = 'approve' | 'deny' | 'switch';
type AuthMode = 'signin' | 'signup';

let client: SupabaseClient | undefined;

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback;
}

function permissionsFor(scope: string): Permission[] {
  const scopes = [...new Set(scope?.match(/\S+/g) ?? [])];
  if (!scopes.length) {
    return [{ description: 'Basic MCP connection access', label: 'No additional scopes requested' }];
  }
  return scopes.map((name) => ({
    description: Object.hasOwn(scopeDescriptions, name) ? scopeDescriptions[name] : 'Access permission: ' + name,
    label: 'scope: ' + name,
  }));
}

function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen flex flex-col">
      <AuthHeader />
      <main className="flex-1 flex flex-col items-center justify-center px-md sm:px-xl py-2xl">
        <div className="w-full max-w-xl flex flex-col gap-lg">{children}</div>
      </main>
      <Footer detail="Supabase Auth · OAuth 2.1 + PKCE" />
    </div>
  );
}

export default function OAuthConsent() {
  const params = new URLSearchParams(window.location.search);
  const authorizationId = params.get('authorization_id')?.trim() ?? '';

  if (import.meta.env.DEV && params.has('preview') && !authorizationId) {
    return <AuthLayout><DesignPreview /></AuthLayout>;
  }

  return <AuthLayout><AuthorizationFlow authorizationId={authorizationId} /></AuthLayout>;
}

function AuthorizationFlow({ authorizationId }: { authorizationId: string }) {
  const [view, setView] = useState<View>({ kind: 'loading', message: checkingSession });
  const [authMode, setAuthMode] = useState<AuthMode>('signin');
  const [email, setEmail] = useState('');
  const [signInBusy, setSignInBusy] = useState(false);
  const [signInError, setSignInError] = useState('');
  const [emailMessage, setEmailMessage] = useState('');
  const [action, setAction] = useState<Action | null>(null);
  const [consentError, setConsentError] = useState('');
  const [attempt, setAttempt] = useState(0);

  function showError(title: string, message: string, retry = false) {
    setView({ kind: 'error', title, message, retry });
  }

  useEffect(() => {
    let active = true;

    async function initialize() {
      if (!authorizationId) {
        showError(missingId.title, missingId.message);
        return;
      }
      if (!/^[A-Za-z0-9_-]+$/.test(authorizationId)) {
        showError('Invalid authorization request', 'Start the connection again from your MCP client to get a valid authorization request.');
        return;
      }
      if (!publicKey) {
        showError('Configuration incomplete', 'Set VITE_SUPABASE_PUBLISHABLE_KEY in Vercel and redeploy.');
        return;
      }

      setView({ kind: 'loading', message: checkingSession });

      try {
        client ??= createClient(supabaseUrl, publicKey, {
          auth: {
            flowType: 'pkce',
            persistSession: true,
            autoRefreshToken: true,
            detectSessionInUrl: true,
          },
        });
        const { data, error } = await client.auth.getSession();
        if (!active) return;

        if (error) {
          showError('Session check failed', error.message, true);
        } else if (!data.session) {
          const query = new URLSearchParams(window.location.search);
          const hash = new URLSearchParams(window.location.hash.slice(1));
          const callbackError = query.get('error_description') ?? hash.get('error_description');
          setSignInError(callbackError || (query.has('code') ? 'Could not complete email sign-in. Request a new link and open it in this browser.' : ''));
          setView({ kind: 'signin' });
        } else {
          await fetchConsent(client, authorizationId, data.session, setView, () => active);
        }
      } catch (error) {
        if (active) showError('Unable to reach Supabase Auth', errorMessage(error, 'Check your connection and try again.'), true);
      }
    }

    void initialize();
    return () => { active = false; };
  }, [authorizationId, attempt]);

  function returnUrl() {
    const url = new URL('/oauth/consent', window.location.origin);
    url.searchParams.set('authorization_id', authorizationId);
    return url.href;
  }

  function changeAuthMode() {
    setAuthMode((mode) => mode === 'signin' ? 'signup' : 'signin');
    setSignInError('');
    setEmailMessage('');
  }

  async function submitPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!client || signInBusy) return;

    setSignInError('');
    setEmailMessage('');
    const form = event.currentTarget;
    const fields = new FormData(form);
    const credentials = { email: email.trim(), password: String(fields.get('password') ?? '') };
    if (!credentials.email || !credentials.password) {
      setSignInError('Enter both your email address and password.');
      return;
    }
    const signingUp = authMode === 'signup';
    if (signingUp && credentials.password !== fields.get('confirm-password')) {
      setSignInError('The passwords do not match.');
      return;
    }

    setSignInBusy(true);
    try {
      const { data, error } = signingUp
        ? await client.auth.signUp({ ...credentials, options: { emailRedirectTo: returnUrl() } })
        : await client.auth.signInWithPassword(credentials);
      if (error) throw error;
      form.reset();
      if (data.session) {
        setAttempt((value) => value + 1);
      } else if (signingUp) {
        setAuthMode('signin');
        setEmailMessage('Check your inbox for a confirmation link. Open it in this browser to return to this request.');
      } else {
        setSignInError('Sign-in did not return a session. Try again.');
      }
    } catch (error) {
      setSignInError(errorMessage(error, signingUp ? 'Unable to create your account. Try again.' : 'Unable to sign in. Try again.'));
    } finally {
      setSignInBusy(false);
    }
  }

  async function sendMagicLink() {
    if (!client || signInBusy) return;
    setSignInError('');
    setEmailMessage('');
    const address = email.trim();
    if (!address) {
      setSignInError('Enter your email address first to receive a magic sign-in link.');
      return;
    }

    setSignInBusy(true);
    try {
      const { error } = await client.auth.signInWithOtp({
        email: address,
        options: { emailRedirectTo: returnUrl(), shouldCreateUser: true },
      });
      if (error) throw error;
      setEmailMessage('Check your inbox for a magic link. Open it in this browser to return to this request.');
    } catch (error) {
      setSignInError(errorMessage(error, 'Network error while sending magic link.'));
    } finally {
      setSignInBusy(false);
    }
  }

  async function decide(next: Action) {
    if (!client || action) return;
    setAction(next);
    setConsentError('');
    let redirecting = false;

    try {
      if (next === 'switch') {
        const { error } = await client.auth.signOut({ scope: 'local' });
        if (error) throw error;
        setEmail('');
        setSignInError('');
        setEmailMessage('');
        setAuthMode('signin');
        setView({ kind: 'signin' });
        return;
      }

      const options = { skipBrowserRedirect: true };
      const { data, error } = next === 'approve'
        ? await client.auth.oauth.approveAuthorization(authorizationId, options)
        : await client.auth.oauth.denyAuthorization(authorizationId, options);

      if (error) throw error;
      if (data?.redirect_url) {
        if (next === 'approve') {
          setView({ kind: 'success', redirectUrl: data.redirect_url });
        } else {
          window.location.assign(data.redirect_url);
          redirecting = true;
        }
      } else if (next === 'deny') {
        showError('Access denied', 'You denied the authorization request. You can close this window.');
      } else {
        throw new Error('Supabase approved the request without returning a callback URL.');
      }
    } catch (error) {
      setConsentError(errorMessage(error, 'Unable to complete your request. Try again.'));
    } finally {
      if (!redirecting) setAction(null);
    }
  }

  switch (view.kind) {
    case 'loading':
      return <LoadingPanel message={view.message} />;
    case 'error':
      return <ErrorPanel {...view} endpoint={endpoint} onRetry={view.retry ? () => setAttempt((value) => value + 1) : undefined} />;
    case 'signin':
      return (
        <SignInPanel
          mode={authMode}
          email={email}
          onEmailChange={setEmail}
          onModeChange={changeAuthMode}
          onPasswordSubmit={submitPassword}
          onMagicLink={sendMagicLink}
          error={signInError}
          emailMessage={emailMessage}
          busy={signInBusy}
        />
      );
    case 'consent':
      return (
        <ConsentPanel
          {...view.details}
          action={action}
          error={consentError}
          busy={action !== null}
          onSwitch={() => void decide('switch')}
          onApprove={() => void decide('approve')}
          onDeny={() => void decide('deny')}
        />
      );
    case 'success':
      return <SuccessPanel onContinue={() => window.location.assign(view.redirectUrl)} />;
  }
}

async function fetchConsent(
  client: SupabaseClient,
  authorizationId: string,
  session: Session,
  setView: (view: View) => void,
  isActive: () => boolean,
) {
  setView({ kind: 'loading', message: 'Loading OAuth client details from Supabase...' });
  const { data, error } = await client.auth.oauth.getAuthorizationDetails(authorizationId);
  if (!isActive()) return;

  if (error) {
    setView({ kind: 'error', title: 'Unable to load authorization request', message: error.message, retry: true });
  } else if ('redirect_url' in data) {
    setView({ kind: 'success', redirectUrl: data.redirect_url });
  } else {
    setView({
      kind: 'consent',
      details: {
        clientName: data.client.name || 'Connected MCP Client',
        clientId: data.client.id,
        redirectUri: data.redirect_uri,
        email: data.user?.email || session.user.email || 'Authenticated user',
        permissions: permissionsFor(data.scope),
      },
    });
  }
}

const previewTabs = [
  ['consent', 'Consent'],
  ['signin', 'Sign In'],
  ['signup', 'Sign Up'],
  ['success', 'Success'],
  ['loading', 'Loading'],
  ['error', 'Error'],
] as const;

function DesignPreview() {
  const [selected, setSelected] = useState<(typeof previewTabs)[number][0]>('consent');
  const [email, setEmail] = useState('');
  const noop = () => {};

  return (
    <>
      <div className="bg-surface-container-lowest border border-outline-variant rounded-md p-sm flex flex-wrap items-center justify-between gap-sm">
        <span className="font-label text-label-sm uppercase text-on-surface-variant px-xs">State preview</span>
        <div className="flex flex-wrap items-center gap-xs">
          {previewTabs.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={selected === value}
              onClick={() => setSelected(value)}
              className={'rounded-sm px-sm py-xs font-label text-label-sm uppercase ' +
                (selected === value ? 'bg-primary text-on-primary' : 'bg-surface-container-low text-on-surface-variant border border-outline-variant hover:text-on-surface')}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {selected === 'consent' && (
        <ConsentPanel
          clientName="Claude Desktop"
          clientId="claude-mcp-client"
          redirectUri="https://claude.ai/api/mcp/auth_callback"
          email="candidate@example.com"
          permissions={[
            { description: 'Read interview experiences & evidence packs', label: 'scope: mcp:read' },
            { description: 'Verify your identity and email address', label: 'scope: openid email' },
          ]}
          action={null}
          busy={false}
          error=""
          onSwitch={noop}
          onApprove={() => setSelected('success')}
          onDeny={noop}
        />
      )}
      {(selected === 'signin' || selected === 'signup') && (
        <SignInPanel
          mode={selected}
          email={email}
          onEmailChange={setEmail}
          onModeChange={() => setSelected(selected === 'signin' ? 'signup' : 'signin')}
          onPasswordSubmit={(event) => event.preventDefault()}
          onMagicLink={noop}
          error=""
          emailMessage=""
          busy={false}
        />
      )}
      {selected === 'success' && <SuccessPanel onContinue={noop} />}
      {selected === 'loading' && <LoadingPanel message={checkingSession} />}
      {selected === 'error' && <ErrorPanel {...missingId} endpoint={endpoint} />}
    </>
  );
}
