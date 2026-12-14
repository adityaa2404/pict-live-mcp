import type { FormEventHandler } from 'react';
import { Brand } from './Shell';
import ProjectNotice from './ProjectNotice';

interface ErrorPanelProps {
  title: string;
  message: string;
  endpoint: string;
  onRetry?: () => void;
}

interface SignInPanelProps {
  authorizationId: string;
  email: string;
  onEmailChange: (email: string) => void;
  onPasswordSignIn: FormEventHandler<HTMLFormElement>;
  onMagicLink: () => void;
  error: string;
  magicMessage: string;
  busy: boolean;
}

export interface Permission {
  description: string;
  label: string;
}

export interface ConsentDetails {
  clientName: string;
  clientId: string;
  redirectUri: string;
  email: string;
  permissions: Permission[];
}

interface ConsentPanelProps extends ConsentDetails {
  action: 'approve' | 'deny' | 'switch' | null;
  busy: boolean;
  error: string;
  onSwitch: () => void;
  onApprove: () => void;
  onDeny: () => void;
}

export function AuthHeader() {
  return (
    <header className="sticky top-0 z-30 bg-surface border-b border-outline-variant">
      <ProjectNotice />
      <div className="max-w-7xl mx-auto px-xl py-md flex items-center justify-between gap-lg">
        <Brand href="/" badge="OAUTH 2.1" />

        <div className="flex items-center gap-md">
          <span className="hidden sm:inline-flex items-center gap-xs font-label text-label-sm uppercase text-on-surface-variant">
            <span className="material-symbols-outlined text-title-md text-tertiary" aria-hidden="true">verified_user</span>
            <span>PKCE ENFORCED</span>
          </span>
        </div>
      </div>
    </header>
  );
}

export function LoadingPanel({ message }: { message: string }) {
  return (
    <section id="view-loading" aria-live="polite" className="bg-surface-container-lowest border border-outline-variant rounded-md p-xl flex flex-col items-center text-center gap-md">
      <div className="w-12 h-12 rounded-full bg-surface-container-low border border-outline-variant flex items-center justify-center">
        <span className="material-symbols-outlined text-headline-md text-primary animate-spin-slow" aria-hidden="true">progress_activity</span>
      </div>
      <div className="flex flex-col gap-xs">
        <h1 className="font-headline text-headline-md text-on-surface">
          Verifying authorization request
        </h1>
        <p id="loading-subtitle" className="font-body text-body-md text-on-surface-variant">
          {message}
        </p>
      </div>
    </section>
  );
}

export function ErrorPanel({ title, message, endpoint, onRetry }: ErrorPanelProps) {
  return (
    <section id="view-error" aria-live="assertive" className="bg-surface-container-lowest border border-error rounded-md overflow-hidden">
      <div className="bg-error-container px-lg py-sm border-b border-error flex items-center justify-between">
        <span className="font-label text-label-sm uppercase text-on-error-container">AUTHORIZATION ERROR</span>
        <span className="material-symbols-outlined text-title-md text-on-error-container" aria-hidden="true">error</span>
      </div>
      <div className="p-xl flex flex-col gap-lg">
        <div className="flex flex-col gap-xs">
          <h1 id="error-title" className="font-headline text-headline-md text-on-surface text-balance">
            {title}
          </h1>
          <p id="error-message" className="font-body text-body-md text-on-surface-variant text-pretty">
            {message}
          </p>
        </div>

        <div className="bg-surface-dim border border-outline-variant rounded-sm p-md flex flex-col gap-xs">
          <span className="font-label text-label-sm uppercase text-on-surface-variant">MCP ENDPOINT</span>
          <span className="font-label text-label-md text-on-surface break-all">
            {endpoint}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-md">
          {onRetry && <button type="button" onClick={onRetry} className="inline-flex items-center justify-center gap-sm bg-primary text-on-primary rounded-full px-lg py-sm font-body text-label-lg hover:bg-primary-container hover:text-on-primary-container transition-colors duration-state-change">
            <span className="material-symbols-outlined text-title-md" aria-hidden="true">refresh</span>
            <span>Retry Request</span>
          </button>}
          <a href="/" className="inline-flex items-center justify-center gap-sm bg-surface-container-low text-on-surface border border-outline-variant rounded-full px-lg py-sm font-body text-label-lg hover:bg-surface-container transition-colors duration-state-change">
            <span>Back to PL MCP</span>
          </a>
        </div>
      </div>
    </section>
  );
}

