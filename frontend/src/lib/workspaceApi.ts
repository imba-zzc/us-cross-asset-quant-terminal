import {
  AlertHistoryItem,
  AlertRule,
  CalendarEventItem,
  PortfolioRiskResponse,
  StrategyEvalResponse,
  StrategyFailure,
} from '../types/analytics';
import { WatchlistGroup } from '../components/FilterBar';

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || '';

// --- SQLite Watchlists ---
export async function fetchWatchlistGroups(): Promise<WatchlistGroup[]> {
  const res = await fetch(`${BASE_URL}/api/watchlists`, { cache: 'no-store' });
  if (!res.ok) throw new Error(`Failed to fetch watchlists: ${res.status}`);
  const data = await res.json();
  // Let the caller use its offline copy without migrating over corrupt server state.
  if (data.groups?.some((group: WatchlistGroup) => !Array.isArray(group.symbols))) {
    throw new Error('unreadable_watchlist');
  }
  return data.groups || [];
}

export async function saveWatchlistGroupsApi(groups: WatchlistGroup[]): Promise<WatchlistGroup[]> {
  const res = await fetch(`${BASE_URL}/api/watchlists`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ groups }),
  });
  if (!res.ok) throw new Error(`Failed to save watchlists: ${res.status}`);
  const data = await res.json();
  return data.groups || [];
}

// --- Custom Alert Rules & History ---
export async function fetchAlertRules(): Promise<AlertRule[]> {
  const res = await fetch(`${BASE_URL}/api/alerts/rules`, { cache: 'no-store' });
  if (!res.ok) throw new Error(`Failed to fetch alert rules: ${res.status}`);
  const data = await res.json();
  return data.items || [];
}

export async function createAlertRuleApi(payload: {
  name: string;
  scope: 'universe' | 'watchlist' | 'symbol' | 'cds' | 'liquidity';
  target?: string | null;
  metric: string;
  operator: '>=' | '>' | '<=' | '<';
  threshold: number;
  secondary_metric?: string | null;
  secondary_operator?: '>=' | '>' | '<=' | '<' | null;
  secondary_threshold?: number | null;
  severity?: 'info' | 'warning' | 'critical';
}): Promise<AlertRule> {
  const res = await fetch(`${BASE_URL}/api/alerts/rules`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to create alert rule: ${res.status}`);
  return res.json();
}

export async function toggleAlertRuleApi(id: number, enabled: boolean): Promise<AlertRule> {
  const res = await fetch(`${BASE_URL}/api/alerts/rules/${id}/toggle`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  });
  if (!res.ok) throw new Error(`Failed to toggle alert rule: ${res.status}`);
  return res.json();
}

export async function deleteAlertRuleApi(id: number): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/alerts/rules/${id}`, { method: 'DELETE' });
  if (!res.ok) throw new Error(`Failed to delete alert rule: ${res.status}`);
}

export async function evaluateAlertRulesApi(persist: boolean = true): Promise<{ count: number; hits: AlertHistoryItem[] }> {
  const res = await fetch(`${BASE_URL}/api/alerts/evaluate?persist=${persist ? 'true' : 'false'}`, {
    method: 'POST',
  });
  if (!res.ok) throw new Error(`Failed to evaluate rules: ${res.status}`);
  return res.json();
}

export async function fetchAlertHistory(limit: number = 50): Promise<AlertHistoryItem[]> {
  const res = await fetch(`${BASE_URL}/api/alerts/history?limit=${limit}`, { cache: 'no-store' });
  if (!res.ok) throw new Error(`Failed to fetch alert history: ${res.status}`);
  const data = await res.json();
  return data.items || [];
}

// --- Portfolio Risk & Tail Hedge ---
export async function fetchPortfolioRisk(hedgeBenchmark: 'SPY' | 'QQQ' = 'SPY', strict?: boolean): Promise<PortfolioRiskResponse> {
  const res = await fetch(`${BASE_URL}/api/portfolio/risk?hedge_benchmark=${hedgeBenchmark}${strict == null ? '' : '&strict='+strict}`, {
    cache: 'no-store',
  });
  if (!res.ok) throw new Error(`Failed to fetch portfolio risk: ${res.status}`);
  return res.json();
}

export async function createPortfolioPositionApi(payload: {
  symbol: string;
  asset_type: 'stock' | 'option';
  option_type?: 'call' | 'put';
  strike?: number;
  expiration?: string;
  quantity: number;
  avg_cost?: number;
  notes?: string;
}): Promise<any> {
  const res = await fetch(`${BASE_URL}/api/portfolio/positions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`Failed to add position: ${res.status} ${err}`);
  }
  return res.json();
}

export async function deletePortfolioPositionApi(id: number): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/portfolio/positions/${id}`, { method: 'DELETE' });
  if (!res.ok) throw new Error(`Failed to remove position: ${res.status}`);
}

// --- Macro & Earnings Calendar ---
export async function fetchCalendarEvents(
  daysAhead: number = 60,
  daysBack: number = 7,
  eventType?: string
): Promise<{ as_of_date: string; items: CalendarEventItem[]; macro_count: number; earnings_count: number }> {
  const params = new URLSearchParams({
    days_ahead: String(daysAhead),
    days_back: String(daysBack),
  });
  if (eventType && eventType !== 'all') params.append('event_type', eventType);
  const res = await fetch(`${BASE_URL}/api/calendar?${params.toString()}`, { cache: 'no-store' });
  if (!res.ok) throw new Error(`Failed to fetch calendar: ${res.status}`);
  return res.json();
}

