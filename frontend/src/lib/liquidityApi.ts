import {
  LiquidityDashboardResponse,
  LiquidityIndicatorHistoryResponse,
  LiquidityRefreshStatus,
} from '../types/liquidity';

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || '';

export async function fetchLiquidityDashboard(
  lookbackDays: number = 365,
  signal?: AbortSignal
): Promise<LiquidityDashboardResponse> {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  const res = await fetch(`${BASE_URL}/api/liquidity/dashboard?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch liquidity dashboard: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export async function fetchLiquidityIndicatorHistory(
  indicatorId: string,
  lookbackDays: number = 730,
  signal?: AbortSignal
): Promise<LiquidityIndicatorHistoryResponse> {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  const res = await fetch(
    `${BASE_URL}/api/liquidity/indicator/${encodeURIComponent(indicatorId)}/history?${params.toString()}`,
    { cache: 'no-store', signal }
  );
  if (!res.ok) {
    throw new Error(`Failed to fetch liquidity history for ${indicatorId}: ${res.status}`);
  }
  return res.json();
}

export async function triggerLiquidityRefresh(
  lookbackDays: number = 1825,
  forceRefresh: boolean = true
): Promise<{ status: string; message: string; progress: LiquidityRefreshStatus }> {
  const res = await fetch(`${BASE_URL}/api/liquidity/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      lookback_days: lookbackDays,
      force_refresh: forceRefresh,
    }),
  });
  if (!res.ok) {
    throw new Error(`Failed to trigger market liquidity sync: ${res.status}`);
  }
  return res.json();
}

export async function fetchLiquidityRefreshStatus(): Promise<LiquidityRefreshStatus> {
  const res = await fetch(`${BASE_URL}/api/liquidity/refresh/status`, {
    cache: 'no-store',
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch liquidity sync status: ${res.status}`);
  }
  return res.json();
}

export function getLiquidityExportUrl(lookbackDays: number = 365): string {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  return `${BASE_URL}/api/liquidity/export?${params.toString()}`;
}
