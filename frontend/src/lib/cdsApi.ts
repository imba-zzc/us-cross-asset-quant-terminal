import {
  CdsDashboardResponse,
  CdsEntityHistoryResponse,
  CdsRefreshStatus,
} from '../types/cds';

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || '';

export async function fetchCdsDashboard(
  lookbackDays: number = 365,
  signal?: AbortSignal
): Promise<CdsDashboardResponse> {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  const res = await fetch(`${BASE_URL}/api/cds/dashboard?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch CDS dashboard: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export function getCdsExportUrl(lookbackDays: number = 365): string {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  return `${BASE_URL}/api/cds/export?${params.toString()}`;
}

export async function fetchCdsEntityHistory(
  symbol: string,
  lookbackDays: number = 365,
  signal?: AbortSignal
): Promise<CdsEntityHistoryResponse> {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  const res = await fetch(
    `${BASE_URL}/api/cds/entity/${encodeURIComponent(symbol)}/history?${params.toString()}`,
    { cache: 'no-store', signal }
  );
  if (!res.ok) {
    throw new Error(`Failed to fetch CDS history for ${symbol}: ${res.status}`);
  }
  return res.json();
}

export async function triggerCdsRefresh(
  lookbackDays: number = 365,
  forceRecompute: boolean = false
): Promise<{ status: string; message: string; progress: CdsRefreshStatus }> {
  const res = await fetch(`${BASE_URL}/api/cds/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      lookback_days: lookbackDays,
      force_recompute: forceRecompute,
    }),
  });
  if (!res.ok) {
    throw new Error(`Failed to trigger DTCC CDS sync: ${res.status}`);
  }
  return res.json();
}

export async function fetchCdsRefreshStatus(): Promise<CdsRefreshStatus> {
  const res = await fetch(`${BASE_URL}/api/cds/refresh/status`, {
    cache: 'no-store',
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch CDS sync status: ${res.status}`);
  }
  return res.json();
}
