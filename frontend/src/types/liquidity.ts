export type LiquidityRegime =
  | 'loose'
  | 'normal'
  | 'caution'
  | 'stress'
  | 'contextual'
  | 'unavailable';

export interface LiquiditySparkPoint {
  date: string;
  value: number;
  meta?: Record<string, number | string | null> | null;
}

export interface LiquidityThresholdBand {
  regime: string;
  label_zh: string;
  label_en?: string;
  range_text: string;
  meaning_zh: string;
  meaning_en?: string;
}

export interface LiquidityAuditComponent {
  label: string;
  label_en?: string | null;
  value_text: string;
  date?: string | null;
  note?: string | null;
  note_en?: string | null;
}

export interface LiquidityReferenceLine {
  value: number;
  label: string;
  label_en?: string;
  color: string;
}

export interface LiquidityIndicatorCard {
  id: string;
  name_zh: string;
  name_en: string;
  short_label: string;
  short_label_en?: string;
  pillar: string;
  pillar_zh: string;
  pillar_en?: string;
  is_core: boolean;
  direction: 'higher_is_worse' | 'lower_is_worse' | 'contextual';
  frequency: 'daily' | 'weekly' | 'monthly';
  unit: string;
  decimals: number;

  status: LiquidityRegime;
  status_label_zh: string;
  status_label_en?: string;
  latest_value: number | null;
  display_value: string;
  latest_date: string | null;
  is_stale: boolean;
  stale_days: number | null;

  prev_value: number | null;
  change_1p: number | null;
  change_1p_text: string | null;
  change_1m: number | null;
  change_1m_text: string | null;
  change_3m: number | null;
  percentile_1y: number | null;
  stress_score: number | null;
  min_1y: number | null;
  max_1y: number | null;
  median_1y: number | null;
  sample_count: number;

  reading_headline_zh: string;
  reading_headline_en?: string;
  reading_interpretation_zh: string;
  reading_interpretation_en?: string;
  what_it_measures_zh: string;
  what_it_measures_en?: string;
  how_to_read_zh: string;
  how_to_read_en?: string;
  caveat_zh?: string | null;
  caveat_en?: string | null;
  threshold_bands: LiquidityThresholdBand[];
  reference_lines: LiquidityReferenceLine[];

  source_name: string;
  source_series: string;
  source_url?: string | null;
  formula_text?: string | null;
  components: LiquidityAuditComponent[];
  latest_meta: Record<string, any>;
  warnings: string[];
  warnings_en?: string[];

  sparkline: LiquiditySparkPoint[];
}

export interface LiquidityPillarSummary {
  pillar: string;
  name_zh: string;
  name_en: string;
  stress_score: number | null;
  status: LiquidityRegime;
  status_label_zh: string;
  status_label_en?: string;
  valid_count: number;
  total_count: number;
  summary_zh: string;
  summary_en?: string;
}

export interface LiquidityExecutiveDiagnosis {
  composite_stress_score: number | null;
  regime: LiquidityRegime;
  regime_label_zh: string;
  regime_label_en?: string;
  headline_zh: string;
  headline_en?: string;
  narrative_zh: string;
  narrative_en?: string;
  key_signals_zh: string[];
  key_signals_en?: string[];
  watchpoints_zh: string[];
  watchpoints_en?: string[];
  core_available_count: number;
  core_total_count: number;
  total_available_count: number;
  total_indicator_count: number;
}

export interface LiquidityStructuralSnapshots {
  net_liquidity_series: Array<{
    date: string;
    net_liquidity_t: number | null;
    walcl_t: number | null;
    tga_b: number | null;
    rrp_b: number | null;
    bank_reserves_t: number | null;
  }>;
  rde_band_series: Array<{
    date: string;
    p50: number | null;
    p16: number | null;
    p84: number | null;
    p025: number | null;
    p975: number | null;
  }>;
  money_market_series: Array<{
    date: string;
    sofr_iorb: number | null;
    effr_iorb: number | null;
    srf_usage: number | null;
  }>;
  ofr_components_series: Array<{
    date: string;
    ofr_fsi: number | null;
    credit: number | null;
    equity_valuation: number | null;
    safe_assets: number | null;
    funding: number | null;
    volatility: number | null;
  }>;
  treasury_depth_series: Array<{
    date: string;
    curve_noise_bps: number | null;
    move_index: number | null;
    treasury_fails_b: number | null;
  }>;
  yield_curve_snapshots?: Array<{
    tenor: string;
    latest: number | null;
    ago_1m: number | null;
    ago_3m: number | null;
    ago_1y: number | null;
    as_of_date?: string;
  }>;
  real_rates_series?: Array<{
    date: string;
    nominal_10y: number | null;
    real_yield_10y: number | null;
    breakeven_10y: number | null;
    sofr_dispersion_bps: number | null;
  }>;
}

export interface LiquidityMetadata {
  sources: string[];
  delay_label: string;
  methodology_version: string;
  lookback_days: number;
  zero_fabrication_policy: string;
}

export interface LiquidityDashboardResponse {
  as_of_date: string | null;
  last_synced_at: string | null;
  status_message: string | null;
  status_message_en?: string | null;
  diagnosis: LiquidityExecutiveDiagnosis;
  pillars: LiquidityPillarSummary[];
  indicators: LiquidityIndicatorCard[];
  structural: LiquidityStructuralSnapshots;
  metadata: LiquidityMetadata;
}

export interface LiquidityIndicatorHistoryResponse {
  indicator: LiquidityIndicatorCard;
  history: LiquiditySparkPoint[];
  lookback_days: number;
}

export interface LiquidityRefreshStatus {
  status: 'idle' | 'running' | 'completed' | 'error';
  completed_sources: number;
  total_sources: number;
  observations_saved: number;
  warnings: string[];
  status_message: string;
  status_message_en?: string;
  started_at?: string | null;
  finished_at?: string | null;
  error?: string | null;
}
