import {
  AvailableDatesResponse,
  DashboardResponse,
  PublicConfig,
  TickerSkewRecord,
  TickerHistoryResponse,
  RefreshStatus,
} from '../types/dashboard';

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || '';

export async function fetchDashboard(
  forceMock: boolean = false,
  valuationDate?: string,
  signal?: AbortSignal
): Promise<DashboardResponse> {
  const params = new URLSearchParams();
  if (forceMock) params.append('force_mock', 'true');
  if (valuationDate) params.append('valuation_date', valuationDate);

  const url = `${BASE_URL}/api/dashboard${params.toString() ? `?${params.toString()}` : ''}`;
  const res = await fetch(url, { cache: 'no-store', signal });
  if (!res.ok) {
    throw new Error(`Failed to fetch dashboard: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export async function fetchAvailableDates(): Promise<AvailableDatesResponse> {
  const res = await fetch(`${BASE_URL}/api/dates`, { cache: 'no-store' });
  if (!res.ok) {
    throw new Error(`Failed to fetch available dates: ${res.status}`);
  }
  return res.json();
}

export function getDashboardExportUrl(
  valuationDate?: string | null,
  forceMock: boolean = false
): string {
  const params = new URLSearchParams();
  if (forceMock) params.append('force_mock', 'true');
  if (valuationDate) params.append('valuation_date', valuationDate);
  return `${BASE_URL}/api/dashboard/export${params.toString() ? `?${params.toString()}` : ''}`;
}

export async function fetchTickerDetail(
  symbol: string,
  valuationDate?: string,
  forceMock: boolean = false
): Promise<TickerSkewRecord> {
  const params = new URLSearchParams();
  if (valuationDate) params.append('valuation_date', valuationDate);
  if (forceMock) params.append('force_mock', 'true');

  const url = `${BASE_URL}/api/ticker/${encodeURIComponent(symbol)}${
    params.toString() ? `?${params.toString()}` : ''
  }`;
  const res = await fetch(url, { cache: 'no-store' });
  if (!res.ok) {
    throw new Error(`Failed to fetch ticker ${symbol}: ${res.status}`);
  }
  return res.json();
}

export async function fetchTickerHistory(
  symbol: string,
  signal?: AbortSignal,
  asOfDate?: string
): Promise<TickerHistoryResponse> {
  const url = `${BASE_URL}/api/ticker/${encodeURIComponent(symbol)}/history` + (asOfDate ? `?as_of_date=${encodeURIComponent(asOfDate)}` : '');
  const res = await fetch(url, { cache: 'no-store', signal });
  if (!res.ok) {
    throw new Error(`Failed to fetch history for ${symbol}: ${res.status}`);
  }
  return res.json();
}

export async function triggerRefresh(
  valuationDate?: string,
  forceMock: boolean = false
): Promise<{ status: string; message: string; progress: RefreshStatus }> {
  const res = await fetch(`${BASE_URL}/api/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      valuation_date: valuationDate || null,
      force_mock: forceMock,
    }),
  });
  if (!res.ok) {
    throw new Error(`Failed to trigger refresh: ${res.status}`);
  }
  return res.json();
}

export async function fetchRefreshStatus(): Promise<RefreshStatus> {
  const res = await fetch(`${BASE_URL}/api/refresh/status`, { cache: 'no-store' });
  if (!res.ok) {
    throw new Error(`Failed to fetch refresh status: ${res.status}`);
  }
  return res.json();
}

export async function fetchPublicConfig(): Promise<PublicConfig> {
  const res = await fetch(`${BASE_URL}/api/config`, { cache: 'no-store' });
  if (!res.ok) {
    throw new Error(`Failed to fetch config: ${res.status}`);
  }
  return res.json();
}
