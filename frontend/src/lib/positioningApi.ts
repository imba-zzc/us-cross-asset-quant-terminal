import {
  CftcHistoryResponse,
  CftcReportMode,
  CtaHistoryResponse,
  PositioningDashboardResponse,
  PositioningRefreshStatus,
} from '../types/positioning';

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || '';

export async function fetchPositioningDashboard(
  lookbackDays: number = 730,
  reportMode: CftcReportMode = 'futures_only',
  signal?: AbortSignal
): Promise<PositioningDashboardResponse> {
  const params = new URLSearchParams({
    lookback_days: String(lookbackDays),
    report_mode: reportMode,
  });
  const res = await fetch(`${BASE_URL}/api/positioning/dashboard?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch positioning dashboard: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export async function fetchCtaHistory(
  symbol: string,
  lookbackDays: number = 730,
  reportMode: CftcReportMode = 'futures_only',
  signal?: AbortSignal
): Promise<CtaHistoryResponse> {
  const params = new URLSearchParams({
    lookback_days: String(lookbackDays),
    report_mode: reportMode,
  });
  const res = await fetch(
    `${BASE_URL}/api/positioning/cta/${encodeURIComponent(symbol)}/history?${params.toString()}`,
    { cache: 'no-store', signal }
  );
  if (!res.ok) {
    throw new Error(`Failed to fetch CTA history for ${symbol}: ${res.status}`);
  }
  return res.json();
}

export async function fetchCftcHistory(
  symbol: string,
  lookbackDays: number = 1095,
  reportMode: CftcReportMode = 'futures_only',
  signal?: AbortSignal
): Promise<CftcHistoryResponse> {
  const params = new URLSearchParams({
    lookback_days: String(lookbackDays),
    report_mode: reportMode,
  });
  const res = await fetch(
    `${BASE_URL}/api/positioning/cftc/${encodeURIComponent(symbol)}/history?${params.toString()}`,
    { cache: 'no-store', signal }
  );
  if (!res.ok) {
    throw new Error(`Failed to fetch CFTC history for ${symbol}: ${res.status}`);
  }
  return res.json();
}

export async function triggerPositioningRefresh(
  options: { years?: number; forceRefresh?: boolean; ctaOnly?: boolean } = {}
): Promise<{ status: string; message: string; progress: PositioningRefreshStatus }> {
  const res = await fetch(`${BASE_URL}/api/positioning/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      years: options.years ?? 5,
      force_refresh: options.forceRefresh ?? true,
      cta_only: options.ctaOnly ?? false,
    }),
  });
  if (!res.ok) {
    throw new Error(`Failed to trigger positioning sync: ${res.status}`);
  }
  return res.json();
}

export async function fetchPositioningRefreshStatus(): Promise<PositioningRefreshStatus> {
  const res = await fetch(`${BASE_URL}/api/positioning/refresh/status`, {
    cache: 'no-store',
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch positioning sync status: ${res.status}`);
  }
  return res.json();
}

export function getPositioningExportUrl(
  scope: 'all' | 'cta' | 'cftc' = 'all',
  reportMode: CftcReportMode = 'futures_only',
  lookbackDays: number = 730
): string {
  const params = new URLSearchParams({
    scope,
    report_mode: reportMode,
    lookback_days: String(lookbackDays),
  });
  return `${BASE_URL}/api/positioning/export?${params.toString()}`;
}
