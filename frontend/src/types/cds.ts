export type CdsCategory = 'big_tech' | 'neocloud' | 'benchmark';

export interface CdsSampleTrade {
  dissemination_id?: string | null;
  execution_timestamp?: string | null;
  maturity_date?: string | null;
  tenor_years?: number | null;
  notional_display?: string | null;
  coupon_bps?: number | null;
  upfront_amount?: number | null;
  upfront_pct?: number | null;
  reported_spread_bps?: number | null;
  derived_par_spread_bps?: number | null;
  method: string;
  platform?: string | null;
  cleared?: string | null;
}

export interface CdsDailyObservation {
  mode: 'causal';
  method_version: 'cds-v2';
  confidence: string;
  direct_anchor_bps: number|null;
  anchor_date: string|null;
  anchor_age_days: number|null;
  anchor_bps: number|null;
  directions: Array<{id:string|null; reason:string; positive_bps:number|null; negative_bps:number|null; chosen_bps:number|null}>;
  symbol: string;
  entity_name: string;
  category: CdsCategory;
  trade_date: string;

  par_spread_bps?: number | null;
  spread_min_bps?: number | null;
  spread_max_bps?: number | null;
  upfront_pct?: number | null;
  standard_coupon_bps?: number | null;
  implied_pd_5y_pct?: number | null;

  tenor_label: string;
  maturity_date?: string | null;
  tenor_years?: number | null;

  spread_1y_bps?: number | null;
  spread_3y_bps?: number | null;
  spread_10y_bps?: number | null;
  slope_1s5s_bps?: number | null;
  slope_5s10s_bps?: number | null;

  trade_count: number;
  direct_spread_count: number;
  upfront_implied_count: number;

  pricing_method: string;
  risk_free_rate?: number | null;
  rate_source?: string | null;
  recovery_rate: number;

  red_code?: string | null;
  data_source: string;
  status: string;
  warnings: string[];
  sample_trades: CdsSampleTrade[];
}

export interface CdsSparkPoint {
  trade_date: string;
  par_spread_bps: number;
}

export interface CdsEntityOverview {
  symbol: string;
  name: string;
  category: CdsCategory;
  subsector: string;
  red_code?: string | null;
  color: string;
  standard_coupon_bps: number;

  latest_date?: string | null;
  par_spread_bps?: number | null;
  upfront_pct?: number | null;
  implied_pd_5y_pct?: number | null;
  tenor_label: string;
  maturity_date?: string | null;

  change_1d_bps?: number | null;
  change_5d_bps?: number | null;
  change_30d_bps?: number | null;
  period_low_bps?: number | null;
  period_high_bps?: number | null;

  // Multi-tenor credit curve
  spread_1y_bps?: number | null;
  spread_3y_bps?: number | null;
  spread_10y_bps?: number | null;
  slope_1s5s_bps?: number | null;
  slope_5s10s_bps?: number | null;
  is_curve_inverted?: boolean;

  // Excess spread vs CDX benchmark basis
  spread_vs_ig_bps?: number | null;
  spread_vs_hy_bps?: number | null;

  // Cross-asset Options linkage
  options_symbol?: string | null;
  options_iv_rank?: number | null;
  options_skew_score?: number | null;
  options_raw_skew_vol?: number | null;
  options_atm_iv?: number | null;

  // Forward Hazard Rate Curve & Merton Structural Fair-Value CDS
  forward_hazard_curve?: {
    points: Array<{
      tenor_years: number;
      tenor_label: string;
      par_spread_bps: number;
      avg_hazard_bps: number;
      cumulative_pd_pct: number;
    }>;
    segments: Array<{
      segment: string;
      start_year: number;
      end_year: number;
      forward_hazard_bps: number;
      forward_spread_bps: number;
      conditional_pd_pct: number | null;
      is_inverted: boolean;
    }>;
    has_negative_forward_hazard: boolean;
    recovery_rate: number;
  } | null;
  merton_fair_cds_bps?: number | null;
  merton_residual_bps?: number | null;
  merton_implied_leverage?: number | null;

  active_days_count: number;
  total_trades_count: number;
  latest_trade_count: number;
  pricing_method: string;
  data_source: string;
  status: 'active' | 'sparse' | 'unavailable';
  is_stale?: boolean;
  stale_days?: number | null;
  coverage_note?: string | null;
  sparkline: CdsSparkPoint[];
}

export interface CdsDashboardSummary {
  big_tech_median_bps?: number | null;
  big_tech_active_count: number;
  big_tech_total_count: number;

  neocloud_leader_symbol?: string | null;
  neocloud_leader_bps?: number | null;
  neocloud_active_count: number;
  neocloud_total_count: number;

  widest_mover_symbol?: string | null;
  widest_mover_30d_bps?: number | null;

  cdx_ig_bps?: number | null;
  cdx_hy_bps?: number | null;
  total_trade_prints: number;
}

export interface CdsMetadata {
  mode: 'causal';
  method_version: 'cds-v2';
  anchor_max_age_days: number | null;
  primary_source: string;
  benchmark_source: string;
  rate_source: string;
  pricing_model: string;
  feed_type: string;
  delay_label: string;
  recovery_rate: number;
}

export interface CdsSeriesPoint {
  date: string;
  [symbol: string]: string | number | null | undefined;
}

export interface CdsDashboardResponse {
  metadata: CdsMetadata;
  as_of_date?: string | null;
  date_range_start?: string | null;
  date_range_end?: string | null;
  lookback_days: number;
  summary: CdsDashboardSummary;
  entities: CdsEntityOverview[];
  series: CdsSeriesPoint[];
  basis_series?: CdsSeriesPoint[];
  status_message?: string | null;
}

export interface CdsEntityHistoryResponse {
  entity: CdsEntityOverview;
  history: CdsDailyObservation[];
  message?: string | null;
}

export interface CdsRefreshStatus {
  status: 'idle' | 'running' | 'completed' | 'error';
  completed_days: number;
  total_days: number;
  observations_saved: number;
  trade_prints_processed: number;
  status_message: string;
  started_at?: string | null;
  finished_at?: string | null;
  error?: string | null;
}
