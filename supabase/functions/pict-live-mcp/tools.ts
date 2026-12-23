import type { McpServer } from '@modelcontextprotocol/server';
import type { SupabaseClient } from '@supabase/supabase-js';
import { z } from 'zod';
import type { CompanyRefresh } from './company-refresh.ts';
import { prepDocumentGuidance, prepToolDescription } from './server-instructions.ts';

type JsonObject = Record<string, unknown>;

type SearchRow = {
  id: string;
  source_url: string;
  company: string;
  role: string | null;
  batch: string | null;
  branch: string | null;
  interview_date: string | null;
  technologies: string[];
  data_json: JsonObject;
  rank: number;
};

type Experience = {
  id?: string;
  source_url?: string;
  company?: string;
  role?: string | null;
  batch?: string | null;
  branch?: string | null;
  date?: string | null;
  published_at?: string | null;
  rounds?: Array<JsonObject>;
  questions?: string[];
  technologies?: string[];
  tips?: string[];
  [key: string]: unknown;
};

const toolResult = (value: unknown) => ({
  content: [{ type: 'text' as const, text: JSON.stringify(value, null, 2) }],
});

const templateStrings = [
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

function cleanEvidenceText(value: string): string | null {
  let cleaned = value;
  for (const template of templateStrings) {
    cleaned = cleaned.replaceAll(template, '');
  }
  if (cleaned === value) return value;

  // A field heading with no remaining value contributes no evidence.
  cleaned = cleaned.trim();
  return cleaned && !/^[\p{L}][\p{L}\p{N} /'()&-]*:$/u.test(cleaned) ? cleaned : null;
}

function cleanEvidenceValue(value: unknown): unknown {
  if (typeof value === 'string') return cleanEvidenceText(value);
  if (Array.isArray(value)) {
    return value.flatMap((item) => {
      const cleaned = cleanEvidenceValue(item);
      return typeof item === 'string' && cleaned === null ? [] : [cleaned];
    });
  }
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, cleanEvidenceValue(item)]));
  }
  return value;
}

function cleanExperience(data: JsonObject): Experience {
  const record = cleanEvidenceValue(data) as Experience;
  if (record.rounds) {
    record.rounds = record.rounds.filter((round) =>
      round.round_name || round.description || round.duration || textValues(round.questions).length
    );
  }
  return record;
}

function slugify(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '');
}

function canonicalizeUrl(value: string): string {
  const parsed = new URL(value.trim());
  parsed.protocol = parsed.protocol.toLowerCase();
  parsed.hostname = parsed.hostname.toLowerCase();
  parsed.search = '';
  parsed.hash = '';
  parsed.pathname = parsed.pathname.replace(/\/+$/, '');
  return parsed.toString().replace(/\/$/, '');
}

function normalizeRoleFamily(value?: string): string | null {
  if (!value) return null;
  const normalized = value.trim().toLowerCase();
  if (['backend', 'frontend', 'fullstack', 'full-stack', 'software', 'sde', 'engineering'].includes(normalized)) {
    return 'sde';
  }
  if (['qa', 'testing', 'quality'].includes(normalized)) return 'qa';
  if (['data', 'analytics', 'ml', 'ai'].includes(normalized)) return 'data';
  if (['product', 'business analyst'].includes(normalized)) return 'product';
  return normalized;
}

function uniqueStrings(values: unknown[]): string[] {
  const result: string[] = [];
  const seen = new Set<string>();
  for (const value of values) {
    if (typeof value !== 'string' || !value.trim()) continue;
    const clean = value.trim();
    const key = clean.toLocaleLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      result.push(clean);
    }
  }
  return result;
}

function textValues(values: unknown, limit?: number): string[] {
  const cleaned = uniqueStrings(Array.isArray(values) ? values : []);
  return limit === undefined ? cleaned : cleaned.slice(0, limit);
}

