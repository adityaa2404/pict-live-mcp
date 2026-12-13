export function renderOAuthConsentPage(supabaseUrl: string, publishableKey: string): Response {
  const config = JSON.stringify({ supabaseUrl, publishableKey })
    .replaceAll('<', '\\u003c')
    .replaceAll('>', '\\u003e')
    .replaceAll('&', '\\u0026');
  const authOrigin = new URL(supabaseUrl).origin;

  const html = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>Authorize PICT Live MCP</title>
  <style>
    :root { color-scheme: light; font-family: system-ui, sans-serif; background: #f5f6f8; color: #172033; }
    * { box-sizing: border-box; }
    body { min-height: 100vh; margin: 0; display: grid; place-items: center; padding: 24px 16px; }
    main { width: min(100%, 460px); padding: 30px; background: #fff; border: 1px solid #e4e7ec; border-radius: 16px; box-shadow: 0 18px 55px rgba(16,24,40,.08); }
    .eyebrow { margin: 0 0 10px; color: #475467; font-size: 12px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
    h1 { margin: 0; font-size: 26px; letter-spacing: -.03em; }
    .muted { color: #667085; line-height: 1.55; }
    .panel { margin: 20px 0; padding: 15px; background: #f8fafc; border: 1px solid #eaecf0; border-radius: 11px; }
    .panel p { margin: 5px 0; overflow-wrap: anywhere; }
    label { display: block; margin: 14px 0 6px; font-size: 13px; font-weight: 650; }
    input { width: 100%; padding: 12px; border: 1px solid #d0d5dd; border-radius: 9px; font: inherit; }
    input:focus { outline: 3px solid rgba(47,111,237,.16); border-color: #2f6fed; }
    button { min-height: 42px; padding: 10px 14px; border: 1px solid #d0d5dd; border-radius: 9px; background: #fff; color: #172033; font: inherit; font-weight: 650; cursor: pointer; }
    button:disabled { opacity: .55; cursor: wait; }
    .primary { width: 100%; margin-top: 16px; background: #175cd3; color: #fff; border-color: #175cd3; }
    .secondary { width: 100%; margin-top: 10px; }
    .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 22px; }
    .approve { background: #175cd3; color: #fff; border-color: #175cd3; }
    .status { min-height: 24px; margin: 14px 0 0; color: #475467; font-size: 13px; line-height: 1.5; overflow-wrap: anywhere; }
    .error { color: #b42318; }
    .scope-list { margin: 10px 0 0; padding-left: 20px; color: #475467; line-height: 1.7; }
    [hidden] { display: none !important; }
  </style>
</head>
<body>
  <main>
    <p class="eyebrow">PICT Live</p>
    <h1 id="heading">Connect your account</h1>
    <p class="muted" id="intro">Sign in to continue to the PICT Live interview-experience service.</p>
    <section id="login">
      <form id="password-form">
        <label for="email">Email address</label>
        <input id="email" type="email" autocomplete="username" required>
        <label for="password">Password</label>
        <input id="password" type="password" autocomplete="current-password" required>
        <button class="primary" id="password-submit" type="submit">Sign in</button>
      </form>
      <button class="secondary" id="magic-submit" type="button">Email me a sign-in link</button>
      <p class="muted">Use an existing PICT Live account. New account creation is disabled on this page.</p>
    </section>
    <section id="consent" hidden>
      <div class="panel">
        <p><strong>Application</strong></p>
        <p id="client-name">MCP client</p>
        <p class="muted" id="signed-in-user"></p>
        <p><strong>Redirect destination</strong></p>
        <p class="muted" id="redirect-uri"></p>
      </div>
      <strong>Requested permissions</strong>
      <ul class="scope-list" id="scopes"></ul>
      <p class="muted">Approving lets this application connect to your PICT Live MCP account. You can deny the request instead.</p>
      <div class="actions">
        <button id="deny" type="button">Deny</button>
        <button class="approve" id="approve" type="button">Approve</button>
      </div>
    </section>
    <p class="status" id="status" role="status" aria-live="polite"></p>
  </main>
  <script type="module">
    import { createClient } from 'https://esm.sh/@supabase/supabase-js@2';
    const config = ${config};
    const supabase = createClient(config.supabaseUrl, config.publishableKey, {
      auth: { flowType: 'pkce', persistSession: true, autoRefreshToken: true, detectSessionInUrl: true }
    });
    const authorizationId = new URL(window.location.href).searchParams.get('authorization_id');
    const login = document.getElementById('login');
    const consent = document.getElementById('consent');
    const status = document.getElementById('status');
    const heading = document.getElementById('heading');
    const intro = document.getElementById('intro');
    const passwordSubmit = document.getElementById('password-submit');
    const magicSubmit = document.getElementById('magic-submit');
    const approveButton = document.getElementById('approve');
    const denyButton = document.getElementById('deny');

    function message(value, isError = false) {
      status.textContent = value || '';
      status.classList.toggle('error', isError);
    }
    function busy(value) {
      passwordSubmit.disabled = value;
      magicSubmit.disabled = value;
      approveButton.disabled = value;
      denyButton.disabled = value;
    }
    async function loadAuthorization() {
      if (!authorizationId) {
        message('Missing authorization request identifier. Return to your MCP client and reconnect.', true);
        return;
      }
      message('Checking your sign-in…');
      const { data: sessionData, error: sessionError } = await supabase.auth.getSession();
      if (sessionError) { message(sessionError.message, true); return; }
      if (!sessionData.session) {
        login.hidden = false;
        consent.hidden = true;
        heading.textContent = 'Sign in to PICT Live';
        intro.textContent = 'Sign in with an existing account before approving this MCP connection.';
        message('');
        return;
      }

      login.hidden = true;
      consent.hidden = true;
      heading.textContent = 'Review access request';
      intro.textContent = 'Check which application is requesting access before you approve it.';
      message('Loading application details…');
      const { data, error } = await supabase.auth.oauth.getAuthorizationDetails(authorizationId);
      if (error || !data) { message(error?.message || 'Unable to load the authorization request.', true); return; }
      if (!('authorization_id' in data)) {
        if (typeof data.redirect_url === 'string') { window.location.assign(data.redirect_url); return; }
        message('This application is already authorized.');
        return;
      }

      document.getElementById('client-name').textContent = data.client?.name || 'Unnamed MCP client';
      document.getElementById('signed-in-user').textContent =
        sessionData.session.user?.email ? 'Signed in as ' + sessionData.session.user.email : 'Signed in';
      document.getElementById('redirect-uri').textContent = data.redirect_uri || 'Not supplied';
      const scopes = document.getElementById('scopes');
      scopes.replaceChildren();
      const requestedScopes = typeof data.scope === 'string' ? data.scope.trim().split(/\\s+/).filter(Boolean) : [];
      for (const scope of requestedScopes) {
        const item = document.createElement('li');
        item.textContent = scope;
        scopes.append(item);
      }
      if (requestedScopes.length === 0) {
        const item = document.createElement('li');
        item.textContent = 'No additional profile scopes requested';
        scopes.append(item);
      }
      consent.hidden = false;
      message('');
    }
    async function decide(decision) {
      busy(true);
      message(decision === 'approve' ? 'Approving connection…' : 'Denying connection…');
      const operation = decision === 'approve'
        ? supabase.auth.oauth.approveAuthorization(authorizationId)
        : supabase.auth.oauth.denyAuthorization(authorizationId);
      const { data, error } = await operation;
      if (error || !data?.redirect_url) {
        busy(false);
        message(error?.message || 'The authorization server did not return a redirect URL.', true);
        return;
      }
      window.location.assign(data.redirect_url);
    }

    document.getElementById('password-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      busy(true);
      message('Signing in…');
      const email = document.getElementById('email').value.trim();
      const password = document.getElementById('password').value;
      const { error } = await supabase.auth.signInWithPassword({ email, password });
      busy(false);
      if (error) { message(error.message, true); return; }
      await loadAuthorization();
    });
    magicSubmit.addEventListener('click', async () => {
      const email = document.getElementById('email').value.trim();
      if (!email) {
        message('Enter your email address first.', true);
        document.getElementById('email').focus();
        return;
      }
      busy(true);
      message('Sending a sign-in link…');
      const { error } = await supabase.auth.signInWithOtp({
        email,
        options: { emailRedirectTo: window.location.href, shouldCreateUser: false }
      });
      busy(false);
      if (error) { message(error.message, true); return; }
      message('Check your email for a sign-in link. This page will resume authorization when you return.');
    });
    approveButton.addEventListener('click', () => decide('approve'));
    denyButton.addEventListener('click', () => decide('deny'));
    await loadAuthorization();
  </script>
</body>
</html>`;

  return new Response(html, {
    status: 200,
    headers: {
      'content-type': 'text/html; charset=utf-8',
      'cache-control': 'no-store, max-age=0',
      'referrer-policy': 'no-referrer',
      'x-content-type-options': 'nosniff',
      'content-security-policy': [
        "default-src 'none'", "base-uri 'none'", "form-action 'self'",
        "frame-ancestors 'none'", "style-src 'unsafe-inline'",
        "script-src 'unsafe-inline' https://esm.sh", `connect-src 'self' ${authOrigin}`,
      ].join('; '),
    },
  });
}
