import {
  BacktestResponse,
  BreadthResponse,
  CrossAssetResponse,
  CustomBacktestResponse,
  DailyBriefResponse,
  DataHealthResponse,
  DispersionResponse,
  EventAnnotation,
  PeerCompareResponse,
  TrajectoryResponse,
  TriPillarResponse,
} from '../types/analytics';
import { PublicConfig, TickerSkewRecord } from '../types/dashboard';

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || '';

export async function fetchCrossAsset(
  lookbackDays: number = 180,
  symbol?: string,
  signal?: AbortSignal
): Promise<CrossAssetResponse> {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  if (symbol) params.append('symbol', symbol);
  const res = await fetch(`${BASE_URL}/api/analytics/cross-asset?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch cross-asset analytics: ${res.status}`);
  return res.json();
}

export async function fetchMatrixTrajectories(
  asOfDate?: string,
  days: number = 20,
  signal?: AbortSignal
): Promise<TrajectoryResponse> {
  const params = new URLSearchParams({ days: String(days) });
  if (asOfDate) params.append('as_of_date', asOfDate);
  const res = await fetch(`${BASE_URL}/api/analytics/trajectories?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch trajectories: ${res.status}`);
  return res.json();
}

export async function fetchMarketBreadth(
  lookbackDays: number = 365,
  signal?: AbortSignal
): Promise<BreadthResponse> {
  const params = new URLSearchParams({ lookback_days: String(lookbackDays) });
  const res = await fetch(`${BASE_URL}/api/analytics/breadth?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch market breadth: ${res.status}`);
  return res.json();
}

export async function fetchPeerComparison(
  symbols: string[],
  lookbackDays: number = 180,
  signal?: AbortSignal
): Promise<PeerCompareResponse> {
  const params = new URLSearchParams({
    symbols: symbols.join(','),
    lookback_days: String(lookbackDays),
  });
  const res = await fetch(`${BASE_URL}/api/analytics/compare?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch peer comparison: ${res.status}`);
  return res.json();
}

export async function fetchRegimeBacktest(
  symbol: string = 'ALL',
  horizons: number[] = [5, 10, 20],
  lookbackDays: number = 0,
  signal?: AbortSignal,
  options?: { asOfDate?: string; cooldownDays?: number; transitionsOnly?: boolean; liquidityFilter?: string }
): Promise<BacktestResponse> {
  const params = new URLSearchParams({
    symbol,
    horizons: horizons.join(','),
    lookback_days: String(lookbackDays),
  });
  if (options?.asOfDate) params.append('as_of_date', options.asOfDate);
  if (options?.cooldownDays) params.append('cooldown_days', String(options.cooldownDays));
  if (options?.transitionsOnly) params.append('transitions_only', 'true');
  if (options?.liquidityFilter && options.liquidityFilter !== 'all') {
    params.append('liquidity_filter', options.liquidityFilter);
  }
  const res = await fetch(`${BASE_URL}/api/analytics/backtest?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch regime backtest: ${res.status}`);
  return res.json();
}

export async function fetchCustomSignalBacktest(paramsObj: {
  symbol?: string;
  horizon?: number;
  direction?: 'long' | 'short';
  min_skew_score?: number;
  max_skew_score?: number;
  min_iv_rank?: number;
  max_iv_rank?: number;
  min_vrp?: number;
  max_vrp?: number;
  min_term_slope?: number;
  max_term_slope?: number;
  cooldown_days?: number;
  liquidity_filter?: string;
  lookback_days?: number;
}): Promise<CustomBacktestResponse> {
  const params = new URLSearchParams();
  Object.entries(paramsObj).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v) !== '') {
      params.append(k, String(v));
    }
  });
  const res = await fetch(`${BASE_URL}/api/analytics/backtest/custom?${params.toString()}`, {
    cache: 'no-store',
  });
  if (!res.ok) throw new Error(`Failed to run custom signal backtest: ${res.status}`);
  return res.json();
}

export async function fetchTriPillarOverview(
  lookbackDays: number = 365,
  signal?: AbortSignal
): Promise<TriPillarResponse> {
  const res = await fetch(`${BASE_URL}/api/analytics/tri-pillar?lookback_days=${lookbackDays}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch tri-pillar overview: ${res.status}`);
  return res.json();
}

