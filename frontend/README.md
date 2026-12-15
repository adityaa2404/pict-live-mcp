# PL MCP frontend

This React frontend serves the homepage and consent screen for [PL MCP](https://pict-live-mcp.vercel.app/), a hosted, non-commercial educational service.

The homepage shows how to connect an MCP client. During connection, Supabase Auth handles email sign-in or signup. The consent screen displays the requested access and returns the user to the MCP client after approval.

- [Home.tsx](src/Home.tsx) contains the homepage.
- [OAuthConsent.tsx](src/OAuthConsent.tsx) handles sign-in, signup, and OAuth consent.
- [AuthPanels.tsx](src/AuthPanels.tsx) contains the sign-in, consent, and approval screens.
- [ProjectNotice.tsx](src/ProjectNotice.tsx) shows the project disclaimer and credits the original reports.

See the [PL MCP README](../README.md) for the hosted endpoint, tools, and skills.
