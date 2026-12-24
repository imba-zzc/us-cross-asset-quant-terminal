export const pillarIds = ['liquidity', 'options', 'credit', 'valuation', 'positioning'] as const;
export type PillarId = typeof pillarIds[number];
export type PillarState = 'normal' | 'stressed' | 'stale' | 'insufficient_data' | 'unavailable';
export type Severity = 'critical' | 'warning' | 'info';
type Value = number | null;

interface Observation {
  date: string | null;
  coverage: number;
  state: PillarState;
}

export interface Pillar extends Observation {
  metrics: Record<string, Value>;
  indicators: (Observation & {
    metric: string;
    age_sessions?: Value;
    max_sessions?: number;
    age_days?: Value;
    max_days?: number;
    missing?: string[];
  })[];
}

export interface RadarSignal {
  id: string;
  pillar: PillarId;
  symbol: string;
  signal_type: string;
  severity: Severity;
  title_zh: string;
  title_en: string;
  metric_label: string;
  metric_value: Value;
  reference_note: string;
  as_of_date: string;
  source_label: string;
  href: string;
}

export interface Overview {
  evaluated_on: string;
  valid_pillar_count: number;
  stressed_pillars: PillarId[];
  stale_pillars: PillarId[];
  missing_pillars: PillarId[];
  overall_coverage: number;
  confidence: 'high' | 'medium' | 'low';
  regime_clock: { regime: string; label_zh: string; label_en: string; summary_zh: string; summary_en: string };
  pillars: Record<PillarId, Pillar>;
  data_freshness: Record<PillarId, Observation & { is_stale: boolean }>;
  signals: RadarSignal[];
  option_source: string;
  market_pulse: Record<string, Value>;
  market_pulse_dates: Record<string, string | null>;
  portfolio_summary: {
    position_count: number;
    priced_count: number;
    warning_count: number;
    valuation_date: string | null;
    totals: Record<string, Value>;
  };
  upcoming_catalysts: {
    event_date: string; event_type: string; title: string; title_zh: string;
    symbol: string | null; source: string; scheduled: boolean;
  }[];
}

export async function fetchOverview(days: number, pillar: string, severity: string, signal: AbortSignal): Promise<Overview> {
  const query = new URLSearchParams({ lookback_days: String(days) });
  if (pillar) query.set('pillar', pillar);
  if (severity) query.set('severity', severity);
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || ''}/api/overview/command-center?${query}`,
    { cache: 'no-store', signal });
  if (!response.ok) throw new Error(String(response.status));
  return response.json();
}