export function SignInPanel({ authorizationId, email, onEmailChange, onPasswordSignIn, onMagicLink, error, magicMessage, busy }: SignInPanelProps) {
  return (
    <section id="view-signin" className="bg-surface-container-lowest border border-outline-variant rounded-md overflow-hidden">
      <div className="bg-surface-container-low px-lg py-sm border-b border-outline-variant flex items-center justify-between">
        <span className="font-label text-label-sm uppercase text-primary">STEP 1 OF 2 · AUTHENTICATE</span>
        <span className="font-label text-label-sm uppercase text-on-surface-variant">SUPABASE AUTH</span>
      </div>

      <div className="p-xl flex flex-col gap-lg">
        <div className="flex flex-col gap-xs">
          <h1 className="font-headline text-headline-md text-on-surface text-balance">
            Sign in to authorize PL MCP
          </h1>
          <p className="font-body text-body-md text-on-surface-variant text-pretty">
            Sign in with your Supabase account to review and approve the application&#39;s access request. Your authorization session will be preserved.
          </p>
        </div>

        {/* Inline Sign-in Error / Success Banner */}
        <div hidden={!error} role="alert" className="bg-error-container border border-error rounded-sm p-md flex items-start gap-sm">
          <span className="material-symbols-outlined text-title-md text-on-error-container shrink-0" aria-hidden="true">warning</span>
          <p id="signin-feedback-text" className="font-body text-body-md text-on-error-container">{error}</p>
        </div>

        <div hidden={!magicMessage} role="status" className="bg-surface-container-low border border-tertiary rounded-sm p-md flex items-start gap-sm">
          <span className="material-symbols-outlined text-title-md text-tertiary shrink-0" aria-hidden="true">mark_email_read</span>
          <p id="signin-magic-text" className="font-body text-body-md text-on-surface">{magicMessage}</p>
        </div>

        <form onSubmit={onPasswordSignIn} className="flex flex-col gap-md" noValidate>
          <div className="flex flex-col gap-xs">
            <label htmlFor="signin-email" className="font-label text-label-md uppercase text-on-surface-variant">
              Email address
            </label>
            <input id="signin-email" name="email" value={email} onChange={(event) => onEmailChange(event.target.value)} type="email" required autoComplete="email" placeholder="you@example.com" className="w-full bg-surface-dim border border-outline-variant rounded-sm px-md py-sm font-body text-body-md text-on-surface placeholder:text-outline focus:border-primary focus:ring-1 focus:ring-primary" />
          </div>

          <div className="flex flex-col gap-xs">
            <label htmlFor="signin-password" className="font-label text-label-md uppercase text-on-surface-variant">
              Password
            </label>
            <input id="signin-password" name="password" type="password" required autoComplete="current-password" placeholder="Enter your password" className="w-full bg-surface-dim border border-outline-variant rounded-sm px-md py-sm font-body text-body-md text-on-surface placeholder:text-outline focus:border-primary focus:ring-1 focus:ring-primary" />
          </div>

          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-sm pt-xs">
            <button type="submit" disabled={busy} className="flex-1 inline-flex items-center justify-center gap-sm bg-primary text-on-primary rounded-full px-xl py-sm font-body text-label-lg hover:bg-primary-container hover:text-on-primary-container transition-colors duration-state-change disabled:opacity-50 disabled:cursor-not-allowed">
              <span>Sign in &amp; Continue</span>
            </button>

            <button type="button" onClick={onMagicLink} disabled={busy} className="inline-flex items-center justify-center gap-sm bg-surface-container-low text-on-surface border border-outline-variant rounded-full px-lg py-sm font-body text-label-lg hover:bg-surface-container transition-colors duration-state-change disabled:opacity-50 disabled:cursor-not-allowed">
              <span>Send Magic Link</span>
            </button>
          </div>
        </form>

        <div className="pt-md border-t border-outline-variant flex items-center justify-between gap-sm">
          <span className="font-label text-label-sm uppercase text-on-surface-variant">PRESERVED AUTH ID</span>
          <span id="signin-auth-id" className="font-label text-label-sm text-on-surface tabular-nums truncate max-w-xs">{authorizationId}</span>
        </div>
      </div>
    </section>
  );
}

