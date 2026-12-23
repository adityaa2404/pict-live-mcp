import assert from 'node:assert/strict';
import { createMcpHandler } from '@modelcontextprotocol/server';
import type { SupabaseClient } from '@supabase/supabase-js';
import type { CompanyRefresh } from './company-refresh.ts';
import { createPictServer } from './mcp.ts';

const modernVersion = '2026-07-28';
const legacyVersion = '2025-11-25';
const clientInfo = { name: 'pl-mcp-test', version: '1.0.0' };
const company = 'Enabl3';

const literals = [
  '[Question 1]',
  '[Question 2]',
  '[Question 3]',
  '[Round Name]',
  '(e.g., Online Assessment, Technical Interview 1)',
  '(e.g., Technical Interview 2, HR Round)',
  '[Detailed description of the round]',
  '[Easy, Medium, Hard]',
  '[How did you perform? What was challenging? Tips for this round?]',
  '[Your performance and tips]',
  '[How was your overall experience with the company? Positive, negative, or neutral?]',
  '[List of topics to prepare for this company and role, e.g., DSA, System Design, specific technologies, behavioral questions.]',
  '[Any general tips or advice for future candidates?]',
  '[Selected/Rejected/Waiting] (Optional)',
  '(e.g., LinkedIn, Company Website, Referral, On-Campus)',
];

const first = {
  id: 'report-1',
  source_url: 'https://pict.live/single/enabl3-1',
  company,
  data_json: {
    company,
    role: 'Software Engineer',
    mode: 'How did you apply? on campus (e.g., LinkedIn, Company Website, Referral, On-Campus)',
    rounds: [
      {
        round_name: 'Technical Interview',
        description: 'Verdict: [Selected/Rejected/Waiting] (Optional)',
        questions: ['Read arr[0].', '[Question 1]', 'How does the cache work? [Question 2]'],
      },
      {
        round_name: 'HR',
        description: 'Talk about your work.',
        questions: ['What did you build?'],
      },
      { round_name: '[Round Name]', description: '[Detailed description of the round]' },
    ],
    questions: ['Read arr[0].', 'How does the cache work?', 'What did you build?', 'Explain a project.'],
    tips: [
      ...literals,
      'Your Experience: [Your performance and tips]',
      '[Any general tips or advice for future candidates?] Be precise on your resume',
      'A real similar token [Question 4]',
      'A nonmatching case [question 1]',
    ],
  },
};
const second = {
  id: 'report-2',
  source_url: 'https://pict.live/single/enabl3-2',
  company,
  data_json: {
    company,
    rounds: [{
      round_name: 'Technical Interview',
      description: 'Discuss database indexes.',
      questions: ['When would you add an index?'],
    }],
  },
};

function testHandler() {
  const database = {
    rpc(name: string, args: Record<string, unknown>) {
      switch (name) {
        case 'search_interviews':
          return { data: args.filter_company !== company ? [] : args.search_query ? [first] : [first, second] };
        case 'get_experience':
          return { data: first };
        case 'list_interview_companies':
          return { data: [{ company }] };
        default:
          throw new Error('Unexpected RPC ' + name);
      }
    },
  } as unknown as SupabaseClient;
  const refresh: CompanyRefresh = {
    request: () => Promise.reject(new Error('Unexpected refresh')),
    getStatus: () => Promise.reject(new Error('Unexpected refresh status lookup')),
  };
  return createMcpHandler(() => createPictServer(database, refresh));
}

function rpc(handler: ReturnType<typeof testHandler>, version = modernVersion) {
  return async (method: string, params: Record<string, unknown> = {}) => {
    const headers = new Headers({
      'content-type': 'application/json',
      accept: 'application/json, text/event-stream',
      'mcp-protocol-version': version,
    });
    if (version === modernVersion) {
      headers.set('mcp-method', method);
      const name = params.uri ?? params.name;
      if (typeof name === 'string') headers.set('mcp-name', name);
      params = { ...params, _meta: {
        'io.modelcontextprotocol/protocolVersion': version,
        'io.modelcontextprotocol/clientInfo': clientInfo,
        'io.modelcontextprotocol/clientCapabilities': {},
      } };
    }
    const response = await handler.fetch(new Request('http://localhost/pict-live-mcp', {
      method: 'POST',
      headers,
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }),
    }));
    const body = await response.text();
    assert.equal(response.status, 200, body);
    const data = response.headers.get('content-type')?.includes('text/event-stream')
      ? body.split(/\r?\n/).find((line) => line.startsWith('data: '))?.slice(6)
      : body;
    assert.ok(data, body);
    const reply = JSON.parse(data);
    assert.equal(reply.error, undefined, body);
    return reply.result;
  };
}