export async function fetchDispersionAnalytics(
  lookbackDays: number = 180,
  signal?: AbortSignal
): Promise<DispersionResponse> {
  const res = await fetch(`${BASE_URL}/api/analytics/dispersion?lookback_days=${lookbackDays}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch dispersion analytics: ${res.status}`);
  return res.json();
}

export function getQuantTearsheetUrl(format: 'markdown' | 'html', lang: 'zh' | 'en'): string {
  return `${BASE_URL}/api/reports/tearsheet?format=${format}&lang=${lang}`;
}

export async function generateGroundedAiSummary(lang: 'zh' | 'en'): Promise<{
  mode: string;
  model: string;
  llm_configured: boolean;
  content: string;
  note?: string | null;
  valuation_date?: string | null;
}> {
  const res = await fetch(`${BASE_URL}/api/reports/ai-summary?lang=${lang}`, { method: 'POST' });
  if (!res.ok) throw new Error(`Failed to generate summary: ${res.status}`);
  return res.json();
}

export async function fetchDataHealth(signal?: AbortSignal): Promise<DataHealthResponse> {
  const res = await fetch(`${BASE_URL}/api/analytics/data-health`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch data health: ${res.status}`);
  return res.json();
}

export async function fetchAnnotations(
  scope?: string,
  includeGlobal: boolean = true,
  signal?: AbortSignal
): Promise<EventAnnotation[]> {
  const params = new URLSearchParams({ include_global: String(includeGlobal) });
  if (scope) params.append('scope', scope);
  const res = await fetch(`${BASE_URL}/api/annotations?${params.toString()}`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch annotations: ${res.status}`);
  const data = await res.json();
  return data.items || [];
}

export async function createAnnotation(payload: {
  event_date: string;
  scope: string;
  label: string;
  category?: string;
  color?: string;
  notes?: string;
}): Promise<EventAnnotation> {
  const res = await fetch(`${BASE_URL}/api/annotations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`Failed to create annotation: ${res.status} ${txt}`);
  }
  return res.json();
}

export async function deleteAnnotation(id: number): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/annotations/${id}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error(`Failed to delete annotation: ${res.status}`);
}

export async function analyzeCustomTicker(payload: {
  symbol: string;
  valuation_date?: string;
  add_to_universe?: boolean;
  sector?: string;
  force_mock?: boolean;
}): Promise<{ record: TickerSkewRecord; added_to_universe: boolean; universe_size: number }> {
  const res = await fetch(`${BASE_URL}/api/ticker/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let msg = `Failed to analyze ticker (${res.status})`;
    try {
      const errJson = await res.json();
      if (errJson?.detail) msg = errJson.detail;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json();
}

export async function updateRuntimeConfig(payload: {
  skew_score_method?: '52w_rank' | 'cross_sectional_percentile';
  score_low_max?: number;
  score_high_min?: number;
  iv_rank_low_max?: number;
  iv_rank_high_min?: number;
  alert_skew_high?: number;
  alert_skew_low?: number;
  alert_iv_high?: number;
  alert_cds_widening_bps?: number;
  alert_liquidity_stress?: number;
  alert_sofr_iorb_bps?: number;
  alert_srf_billions?: number;
  notification_webhook_url?: string;
  clear_webhook_url?: boolean;
  notification_webhook_format?: 'auto' | 'discord' | 'slack' | 'feishu' | 'dingtalk' | 'generic';
  notification_desktop_enabled?: boolean;
  notification_on_auto_sync?: boolean;
}): Promise<{ updated: boolean; config: PublicConfig }> {
  const res = await fetch(`${BASE_URL}/api/config/runtime`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(`Failed to update runtime settings: ${res.status}`);
  }
  return res.json();
}

export async function fetchDailyBrief(signal?: AbortSignal): Promise<DailyBriefResponse> {
  const res = await fetch(`${BASE_URL}/api/notifications/brief`, {
    cache: 'no-store',
    signal,
  });
  if (!res.ok) throw new Error(`Failed to fetch daily brief: ${res.status}`);
  return res.json();
}

export async function sendTestNotification(payload?: {
  channel?: 'webhook' | 'desktop' | 'all' | 'dispatch';
  webhook_url?: string;
  webhook_format?: string;
}): Promise<{ brief: DailyBriefResponse; deliveries: Array<{ sent: boolean; channel: string; detail: string }> }> {
  const res = await fetch(`${BASE_URL}/api/notifications/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload || { channel: 'all' }),
  });
  if (!res.ok) throw new Error(`Failed to send test notification: ${res.status}`);
  return res.json();
}
