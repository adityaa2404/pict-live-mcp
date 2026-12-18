import { useState, type ReactNode } from 'react';
import { Footer, Header } from './Shell';
import { mcpEndpoint } from './config';

const skillPath = '/skills/pl-mcp-setup/SKILL.md';
const skillUrl = `https://pict-live-mcp.vercel.app${skillPath}`;
const starterPrompt = 'Use PL MCP to find Amazon internship interview experiences and show the reported rounds with source links.';
const agentPrompt = `Read ${skillUrl} and follow the setup skill. Help me connect PL MCP to my AI client using ${mcpEndpoint}. Guide me through the steps, let me complete sign-in and consent, then verify the connection.`;

const clients = {
  chatgpt: {
    name: 'ChatGPT',
    instructions: 'Open Plugins, use the add menu to create a custom MCP connection, name it PL MCP, enter the endpoint and select OAuth authentication. In the older Apps interface, use Settings → Apps → Create when available.',
    note: 'Custom server setup depends on your account and workspace permissions.',
    docs: 'https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt',
  },
  claude: {
    name: 'Claude',
    instructions: 'Open Customize → Connectors, add a custom web connector, name it PL MCP, paste the endpoint and choose OAuth sign-in. Use automatic client registration if required.',
    note: 'On an older interface, the option may be called Add custom connector.',
    docs: 'https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp',
  },
  codex: {
    name: 'Codex',
    instructions: 'In your terminal, add the remote server and start its OAuth login.',
    command: `codex mcp add pl-mcp --url ${mcpEndpoint}\ncodex mcp login pl-mcp`,
    note: 'In the IDE extension, you can also use the MCP servers settings to add a Streamable HTTP server and authenticate.',
    docs: 'https://developers.openai.com/codex/mcp',
  },
  claudeCode: {
    name: 'Claude Code',
    instructions: 'Run this command in your project terminal. Open Claude Code and use /mcp to authenticate PL MCP.',
    command: `claude mcp add --transport http pl-mcp ${mcpEndpoint}`,
    docs: 'https://code.claude.com/docs/en/mcp',
  },
  vscode: {
    name: 'VS Code / Copilot',
    instructions: 'Open the Command Palette, run MCP: Add Server, choose HTTP, paste the endpoint, and enter pl-mcp as its name. Choose the scope you want and start or authenticate the server in the MCP server list.',
    note: 'Use the MCP configuration for your active Copilot or editor session.',
    docs: 'https://code.visualstudio.com/docs/agents/reference/mcp-configuration',
  },
  cursor: {
    name: 'Cursor',
    instructions: 'Open Settings → Tools & MCP or add this entry to your existing .cursor/mcp.json configuration. Merge the entry with any servers you already use.',
    command: JSON.stringify({ mcpServers: { 'pl-mcp': { url: mcpEndpoint } } }, null, 2),
    docs: 'https://cursor.com/docs/mcp',
  },
} satisfies Record<string, { name: string; instructions: string; command?: string; note?: string; docs: string }>;

type Client = keyof typeof clients;

function CopyBlock({ value, label }: { value: string; label: string }) {
  const [feedback, setFeedback] = useState('');

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setFeedback('Copied!');
    } catch {
      setFeedback('Select and copy the text below.');
    }
  }

  return (
    <div className="min-w-0 overflow-hidden rounded-sm border border-outline-variant bg-surface-dim">
      <div className="flex flex-wrap items-center justify-end gap-sm border-b border-outline-variant px-md py-sm bg-surface-container-low">
        <span role="status" className={feedback === 'Copied!' ? 'sr-only' : 'mr-auto font-label text-label-sm text-on-surface-variant'}>{feedback}</span>
        <button type="button" onClick={copy} className="rounded-sm border border-outline-variant bg-surface-container px-md py-xs font-body text-label-lg text-on-surface hover:border-primary hover:text-primary focus-visible:outline focus-visible:outline-primary">
          {feedback === 'Copied!' ? 'Copied!' : label}
        </button>
      </div>
      <pre className="whitespace-pre-wrap [overflow-wrap:anywhere] p-md font-label text-label-md leading-relaxed text-on-surface select-text"><code>{value}</code></pre>
    </div>
  );
}

function Step({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <li className="group grid min-w-0 grid-cols-[36px_minmax(0,1fr)] gap-sm sm:gap-lg">
      <div className="flex flex-col items-center" aria-hidden="true">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-primary/40 bg-primary-container/50 font-label text-label-lg text-primary">{number}</span>
        <span className="w-px flex-1 bg-outline-variant group-last:hidden" />
      </div>
      <div className="min-w-0 pb-xl group-last:pb-0">
        <div className="flex flex-col gap-md rounded-md border border-outline-variant bg-surface-container-lowest p-md sm:p-lg">
          <h2 className="font-title text-title-lg text-on-surface">{title}</h2>
          {children}
        </div>
      </div>
    </li>
  );
}