Deno.test('discovers and loads all four skills without client extension capabilities', async () => {
  const call = rpc(testHandler());
  const discovery = await call('server/discover');
  assert.ok(discovery.supportedVersions.includes(modernVersion));
  assert.ok(discovery.capabilities.extensions['io.modelcontextprotocol/skills']);
  assert.ok(discovery.capabilities.resources);
  assert.match(discovery.instructions, /A greeting needs no tool call or intake question/);

  const listed = await call('skills/list');
  assert.equal(listed.resultType, 'complete');
  assert.ok(Number.isInteger(listed.ttlMs));
  assert.match(listed.cacheScope, /^(public|private)$/);
  assert.deepEqual(listed.skills.map((entry: { uri: string }) => entry.uri), [
    'skill://find-company-experiences/SKILL.md',
    'skill://interview-prep-md/SKILL.md',
    'skill://pl-mcp-welcome/SKILL.md',
    'skill://prepare-for-company/SKILL.md',
  ]);
  for (const entry of listed.skills) {
    const loaded = await call('skills/get', { uri: entry.uri });
    assert.deepEqual(loaded.skill, entry);
    assert.deepEqual(entry.resources.map(({ uri }: { uri: string }) => uri).sort(), [
      entry.uri, entry.uri.replace('SKILL.md', 'guardrails.md'),
    ]);
    for (const resource of entry.resources) {
      const read = await call('resources/read', { uri: resource.uri });
      assert.equal(read.contents.length, 1);
      assert.equal(read.contents[0].uri, resource.uri);
      const bytes = new TextEncoder().encode(read.contents[0].text);
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      assert.equal(resource.size, bytes.length);
      assert.equal(resource.digest, 'sha256:' + digest.toHex());
      if (resource.uri === entry.uri) {
        assert.ok(read.contents[0].text.startsWith(
          `---\nname: ${entry.frontmatter.name}\ndescription: ${entry.frontmatter.description}\n---\n`,
        ));
        assert.match(read.contents[0].text, /\]\(guardrails\.md\)/);
      }
    }
  }
  assert.ok(Array.isArray((await call('resources/list')).resources));
  const tools = await call('tools/list');
  assert.equal(tools.tools.length, 9);
  assert.ok(tools.tools.some(({ name }: { name: string }) => name === 'prepare_for_company'));
});

Deno.test('legacy clients can initialize, list tools, and call prep with the same guidance', async () => {
  const call = rpc(testHandler(), legacyVersion);
  const initialized = await call('initialize', { protocolVersion: legacyVersion, capabilities: {}, clientInfo });
  assert.equal(initialized.protocolVersion, legacyVersion);
  assert.match(initialized.instructions, /Call this first for any interview preparation request/);
  assert.match(initialized.instructions, /A greeting needs no tool call or intake question/);
  assert.match(initialized.instructions, /Collect those inputs only after the user requests or accepts a prep document/);
  const { tools } = await call('tools/list');
  assert.equal(tools.length, 9);
  const detail = tools.find(({ name }: { name: string }) => name === 'get_experience');
  assert.deepEqual(detail.inputSchema.properties.include.items.enum, ['rounds', 'questions', 'tips']);
  const result = await call('tools/call', {
    name: 'prepare_for_company',
    arguments: { company: 'Missing Company' },
  });
  const prep = JSON.parse(result.content[0].text);
  assert.equal(prep.status, 'not_found');
  assert.match(prep.next_step, /general preparation/);
  assert.match(prep.document_guidance.before_writing, /assessment date.*preparation level/);
  assert.ok(prep.document_guidance.sections.length > 0);
});

Deno.test('prep keeps each report and its rounds once and strips only the specified literals', async () => {
  const call = rpc(testHandler());
  const result = await call('tools/call', {
    name: 'prepare_for_company',
    arguments: { company, focus: 'software' },
  });
  const prep = JSON.parse(result.content[0].text);
  assert.equal(prep.status, 'ok');
  assert.equal(prep.experience_count, 2);
  assert.deepEqual(prep.evidence.map((report: { experience_id: string }) => report.experience_id),
    [first.id, second.id]);
  assert.deepEqual(prep.evidence.map((report: { source_url: string }) => report.source_url),
    [first.source_url, second.source_url]);
  assert.deepEqual(prep.evidence[0].rounds, [
    { name: 'Technical Interview', description: '', questions: ['Read arr[0].', 'How does the cache work?'] },
    { name: 'HR', description: 'Talk about your work.', questions: ['What did you build?'] },
  ]);
  assert.deepEqual(prep.evidence[1].rounds, [{
    name: 'Technical Interview',
    description: 'Discuss database indexes.',
    questions: ['When would you add an index?'],
  }]);
  assert.deepEqual(prep.evidence[0].questions, ['Explain a project.']);
  assert.deepEqual(prep.evidence[0].tips, [
    'Be precise on your resume',
    'A real similar token [Question 4]',
    'A nonmatching case [question 1]',
  ]);
  for (const key of ['rounds', 'questions', 'tips']) assert.ok(!(key in prep));
  for (const literal of literals) assert.ok(!result.content[0].text.includes(literal), literal);
  assert.match(prep.document_guidance.before_writing, /provisional/);

  const detail = await call('tools/call', { name: 'get_experience', arguments: { id: first.id } });
  const { experience } = JSON.parse(detail.content[0].text);
  assert.equal(experience.mode, 'How did you apply? on campus');
  assert.equal(experience.rounds[0].description, null);
  assert.deepEqual(experience.rounds[0].questions, ['Read arr[0].', 'How does the cache work?']);
  for (const literal of literals) assert.ok(!detail.content[0].text.includes(literal), literal);
});
