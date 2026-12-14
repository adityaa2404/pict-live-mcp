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
  disabled: 'No stored records matched. Automatic hosted ingestion has not been configured.',
  queued: 'A PICT Live refresh was queued in the ingestion workflow. Retry this search after the workflow finishes, then request a preparation pack if records are available.',
  unavailable: 'The hosted ingestion workflow could not be confirmed. Check its status or try a search later.',
};

export function createCompanyRefresh(
  db: SupabaseClient,
  userId: string,
  token: string | undefined,
  dispatch: typeof fetch = fetch,
) {
  return async (company: string) => {
    function result(status: RefreshStatus) {
      return { status, message: messages[status] };
    }

    if (!token?.trim()) return result('disabled');
    if (company.length > 120 || !/[a-z0-9]/i.test(company)) return result('invalid_company');

    try {
      const { data, error } = await db.rpc('reserve_company_refresh', {
        p_company: company,
        p_user_id: userId,
      });
      if (error) {
        console.error('Could not reserve an ingestion run:', error.code);
        return result('unavailable');
      }

      if (data === 'already_indexed' || data === 'recently_requested' || data === 'limit_reached' || data === 'invalid_company') {
        return result(data);
      }
      if (data !== 'reserved') return result('unavailable');

      const response = await dispatch(
        'https://api.github.com/repos/adityaa2404/pict-live-mcp/actions/workflows/ingest-pict.yml/dispatches',
        {
          method: 'POST',
          headers: {
            Accept: 'application/vnd.github+json',
            Authorization: 'Bearer ' + token.trim(),
            'Content-Type': 'application/json',
            'X-GitHub-Api-Version': '2026-03-10',
          },
          body: JSON.stringify({ ref: 'main', inputs: { company } }),
          signal: AbortSignal.timeout(5000),
        },
      );
      if (response.ok) return result('queued');

      console.error('GitHub rejected the ingestion dispatch:', response.status);
    } catch {
      // GitHub may have accepted the dispatch before the connection failed.
      // Keep the reservation so retrying cannot start a duplicate crawl.
      console.error('Could not confirm ingestion dispatch.');
    }
    return result('unavailable');
  };
}

export type CompanyRefresh = ReturnType<typeof createCompanyRefresh>;
