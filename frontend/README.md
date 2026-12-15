# PL MCP frontend

This React and TypeScript app provides the homepage and OAuth consent page. The consent flow supports email-and-password sign-in, signup, and magic links. After approval, the page lets the user continue to the MCP client's callback.

## Run locally

Use Node.js 22.12 or later. From `frontend/`, run:

```sh
npm ci
npm run dev
```

- `/` opens the homepage.
- `/oauth/consent?preview` opens the design preview in the Vite dev server. Its tabs show consent, sign-in, signup, approval, loading, and error states.
- `/oauth/consent?authorization_id=…` handles a real authorization request issued by Supabase. Copy `.env.example` to `.env.local` and fill in the public project key to use this flow locally.

Run `npm run build` to type-check and compile the production assets to `dist/`. Run `npm run preview` to serve that build locally.

## Deploy to Vercel

1. Import the repository. Set **Root Directory** to `frontend`, use the **Vite** preset, and select Node.js 22.x or later. The included `vercel.json` sets the build command, output directory, and consent rewrite. [Vercel Vite guide](https://vercel.com/docs/frameworks/frontend/vite)
2. Set `VITE_SUPABASE_URL` to the Supabase project URL and `VITE_SUPABASE_PUBLISHABLE_KEY` to the project's publishable key (or legacy anon key) in Vercel. These variables go into the browser build. Keep server and service-role keys in the backend.
3. Enable the Supabase OAuth 2.1 server. In Supabase Auth URL Configuration, set the **Site URL** to the deployed frontend origin. In the OAuth Server settings, set the **Authorization Path** to `/oauth/consent`. Add the site's consent callback to the Auth **Redirect URLs** list, for example `https://your-app.vercel.app/oauth/consent?authorization_id=*`. Keep the same path pattern on `http://localhost:5173` if testing locally. [Supabase OAuth setup](https://supabase.com/docs/guides/auth/oauth-server/getting-started) · [Supabase redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls)
4. Enable the Email provider and new user signups in Supabase for self-service registration. Set up custom SMTP to send confirmation emails and magic links to people outside the Supabase team. [Supabase SMTP setup](https://supabase.com/docs/guides/auth/auth-smtp)
5. Start the connection from the MCP client. Open any email link in the same browser to return to the pending request. Approve access and choose **Continue to MCP client** to complete the callback. [Supabase OAuth flows](https://supabase.com/docs/guides/auth/oauth-server/oauth-flows)

The MCP endpoint continues to run on the Supabase Edge Function. This frontend handles the browser consent step. The MCP client still requires its OAuth registration and a way to initiate authorization against the Supabase issuer.