export function ConsentPanel({ clientName, clientId, redirectUri, email, permissions, action, busy, error, onSwitch, onApprove, onDeny }: ConsentPanelProps) {
  return (
    <section id="view-consent" className="bg-surface-container-lowest border border-outline-variant rounded-md overflow-hidden">
      <div className="bg-surface-container-low px-lg py-sm border-b border-outline-variant flex items-center justify-between gap-sm">
        <span className="font-label text-label-sm uppercase text-primary">AUTHORIZATION REQUEST</span>
        <span className="inline-flex items-center gap-xs font-label text-label-sm uppercase text-tertiary">
          <span className="w-1.5 h-1.5 rounded-full bg-tertiary animate-scan-dot"></span>
          <span>SUPABASE OAUTH 2.1</span>
        </span>
      </div>

      <div className="p-xl flex flex-col gap-lg">
        {/* Client Header */}
        <div className="flex items-start justify-between gap-md">
          <div className="flex items-center gap-md">
            <div className="w-12 h-12 rounded-md bg-surface-container-low border border-outline-variant flex items-center justify-center shrink-0">
              <span className="material-symbols-outlined text-headline-md text-primary" aria-hidden="true">hub</span>
            </div>
            <div className="flex flex-col gap-xs">
              <h1 id="client-name" className="font-headline text-headline-md text-on-surface">
                {clientName}
              </h1>
              <p id="client-meta" className="font-label text-label-sm text-on-surface-variant break-all">
                Client ID: {clientId}
              </p>
            </div>
          </div>
        </div>

        <p className="font-body text-body-md text-on-surface-variant text-pretty">
          <strong id="client-name-inline" className="text-on-surface font-semibold">{clientName}</strong> is requesting permission to connect to your <strong className="text-on-surface font-semibold">PL MCP</strong> interview intelligence server.
        </p>

        {/* Client Redirect & Target Endpoint Info */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-sm">
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col gap-xs">
            <span className="font-label text-label-sm uppercase text-on-surface-variant">REDIRECT URI</span>
            <span id="client-redirect-uri" className="font-label text-label-sm text-on-surface break-all">
              {redirectUri}
            </span>
          </div>
          <div className="bg-surface-container-low border border-outline-variant rounded-sm p-md flex flex-col gap-xs">
            <span className="font-label text-label-sm uppercase text-on-surface-variant">SIGNED IN AS</span>
            <div className="flex items-center justify-between gap-xs">
              <span id="user-email" className="font-body text-body-md text-on-surface truncate">
                {email}
              </span>
              <button type="button" onClick={onSwitch} disabled={busy} className="font-label text-label-sm uppercase text-primary hover:underline shrink-0">
                Switch
              </button>
            </div>
          </div>
        </div>

        {/* Requested Scopes */}
        <div className="bg-surface-dim border border-outline-variant rounded-sm p-md flex flex-col gap-sm">
          <span className="font-label text-label-sm uppercase text-on-surface-variant">REQUESTED PERMISSIONS</span>
          <ul className="flex flex-col gap-sm">
                {permissions.map(({ description, label }) => (
                  <li key={label} className="flex items-start gap-sm">
                    <span className="material-symbols-outlined text-title-md text-tertiary shrink-0" aria-hidden="true">check_circle</span>
                    <div className="flex flex-col">
                      <span className="font-body text-body-md text-on-surface">{description}</span>
                      <span className="font-label text-label-sm text-on-surface-variant">{label}</span>
                    </div>
                  </li>
                ))}
              </ul>
        </div>

        {/* Action Error Banner */}
        <div hidden={!error} role="alert" className="bg-error-container border border-error rounded-sm p-md flex items-start gap-sm">
          <span className="material-symbols-outlined text-title-md text-on-error-container shrink-0" aria-hidden="true">error</span>
          <p id="consent-error-text" className="font-body text-body-md text-on-error-container">{error}</p>
        </div>

        {/* Approve / Deny Actions */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-sm pt-xs">
          <button type="button" onClick={onApprove} disabled={busy} className="flex-1 inline-flex items-center justify-center gap-sm bg-primary text-on-primary rounded-full px-xl py-sm font-body text-label-lg hover:bg-primary-container hover:text-on-primary-container transition-colors duration-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50 disabled:cursor-not-allowed">
            <span className="material-symbols-outlined text-title-md" aria-hidden="true">lock_open</span>
            <span id="approve-btn-label">{action === 'approve' ? 'Authorizing...' : 'Authorize Access'}</span>
          </button>

          <button type="button" onClick={onDeny} disabled={busy} className="inline-flex items-center justify-center gap-sm bg-surface-container-low text-on-surface border border-outline-variant rounded-full px-xl py-sm font-body text-label-lg hover:bg-error-container hover:text-on-error-container hover:border-error transition-colors duration-state-change focus-visible:outline focus-visible:outline-2 focus-visible:outline-error disabled:opacity-50 disabled:cursor-not-allowed">
            <span id="deny-btn-label">{action === 'deny' ? 'Denying...' : 'Deny Access'}</span>
          </button>
        </div>
      </div>
    </section>
  );
}