export async function createCalendarEventApi(payload: {
  event_date: string;
  event_type: string;
  symbol?: string;
  title: string;
  title_zh?: string;
  timing?: string;
  importance?: 'high' | 'medium';
}): Promise<CalendarEventItem> {
  const res = await fetch(`${BASE_URL}/api/calendar/events`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to add calendar event: ${res.status}`);
  return res.json();
}

export async function deleteCalendarEventApi(id: number): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/calendar/events/${id}`, { method: 'DELETE' });
  if (!res.ok) throw new Error(`Failed to delete calendar event: ${res.status}`);
}

export interface EarningsRefreshStatus {
  status: 'idle' | 'running' | 'completed' | 'error';
  started_at?: string;
  finished_at?: string;
  synced_earnings_count?: number | null;
  warnings?: string[];
}

export async function fetchEarningsRefreshStatus(): Promise<EarningsRefreshStatus> {
  const res = await fetch(`${BASE_URL}/api/calendar/sync-earnings/status`, { cache: 'no-store' });
  if (!res.ok) throw new Error(`Failed to check earnings sync: ${res.status}`);
  return res.json();
}

export async function syncUpcomingEarningsApi(daysAhead: number = 45): Promise<{
  synced_earnings_count: number | null;
  days_scanned: number | null;
  warnings: string[];
}> {
  const res = await fetch(`${BASE_URL}/api/calendar/sync-earnings?days_ahead=${daysAhead}`, {
    method: 'POST',
  });
  if (!res.ok) throw new Error(`Failed to sync earnings: ${res.status}`);
  return res.json();
}

// --- Strategy Sandbox, Multi-Tenor Term Structure, Universe Management & Targeted Backfill ---
export class StrategyError extends Error {
  constructor(public detail: StrategyFailure) {
    super(detail.message || detail.code);
  }
}

export async function evaluateOptionStrategyApi(
  symbol: string,
  payload: {
    template_id?: string;
    legs?: Array<{ option_type: 'put' | 'call'; strike: number; quantity: number;
      dte: number; iv: number; entry_price?: number | null; label?: string }>;
    days_elapsed?: number;
    valuation_date?: string;
    force_mock?: boolean;
  }
): Promise<StrategyEvalResponse> {
  const res = await fetch(`${BASE_URL}/api/ticker/${encodeURIComponent(symbol)}/strategy/evaluate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({}));
    if (typeof detail?.code === 'string') throw new StrategyError(detail);
    throw new StrategyError({
      code: res.status === 404 ? 'missing_snapshot' : 'evaluation_failed',
      message: typeof detail === 'string' ? detail : detail?.[0]?.msg,
    });
  }
  return res.json();
}

export async function fetchMultiTenorTermStructure(
  symbol: string,
  valuationDate?: string,
  forceMock: boolean = false
): Promise<{
  symbol: string;
  valuation_date: string;
  spot?: number;
  points: Array<{
    bucket: string;
    expiration: string;
    dte: number;
    atm_iv_pct: number;
    forward_vol_pct?: number | null;
    is_calendar_arb?: boolean;
    contracts_solved: number;
  }>;
  source?: string;
  warnings?: string[];
  error?: string;
}> {
  const params = new URLSearchParams();
  if (valuationDate) params.append('valuation_date', valuationDate);
  if (forceMock) params.append('force_mock', 'true');
  const res = await fetch(
    `${BASE_URL}/api/ticker/${encodeURIComponent(symbol)}/term-structure${params.toString() ? `?${params}` : ''}`,
    { cache: 'no-store' }
  );
  if (!res.ok) throw new Error(`Failed to fetch term structure: ${res.status}`);
  return res.json();
}

export async function removeTickerFromUniverseApi(symbol: string): Promise<{ removed: string; universe_size: number }> {
  const res = await fetch(`${BASE_URL}/api/ticker/universe/${encodeURIComponent(symbol)}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error(`Failed to remove ${symbol}: ${res.status}`);
  return res.json();
}

export async function updateTickerSectorApi(symbol: string, sector: string): Promise<any> {
  const res = await fetch(`${BASE_URL}/api/ticker/universe/${encodeURIComponent(symbol)}/sector`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sector }),
  });
  if (!res.ok) throw new Error(`Failed to update sector: ${res.status}`);
  return res.json();
}

export async function triggerSymbolBackfillApi(symbol: string, days: number = 180): Promise<any> {
  const res = await fetch(`${BASE_URL}/api/ticker/backfill/${encodeURIComponent(symbol)}?days=${days}`, {
    method: 'POST',
  });
  if (!res.ok) throw new Error(`Failed to trigger backfill: ${res.status}`);
  return res.json();
}

export async function fetchSymbolBackfillStatus(symbol?: string): Promise<any> {
  const qs = symbol ? `?symbol=${encodeURIComponent(symbol)}` : '';
  const res = await fetch(`${BASE_URL}/api/ticker/backfill/status${qs}`, { cache: 'no-store' });
  if (!res.ok) throw new Error(`Failed to fetch backfill status: ${res.status}`);
  return res.json();
}