function keywords(value: string | undefined): string {
  return (value ?? '').match(/[A-Za-z0-9+#]+/g)?.slice(0, 8).join(' ') ?? '';
}

async function searchRows(
  db: SupabaseClient,
  query: string,
  company: string,
  limit: number,
  roleFamily: string | null = null,
  batch: string | null = null,
): Promise<SearchRow[]> {
  const { data, error } = await db.rpc('search_interviews', {
    search_query: query,
    filter_company: company || null,
    filter_role_family: roleFamily,
    filter_batch: batch,
    match_limit: limit,
  });
  if (error) throw new Error('Interview search failed: ' + error.message);
  return (data ?? []) as SearchRow[];
}

async function companyRecords(
  db: SupabaseClient,
  company: string,
): Promise<{ total: number; records: Experience[] }> {
  const [countResult, recordsResult] = await Promise.all([
    db.rpc('count_company_interviews', { p_company: company }),
    db.rpc('get_company_interviews', { p_company: company, p_limit: 50, p_offset: 0 }),
  ]);
  if (countResult.error) throw new Error('Company count failed: ' + countResult.error.message);
  if (recordsResult.error) throw new Error('Company records failed: ' + recordsResult.error.message);
  const rows = (recordsResult.data ?? []) as Array<{ data_json: Experience }>;
  return {
    total: Number(countResult.data ?? 0),
    records: rows.map((row) => cleanExperience(row.data_json)),
  };
}

async function companyOverview(
  db: SupabaseClient,
  company: string,
  topic?: string,
): Promise<JsonObject> {
  const { total, records: companyRecordsFound } = await companyRecords(db, company);
  const records = topic
    ? companyRecordsFound.filter((record) => {
      const needle = topic.toLocaleLowerCase();
      const roundText = (record.rounds ?? []).flatMap((round) => [
        String(round.round_name ?? ''),
        String(round.description ?? ''),
      ]);
      return [
        ...(record.questions ?? []),
        ...(record.tips ?? []),
        ...roundText,
      ].some((value) => value.toLocaleLowerCase().includes(needle));
    })
    : companyRecordsFound;

  const base: JsonObject = {
    company: companyRecordsFound[0]?.company ?? company,
    experience_count: total,
    records_analyzed: records.length,
    company_records_analyzed: companyRecordsFound.length,
    sample_limit: 50,
    is_sampled: total > companyRecordsFound.length,
    analysis_scope: 'Most recent stored records, up to 50.',
    topic_filter: topic ?? null,
  };

  if (records.length === 0) {
    return {
      ...base,
      roles: {},
      average_rounds: null,
      top_technologies: [],
      technology_frequency: [],
      questions: [],
      source_urls: [],
      message: 'No matching experiences found in the analyzed records.',
    };
  }

  const roles = new Map<string, number>();
  const technologyCounts = new Map<string, number>();
  const technologyNames = new Map<string, string>();
  const questions: string[] = [];
  const questionKeys = new Set<string>();
  const sourceUrls: string[] = [];
  let roundTotal = 0;

  for (const record of records) {
    if (record.role) roles.set(record.role, (roles.get(record.role) ?? 0) + 1);
    roundTotal += (record.rounds ?? []).length;
    if (record.source_url && !sourceUrls.includes(record.source_url)) sourceUrls.push(record.source_url);

    const seenInRecord = new Set<string>();
    for (const technology of textValues(record.technologies)) {
      const key = technology.toLocaleLowerCase();
      if (!seenInRecord.has(key)) {
        seenInRecord.add(key);
        technologyNames.set(key, technologyNames.get(key) ?? technology);
      }
    }
    for (const key of seenInRecord) {
      technologyCounts.set(key, (technologyCounts.get(key) ?? 0) + 1);
    }

    const candidates = [
      ...(record.questions ?? []),
      ...(record.rounds ?? []).flatMap((round) => textValues(round.questions)),
    ];
    for (const question of candidates) {
      if (questions.length >= 30) break;
      if (typeof question !== 'string' || !question.trim()) continue;
      const key = question.toLocaleLowerCase();
      if (!questionKeys.has(key)) {
        questionKeys.add(key);
        questions.push(question.trim());
      }
    }
  }

  const topTechnologies = [...technologyCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 10);

  return {
    ...base,
    roles: Object.fromEntries([...roles.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8)),
    average_rounds: Number((roundTotal / records.length).toFixed(2)),
    top_technologies: topTechnologies.map(([key]) => technologyNames.get(key)),
    technology_frequency: topTechnologies.map(([key, count]) => ({
      name: technologyNames.get(key),
      experience_count: count,
    })),
    questions,
    source_urls: sourceUrls,
  };
}

async function prepareForCompany(
  db: SupabaseClient,
  company: string,
  role?: string,
  focus?: string,
  maxExperiences = 5,
): Promise<JsonObject> {
  const limit = Math.max(1, Math.min(8, Math.trunc(maxExperiences)));
  const candidates = [
    keywords([role, focus].filter(Boolean).join(' ')),
    keywords(role),
    keywords(focus),
    '',
  ];
  const queries = [...new Set(candidates.map((query) => query.toLocaleLowerCase()))]
    .map((key) => candidates.find((query) => query.toLocaleLowerCase() === key) ?? '');
  const hits = new Map<string, SearchRow>();
  const queriesTried: Array<JsonObject> = [];

  for (const query of queries) {
    const matches = await searchRows(db, query, company, 20);
    queriesTried.push({ query, hit_count: matches.length });
    for (const hit of matches) {
      if (!hits.has(hit.id)) hits.set(hit.id, hit);
    }
    if (hits.size >= limit) break;
  }

  const reports = [...hits.values()].slice(0, limit);

  if (reports.length === 0) {
    const { data, error } = await db.rpc('list_interview_companies', { min_count: 1 });
    if (error) throw new Error('Company discovery failed: ' + error.message);
    return {
      status: 'not_found',
      company,
      closest_companies: (data ?? []).slice(0, 5).map((item: { company: string }) => item.company),
      queries_tried: queriesTried,
      next_step: 'Say that no candidate-reported experiences are available for this company. Offer clearly labeled general preparation for the stated role, or role-agnostic preparation if no role is known. Stay on stored evidence for preparation and do not start or offer a refresh.',
      document_guidance: prepDocumentGuidance,
    };
  }

  const roles: string[] = [];
  const batches: string[] = [];
  const sources: string[] = [];
  const roleKeys = new Set<string>();
  const batchKeys = new Set<string>();
  const technologyCounts = new Map<string, number>();
  const technologyNames = new Map<string, string>();
  const evidence: Array<JsonObject> = [];

  const addUnique = (target: string[], keys: Set<string>, value: unknown) => {
    if (typeof value !== 'string' || !value.trim()) return;
    const clean = value.trim();
    const key = clean.toLocaleLowerCase();
    if (!keys.has(key)) {
      keys.add(key);
      target.push(clean);
    }
  };

  for (const report of reports) {
    const record = cleanExperience(report.data_json);
    addUnique(roles, roleKeys, record.role);
    addUnique(batches, batchKeys, record.batch);
    const source = report.source_url;
    if (source && !sources.includes(source)) sources.push(source);

    const recordRounds = (record.rounds ?? []).map((round) => ({
      name: String(round.round_name ?? '').trim(),
      description: String(round.description ?? ''),
      questions: textValues(round.questions, 10),
    }));
    const roundQuestionKeys = new Set(recordRounds.flatMap((round) =>
      round.questions.map((question) => question.toLocaleLowerCase())
    ));
    const additionalQuestions = textValues(record.questions)
      .filter((question) => !roundQuestionKeys.has(question.toLocaleLowerCase())).slice(0, 10);

    const recordTechnologies = new Map<string, string>();
    for (const technology of textValues(record.technologies)) {
      recordTechnologies.set(technology.toLocaleLowerCase(), technology);
    }
    for (const [key, value] of recordTechnologies) {
      technologyCounts.set(key, (technologyCounts.get(key) ?? 0) + 1);
      technologyNames.set(key, technologyNames.get(key) ?? value);
    }

    evidence.push({
      experience_id: report.id,
      role: record.role ?? null,
      batch: record.batch ?? null,
      date: record.published_at ?? record.date ?? null,
      source_url: source,
      rounds: recordRounds,
      questions: additionalQuestions,
      technologies: textValues(record.technologies, 15),
      tips: textValues(record.tips, 5),
    });
  }

  const technologyFrequency = [...technologyCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 15)
    .map(([key, count]) => ({ name: technologyNames.get(key), experience_count: count }));

  return {
    status: 'ok',
    company,
    experience_count: reports.length,
    roles,
    batches,
    technologies: technologyFrequency.map((item) => item.name),
    technology_frequency: technologyFrequency,
    sources,
    evidence,
    queries_tried: queriesTried,
    model_instructions:
      'Write a preparation brief using only this evidence. Cite source URLs beside relevant claims. ' +
      'Use evidence entries to keep each interview’s rounds and questions together. ' +
      'Distinguish repeated patterns from one-off reports; technology_frequency counts distinct ' +
      'experiences, not mentions. Do not invent questions, rounds, or company facts. If evidence is thin, say so.',
    document_guidance: prepDocumentGuidance,
  };
}

export function registerPictTools(server: McpServer, db: SupabaseClient, refreshCompany: CompanyRefresh): void {
  server.registerTool(
    'search_experiences',
    {
      title: 'Search interview experiences',
      description: 'Call first when the user asks to find, list, or see stored PICT interview reports by company, keyword, or filter. On a company miss, this can automatically queue a company-scoped PICT Live refresh. Report the refresh status and retry after ingestion finishes.',
      inputSchema: {
        query: z.string().default(''),
        company: z.string().optional(),
        role_family: z.string().optional(),
        batch: z.string().optional(),
        limit: z.number().int().min(1).max(50).default(10),
      },
    },
    async ({ query, company, role_family, batch, limit }) => {
      const companyName = company?.trim() ?? '';
      const rows = await searchRows(db, query, companyName, limit, normalizeRoleFamily(role_family), batch ?? null);
      const refresh = rows.length === 0 && companyName ? await refreshCompany.request(companyName) : undefined;
      return toolResult({
        count: rows.length,
        experiences: rows.map((row) => cleanEvidenceValue({
          id: row.id,
          source_url: row.source_url,
          company: row.company,
          role: row.role,
          batch: row.batch,
          branch: row.branch,
          date: row.interview_date,
          technologies: row.technologies ?? [],
        })),
        message: rows.length ? '' : refresh?.message ?? 'No records found. Call list_companies to see available data.',
        ...(refresh && { refresh: { company: companyName, status: refresh.status, workflow_run_id: refresh.workflow_run_id } }),
      });
    },
  );

  server.registerTool(
    'request_company_refresh',
    {
      title: 'Request a newer company crawl',
      description: 'Queue one bounded PICT Live refresh, including for an indexed company. Use only when the user asks again for newer or additional reports after a stored search. For the first request, search existing records. A queued run does not guarantee new records.',
      inputSchema: {
        company: z.string().trim().min(1).max(120),
        repeated_request: z.literal(true).describe('Confirm the user asked again for newer or additional reports after the existing search.'),
      },
      annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: true },
    },
    async ({ company }) => toolResult({ company, ...await refreshCompany.request(company, true) }),
  );

  server.registerTool(
    'company_refresh_status',
    {
      title: 'Check a company refresh',
      description: 'Check the last tracked refresh for a company. Use when a user asks whether the refresh finished. After it finishes, search again for the requested evidence. This tool never starts a crawl.',
      inputSchema: { company: z.string().trim().min(1).max(120) },
      annotations: { readOnlyHint: true, openWorldHint: true },
    },
    async ({ company }) => toolResult({ company, ...await refreshCompany.getStatus(company) }),
  );

  server.registerTool(
    'get_experience',
    {
      title: 'Get interview experience',
      description: 'Retrieve full details, rounds, or questions for an individual stored report. Use its ID or source URL, directly if the user supplied one or after search_experiences.',
      inputSchema: {
        id: z.string().default(''),
        url: z.string().default(''),
        include: z.array(z.enum(['rounds', 'questions', 'tips'])).optional(),
      },
    },
    async ({ id, url, include }) => {
      if (Boolean(id) === Boolean(url)) throw new Error('Provide exactly one of id or url.');
      let sourceUrl: string | null = null;
      if (url) {
        let parsed: URL;
        try { parsed = new URL(url); } catch { throw new Error('Provide a valid PICT Live experience URL.'); }
        if (parsed.protocol !== 'https:' || !['www.pict.live', 'pict.live'].includes(parsed.hostname.toLowerCase()) || !parsed.pathname.startsWith('/single/')) {
          throw new Error('URL must be an HTTPS PICT Live /single/ experience URL.');
        }
        parsed.search = ''; parsed.hash = ''; parsed.pathname = parsed.pathname.replace(/\/+$/, '');
        sourceUrl = parsed.toString().replace(/\/$/, '');
      }
      const { data, error } = await db.rpc('get_experience', { p_id: id || null, p_source_url: sourceUrl });
      if (error) throw new Error('Experience lookup failed. Verify the ID or canonical PICT Live URL and retry.');
      if (!data) return toolResult({ found: false, message: 'No stored experience matched that identifier. Use search_experiences to discover valid IDs.' });
      const record = cleanExperience(data.data_json);
      if (include) {
        const selected: JsonObject = { found: true, id: data.id, company: data.company, source_url: data.source_url };
        for (const section of include) selected[section] = record[section];
        return toolResult(selected);
      }
      return toolResult({ found: true, experience: record });
    },
  );

  server.registerTool(
    'list_companies',
    {
      title: 'List companies',
      description: 'Use when the user asks which companies have stored reports. Returns company names and interview counts.',
      inputSchema: { min_count: z.number().int().min(1).default(1) },
    },
    async ({ min_count }) => {
      const { data, error } = await db.rpc('list_interview_companies', { min_count });
      if (error) throw new Error('Company listing failed: ' + error.message);
      return toolResult({ count: data?.length ?? 0, companies: data ?? [] });
    },
  );

  server.registerTool(
    'company_overview',
    {
      title: 'Company interview overview',
      description: 'Use when the user asks about interview trends or patterns for one company. Analyzes up to its 50 most recent stored experiences.',
      inputSchema: { company: z.string().min(1), topic: z.string().optional() },
    },
    async ({ company, topic }) => toolResult(await companyOverview(db, company.trim(), topic)),
  );

  server.registerTool(
    'compare_companies',
    {
      title: 'Compare companies',
      description: 'Use when the user asks to compare two companies’ interview experiences. Analyzes their recent stored reports.',
      inputSchema: { company_a: z.string().min(1), company_b: z.string().min(1) },
    },
    async ({ company_a, company_b }) => {
      const [a, b] = await Promise.all([
        companyOverview(db, company_a.trim()),
        companyOverview(db, company_b.trim()),
      ]);
      const left = new Set((a.top_technologies ?? []) as string[]);
      const right = new Set((b.top_technologies ?? []) as string[]);
      return toolResult({
        company_a: a,
        company_b: b,
        common_technologies: [...left].filter((value) => right.has(value)).sort(),
        unique_to_a: [...left].filter((value) => !right.has(value)).sort(),
        unique_to_b: [...right].filter((value) => !left.has(value)).sort(),
      });
    },
  );

  server.registerTool(
    'data_status',
    {
      title: 'Data status',
      description: 'Use when the user asks about overall dataset coverage or freshness. Returns the stored interview count, page statuses, and last crawl time.',
      inputSchema: {},
    },
    async () => {
      const { data, error } = await db.rpc('get_pict_data_status');
      if (error) throw new Error('Data status lookup failed: ' + error.message);
      return toolResult(data ?? {});
    },
  );

  server.registerTool(
    'prepare_for_company',
    {
      title: 'Prepare for company interview',
      description: prepToolDescription,
      inputSchema: {
        company: z.string().min(1),
        role: z.string().optional(),
        focus: z.string().optional(),
        max_experiences: z.number().int().min(1).max(8).default(5),
      },
    },
    async ({ company, role, focus, max_experiences }) =>
      toolResult(await prepareForCompany(db, company.trim(), role, focus, max_experiences)),
  );
}
