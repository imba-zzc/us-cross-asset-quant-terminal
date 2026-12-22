import {
  ValuationBasis,
  ValuationConstituentsResponse,
  ValuationDashboardResponse,
  ValuationIndexId,
  ValuationRefreshStatus,
} from '../types/valuation';

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || '';

export async function fetchValuationDashboard(
  years: number = 5,
  basis: ValuationBasis = 'ex_financials',
  signal?: AbortSignal,
  mode: 'point_in_time'|'restated' = 'point_in_time'
): Promise<ValuationDashboardResponse> {
  const params = new URLSearchParams({
    years: String(years), mode,
    basis,
  });
  const res = await fetch(`${BASE_URL}/api/valuation/dashboard?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch index valuation dashboard: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export async function fetchIndexConstituents(
  indexId: ValuationIndexId,
  signal?: AbortSignal
): Promise<ValuationConstituentsResponse> {
  const res = await fetch(
    `${BASE_URL}/api/valuation/index/${encodeURIComponent(indexId)}/constituents`,
    { cache: 'no-store', signal }
  );
  if (!res.ok) {
    throw new Error(`Failed to fetch ${indexId} constituents: ${res.status}`);
  }
  return res.json();
}

export async function triggerValuationRefresh(
  options: {
    forceSec?: boolean;
    forcePrices?: boolean;
    forceHoldings?: boolean;
    years?: number;
  } = {}
): Promise<{ status: string; message: string; progress: ValuationRefreshStatus }> {
  const res = await fetch(`${BASE_URL}/api/valuation/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      force_sec: options.forceSec ?? false,
      force_prices: options.forcePrices ?? true,
      force_holdings: options.forceHoldings ?? false,
      years: options.years ?? 10,
    }),
  });
  if (!res.ok) {
    throw new Error(`Failed to trigger valuation sync: ${res.status}`);
  }
  return res.json();
}

export async function fetchValuationRefreshStatus(): Promise<ValuationRefreshStatus> {
  const res = await fetch(`${BASE_URL}/api/valuation/refresh/status`, {
    cache: 'no-store',
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch valuation sync status: ${res.status}`);
  }
  return res.json();
}

export function getValuationExportUrl(
  years: number = 5,
  basis: ValuationBasis = 'ex_financials',
  indexId: string = 'ALL',
  mode = 'point_in_time'
): string {
  const params = new URLSearchParams({
    years: String(years), mode,
    basis,
    index_id: indexId,
  });
  return `${BASE_URL}/api/valuation/export?${params.toString()}`;
}