function ManualSetup() {
  const [client, setClient] = useState<Client>('chatgpt');
  const choice: { name: string; instructions: string; command?: string; note?: string; docs: string } = clients[client];

  return (
    <ol aria-label="Manual setup steps" className="flex flex-col">
      <Step number={1} title="Copy the MCP server URL">
        <p className="font-body text-body-md text-on-surface-variant">Use this remote Streamable HTTP address to connect PL MCP.</p>
        <CopyBlock value={mcpEndpoint} label="Copy MCP URL" />
      </Step>
      <Step number={2} title="Add PL MCP to your AI client">
        <label htmlFor="setup-client" className="font-label text-label-sm text-on-surface-variant">Choose your client</label>
        <select id="setup-client" value={client} onChange={(event) => setClient(event.target.value as Client)} className="w-full rounded-sm border-outline-variant bg-surface-container-low font-body text-body-md text-on-surface focus:border-primary focus:ring-primary/30">
          {Object.entries(clients).map(([value, item]) => <option key={value} value={value}>{item.name}</option>)}
        </select>
        <p className="font-body text-body-md text-on-surface-variant">{choice.instructions}</p>
        {choice.command && <CopyBlock key={client} value={choice.command} label="Copy setup" />}
        {choice.note && <p className="font-body text-body-md text-on-surface-variant">{choice.note}</p>}
        <a href={choice.docs} target="_blank" rel="noreferrer" className="self-start font-body text-label-lg text-primary hover:underline">{choice.name} setup documentation ↗</a>
      </Step>
      <Step number={3} title="Sign in and authorize">
        <p className="font-body text-body-md text-on-surface-variant">Your client will open a browser sign-in request. Sign in or create a PL MCP account if registration is available, review the requested access and approve it. Return to the client through the confirmation screen.</p>
        <p className="font-body text-body-md text-on-surface">If you receive an email confirmation or magic link, open it in the same browser to resume your authorization.</p>
      </Step>
      <Step number={4} title="Start preparing">
        <p className="font-body text-body-md text-on-surface-variant">Enable the connected PL MCP tools in your chat and try this prompt.</p>
        <CopyBlock value={starterPrompt} label="Copy example" />
        <p className="font-body text-body-md text-on-surface-variant">Ask for rounds, questions, company comparisons or a source-linked preparation plan.</p>
      </Step>
    </ol>
  );
}

function AgentSetup() {
  return (
    <ol aria-label="AI agent setup steps" className="flex flex-col">
      <Step number={1} title="Give your agent the setup skill">
        <p className="font-body text-body-md text-on-surface-variant">Paste this prompt into a coding agent or AI assistant. It can read the PL MCP setup skill and guide you through the connection for your client.</p>
        <CopyBlock value={agentPrompt} label="Copy prompt" />
        <a href={skillPath} target="_blank" rel="noreferrer" className="self-start font-body text-label-lg text-primary hover:underline">Read the setup skill ↗</a>
      </Step>
      <Step number={2} title="Follow the agent's instructions">
        <p className="font-body text-body-md text-on-surface-variant">The agent identifies your client and explains the correct configuration. If it can configure the client, review the changes. Complete sign-in and approval in your browser when prompted.</p>
      </Step>
      <Step number={3} title="Verify the connection and ask a question">
        <p className="font-body text-body-md text-on-surface-variant">Once the agent verifies that the PL MCP tools are available, use the example below to begin your interview preparation.</p>
        <CopyBlock value={starterPrompt} label="Copy example" />
      </Step>
    </ol>
  );
}

export default function HowTo() {
  const [mode, setMode] = useState<'manual' | 'agent'>('manual');

  return (
    <div className="min-h-screen flex flex-col bg-surface">
      <Header howTo />
      <main id="top" className="flex-1 px-md sm:px-xl py-2xl sm:py-3xl">
        <div className="mx-auto max-w-3xl">
          <div className="text-center flex flex-col items-center gap-md mb-2xl">
            <h1 className="font-headline text-headline-lg-mobile md:text-headline-lg text-on-surface">How to use PL MCP</h1>
            <p className="max-w-lg font-body text-body-lg text-on-surface-variant">Connect your AI client and start preparing with source-linked PICT Live interview experiences.</p>
            <div role="group" aria-label="Setup method" className="mt-sm inline-flex max-w-full flex-wrap justify-center gap-xs rounded-lg border border-outline-variant bg-surface-container-lowest p-xs">
              {([{ value: 'manual', label: 'Manual setup' }, { value: 'agent', label: 'AI agent setup' }] as const).map((option) => (
                <button key={option.value} type="button" aria-pressed={mode === option.value} onClick={() => setMode(option.value)} className={`rounded-sm px-md py-sm font-body text-label-lg transition-colors duration-state-change focus-visible:outline focus-visible:outline-primary ${mode === option.value ? 'bg-primary text-on-primary' : 'text-on-surface-variant hover:bg-surface-container hover:text-on-surface'}`}>
                  {option.label}
                </button>
              ))}
            </div>
          </div>
          {mode === 'manual' ? <ManualSetup /> : <AgentSetup />}
        </div>
      </main>
      <Footer detail="Crawl4AI · Supabase · Deno · OAuth 2.1" />
    </div>
  );
}
