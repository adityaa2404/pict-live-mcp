import type { SupabaseClient } from '@supabase/supabase-js';

type RefreshStatus =
  | 'already_indexed'
  | 'recently_requested'
  | 'limit_reached'
  | 'invalid_company'
  | 'disabled'
  | 'queued'
  | 'unavailable';

const messages: Record<RefreshStatus, string> = {
  already_indexed: 'No records matched those filters. Try the company name with fewer filters.',
  recently_requested: 'A refresh was requested for this company within the last 24 hours. Retry the search after the ingestion run has had time to finish.',
  limit_reached: 'The hosted refresh budget is exhausted. Try again later.',
  invalid_company: 'Use a company name of up to 120 characters containing a letter or number.',
  disabled: 'Hosted refreshes are not configured.',
  queued: 'A PICT Live refresh was queued in the ingestion workflow. Retry this search after the workflow finishes, then request a preparation pack if records are available.',
  unavailable: 'The hosted ingestion workflow could not be confirmed. Check its status or try a search later.',
};

const githubBase = 'https://api.github.com/repos/adityaa2404/pict-live-mcp/actions';

function getRunId(id: unknown): number | undefined {
  return typeof id === 'number' && Number.isSafeInteger(id) && id > 0 ? id : undefined;
}

function validCompany(company: string): boolean {
  return company.length <= 120 && /[a-z0-9]/i.test(company);
}

type RefreshResult = { status: RefreshStatus; message: string; workflow_run_id?: number };

function refreshResult(status: RefreshStatus): RefreshResult {
  return { status, message: messages[status] };
}

export function createCompanyRefresh(
  db: SupabaseClient,
  userId: string,
  token: string | undefined,
  githubFetch: typeof fetch = fetch,
) {
  const credential = token?.trim();
  const headers = {
    Accept: 'application/vnd.github+json',
    Authorization: 'Bearer ' + credential,
    'X-GitHub-Api-Version': '2026-03-10',
  };

  async function request(company: string, allowIndexed = false): Promise<RefreshResult> {
    if (!credential) return refreshResult('disabled');
    if (!validCompany(company)) return refreshResult('invalid_company');

    try {
      const { data, error } = await db.rpc('reserve_company_refresh', {
        p_company: company,
        p_user_id: userId,
        p_allow_indexed: allowIndexed,
      });
      if (error) {
        console.error('Could not reserve an ingestion run:', error.code);
        return refreshResult('unavailable');
      }

      if (data === 'already_indexed' || data === 'recently_requested' || data === 'limit_reached' || data === 'invalid_company') {
        return refreshResult(data);
      }
      if (data !== 'reserved') return refreshResult('unavailable');

      const response = await githubFetch(
        githubBase + '/workflows/ingest-pict.yml/dispatches',
        {
          method: 'POST',
          headers: { ...headers, 'Content-Type': 'application/json' },
          body: JSON.stringify({ ref: 'main', inputs: { company } }),
          signal: AbortSignal.timeout(5000),
        },
      );
      if (!response.ok) {
        console.error('GitHub rejected the ingestion dispatch:', response.status);
        return refreshResult('unavailable');
      }

      const payload = response.status === 200 ? await response.json().catch(() => null) : null;
      const runId = getRunId(payload?.workflow_run_id);
      if (runId) {
        const saved = await db.rpc('record_company_refresh_run', {
          p_company: company,
          p_user_id: userId,
          p_run_id: runId,
        }).then(({ error }) => !error, () => false);
        if (!saved) console.error('Could not save the already queued ingestion run ID.');
      }
      return { ...refreshResult('queued'), ...(runId && { workflow_run_id: runId }) };
    } catch {
      // GitHub may have accepted the dispatch before the connection failed.
      // Keep the reservation so retrying cannot start a duplicate crawl.
      console.error('Could not confirm ingestion dispatch.');
    }
    return refreshResult('unavailable');
  }

  async function getStatus(company: string) {
    if (!credential) return refreshResult('disabled');
    if (!validCompany(company)) return refreshResult('invalid_company');

    try {
      const { data, error } = await db.rpc('get_company_refresh_run', { p_company: company });
      if (error) return refreshResult('unavailable');
      const runId = getRunId(data);
      if (!runId) {
        return { status: 'not_tracked', message: 'There is no trackable refresh for this company in the last 24 hours. Search the stored reports directly.' };
      }

      const response = await githubFetch(githubBase + '/runs/' + runId, {
        headers,
        signal: AbortSignal.timeout(5000),
      });
      if (!response.ok) return refreshResult('unavailable');

      const run = await response.json();
      if (run?.id !== runId || typeof run.status !== 'string') return refreshResult('unavailable');
      if (run.status !== 'completed') {
        return { status: 'pending', workflow_run_id: runId, message: 'The refresh is still queued or running.' };
      }
      return run.conclusion === 'success'
        ? { status: 'finished', workflow_run_id: runId, message: 'The refresh finished. Search again to see whether any matching or newer reports were found.' }
        : { status: 'failed', workflow_run_id: runId, message: 'The refresh did not finish successfully. Search stored reports to see any data already available.' };
    } catch {
      return refreshResult('unavailable');
    }
  }

  return { request, getStatus };
}

export type CompanyRefresh = ReturnType<typeof createCompanyRefresh>;
