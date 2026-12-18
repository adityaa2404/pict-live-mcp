---
name: pl-mcp-setup
description: Guide a user through connecting the hosted PL MCP interview-preparation server to their AI client, including client-specific setup, browser OAuth consent, and a connection check.
---

# Connect PL MCP

Use this skill when the user asks to connect or configure PL MCP. PL MCP is an independent educational wrapper for publicly reported PICT Live interview experiences; the original content belongs to its contributors and rights holders.

The hosted MCP endpoint is `https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp`. Use Streamable HTTP with OAuth. If the user supplied the endpoint from a different PL MCP deployment, use that endpoint instead. The website's manual guide is at <https://pict-live-mcp.vercel.app/how-to>.

## Setup workflow

1. Identify the user's client from the request or environment. Ask which client they are using if it is unclear.
2. Explain the client-specific steps below in order. If the user asks for help configuring their client and the environment allows it, use the supported configuration mechanism. Preserve their other MCP entries and existing settings. If the interface or command differs by client version, use its official documentation.
3. Start the client's OAuth connection. Ask the user to complete the sign-in and review and approve the OAuth request in their own browser. If registration or email verification is needed, follow the PL MCP page instructions and return to the pending authorization request. Never request passwords, magic links, verification codes, or a Supabase service-role key in chat.
4. After the client reports a connection, discover its tools. Verify with a read-only `list_companies` or `data_status` call if available. If the client configuration only becomes active after restarting, tell the user how to restart the client and verify it in the next session.
5. Offer a starter prompt and report any setup step that still needs the user's interaction. A configured endpoint alone does not establish a verified connection.

## Client-specific directions

### ChatGPT

1. Open Plugins and choose the option to add a custom MCP server. If the client still shows the older Apps interface, use its custom app creation option. The feature is subject to account and workspace permissions.
2. Name it `PL MCP`, provide the hosted endpoint, and choose OAuth authentication. Review the client's permission prompt and create the connection.
3. Complete PL MCP sign-in and approval, then select the connected plugin or app in a chat.

[Official ChatGPT connection guide](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

### Codex

Use the native Codex MCP commands if the CLI is installed and the user authorizes configuration.

```sh
codex mcp add pl-mcp --url https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp
codex mcp login pl-mcp
codex mcp list
```

In the IDE extension, use the MCP servers settings, add a Streamable HTTP server, save, and authenticate. If a restart is requested, follow the client's prompt.

[Official Codex MCP guide](https://developers.openai.com/codex/mcp)

### Claude Code

```sh
claude mcp add --transport http pl-mcp https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp
```

Open Claude Code and use `/mcp` to select PL MCP and start authentication. Choose the configuration scope appropriate for the user's project.

[Official Claude Code MCP guide](https://code.claude.com/docs/en/mcp)

### Claude web or desktop

Open Customize → Connectors and add a custom web connector. Name it `PL MCP`, enter the HTTPS endpoint, select OAuth sign-in and use dynamic registration if required. Complete the browser consent and enable the connector in the conversation.

[Official Claude custom connector guide](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

### VS Code / Copilot

Open the Command Palette and choose `MCP: Add Server`. Select HTTP, enter the PL MCP endpoint, name it `pl-mcp`, select the intended user/workspace configuration and start/authenticate the server using the client’s MCP controls.

For an editor-managed `.vscode/mcp.json` configuration, merge this entry into the existing configuration when appropriate.

```json
{
  "servers": {
    "pl-mcp": {
      "type": "http",
      "url": "https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp"
    }
  }
}
```

[Official VS Code MCP configuration](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)

### Cursor

Use Tools & MCP settings or merge the following entry into the existing `.cursor/mcp.json` (workspace) or `~/.cursor/mcp.json` (user) file. Complete the displayed authentication flow before using its tools.

```json
{
  "mcpServers": {
    "pl-mcp": {
      "url": "https://cpiwdkmlzxzugmqdypim.supabase.co/functions/v1/pict-live-mcp"
    }
  }
}
```

[Official Cursor MCP guide](https://cursor.com/docs/mcp)

## After connecting

Suggest this starter prompt:

> Use PL MCP to find Amazon internship interview experiences and show the reported rounds with source links.

Explain that users can search by company, fetch individual reports, compare companies and generate evidence-based preparation guides. Credit original interview sources. The server may queue a company refresh on a search miss, so use a read-only status or company list call for the initial connection check. Report an empty index or an unavailable connection honestly. If custom remote MCP is unsupported by the selected client, guide the user toward a compatible client instead of attempting to bypass its access controls.
