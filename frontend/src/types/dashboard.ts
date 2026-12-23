export interface ProviderMetadata {
  name: string;
  plan: string;
  feed: string;
  delay: string;
  realtime: boolean;
  iv_source: string;
}

export interface BsmGreeksSet {
  price: number;
  delta: number;
  gamma: number;
  vega: number;
  theta: number;
  vanna: number;
  volga: number;
  method: string;
}

export interface ContractDetail {
  strike: number;
  option_type: 'call' | 'put';
  bid: number;
  ask: number;
  mid: number;
  iv: number;
  delta: number;
}

export interface SmilePoint {
  strike: number;
  moneyness_pct: number;
  delta: number;
  iv: number;
  option_type: 'call' | 'put';
  bid?: number | null;
  ask?: number | null;
  bucket?: string | null;
}

export type TermMethod = 'single_expiry' | 'constant_maturity_total_variance';
export interface TermInput {
  expiration: string;
  dte: number;
  weight: number;
  implied_forward: number | null;
  implied_carry: number | null;
  risk_free_rate: number | null;
  atm_iv: number | null;
  put_25d_iv: number | null;
  call_25d_iv: number | null;
  put_contract_details: OptionContractSummary | null;
  call_contract_details: OptionContractSummary | null;
  status: string;
}

export interface OptionContractSummary {
  term_method?: TermMethod;
  term_inputs?: TermInput[];
  target_delta: number;
  effective_delta?: number | null;
  iv?: number | null;
  selection_method: 'interpolated' | 'nearest' | 'total_variance' | 'none';
  source_contracts: ContractDetail[];
}

export interface TickerSkewRecord {
  term_method?: TermMethod;
  term_inputs?: TermInput[];
  symbol: string;
  valuation_date: string;
  underlying_price?: number | null;
  underlying_price_source?: string | null;
  expiration?: string | null;
  dte?: number | null;
  risk_free_rate?: number | null;
  rate_source?: string | null;
  implied_forward?: number | null;
  implied_carry?: number | null;
  put_25d_iv?: number | null;
  put_25d_delta?: number | null;
  call_25d_iv?: number | null;
  call_25d_delta?: number | null;
  atm_iv?: number | null;
  atm_method?: string | null;
  raw_put_skew?: number | null;
  raw_put_skew_vol_points?: number | null;
  skew_score?: number | null;
  skew_score_method?: '52w_rank' | 'cross_sectional_percentile';
  cross_sectional_percentile?: number | null;
  skew_rank_52w?: number | null;
  skew_range_source?: string | null;
  historical_percentile_1y?: number | null;
  skew_52w_low?: number | null;
  skew_52w_high?: number | null;
  classification: 'high' | 'balanced' | 'low' | 'unavailable';

  // IV Rank metrics
  iv_rank?: number | null;
  iv_classification?: 'high' | 'neutral' | 'low' | 'unavailable';
  iv_52w_low?: number | null;
  iv_52w_high?: number | null;

  // Volatility Term Structure (30D vs 90D ATM IV)
  iv_90d?: number | null;
  term_slope_30_90?: number | null;
  term_expiration?: string | null;
  term_dte?: number | null;

  // Enriched Volatility, Curvature, Implied Move & Volume Analytics
  hv20?: number | null;
  hv30?: number | null;
  vrp_vol_points?: number | null;
  iv_rv_ratio?: number | null;
  butterfly_25d_vol_points?: number | null;
  normalized_skew?: number | null;
  implied_move_pct?: number | null;
  implied_move_usd?: number | null;
  put_volume?: number | null;
  call_volume?: number | null;
  put_call_volume_ratio?: number | null;
  volume_spike_ratio?: number | null;
  smile_points?: SmilePoint[];
  smile_source?: string | null;

  // Dynamic 1D / 5D Movers & Regime Shift Tracking
  skew_score_chg_1d?: number | null;
  skew_score_chg_5d?: number | null;
  iv_rank_chg_1d?: number | null;
  iv_rank_chg_5d?: number | null;
  raw_skew_chg_1d?: number | null;
  term_slope_chg_1d?: number | null;
  regime_key?: string | null;
  prev_regime_key?: string | null;
  regime_shifted?: boolean;

  // Cross-Asset 5Y CDS Linkage
  cds_symbol?: string | null;
  cds_5y_bps?: number | null;
  cds_change_5d_bps?: number | null;
  cds_change_30d_bps?: number | null;

  // Forward Volatility, Earnings Calendar, Local BSM Greeks & Breeden-Litzenberger Tail Probs
  forward_vol_30_90_pct?: number | null;
  is_calendar_arb?: boolean;
  next_earnings_date?: string | null;
  days_to_earnings?: number | null;
  earnings_implied_move_pct?: number | null;
  local_greeks?: {
    method: string;
    atm_call?: BsmGreeksSet;
    put_25d?: BsmGreeksSet & { strike?: number };
    call_25d?: BsmGreeksSet & { strike?: number };
  } | null;
  tail_probs?: {
    valid: boolean;
    diagnostic?: string | null;
    method: string;
    prob_down_10pct?: number | null;
    prob_down_20pct?: number | null;
    prob_up_10pct?: number | null;
    prob_up_20pct?: number | null;
    expected_tail_skew?: number | null;
    pdf_points: Array<{ return_pct: number; strike: number; density: number }>;
  } | null;

  // Provenance & Grouping
  range_source?: string | null;
  sector?: string | null;

  iv_method: string;
  delta_method: string;
  carry_method: string;
  status: string;
  warnings: string[];
  put_contract_details?: OptionContractSummary | null;
  call_contract_details?: OptionContractSummary | null;
  forward_sample_count?: number | null;
  forward_dispersion?: number | null;
  provider: string;
}

export interface DashboardSummary {
  high: number;
  balanced: number;
  low: number;
  unavailable: number;
  high_pct: number;
  balanced_pct: number;
  low_pct: number;

  // IV Rank breakdown
  iv_high: number;
  iv_neutral: number;
  iv_low: number;
  iv_unavailable: number;
  iv_high_pct: number;
  iv_neutral_pct: number;
  iv_low_pct: number;
}

export interface DashboardResponse {
  coverage?: import('./analytics').OptionCoverageData | null;
  skew_score_method: '52w_rank' | 'cross_sectional_percentile';
  provider: ProviderMetadata;
  valuation_date?: string | null;
  summary: DashboardSummary;
  items: TickerSkewRecord[];
  is_stale: boolean;
  status_message?: string | null;
}

export interface HistoricalSkewPoint {
  valuation_date: string;
  expiration?: string | null;
  dte?: number | null;
  raw_put_skew_vol_points?: number | null;
  skew_score?: number | null;
  skew_score_method?: '52w_rank' | 'cross_sectional_percentile';
  cross_sectional_percentile?: number | null;
  skew_rank_52w?: number | null;
  skew_range_source?: string | null;
  iv_rank?: number | null;
  atm_iv?: number | null;
  put_25d_iv?: number | null;
  call_25d_iv?: number | null;
  iv_90d?: number | null;
  term_slope_30_90?: number | null;
  underlying_price?: number | null;
  hv20?: number | null;
  vrp_vol_points?: number | null;
  butterfly_25d_vol_points?: number | null;
  normalized_skew?: number | null;
  put_call_volume_ratio?: number | null;
  smile_points?: SmilePoint[];
  smile_source?: string | null;
}

export interface TickerHistoryResponse {
  comparison_dates?: Record<string, string>;
  symbol: string;
  history: HistoricalSkewPoint[];
  message?: string | null;
}

export interface RefreshStatus {
  status: 'idle' | 'running' | 'completed' | 'error';
  current_symbol?: string | null;
  completed_count: number;
  total_count: number;
  valid_count: number;
  unavailable_count: number;
  status_message: string;
  started_at?: string | null;
  finished_at?: string | null;
  error?: string | null;
}

export interface PublicConfig {
  provider: ProviderMetadata;
  is_configured: boolean;
  target_dte: number;
  min_dte: number;
  max_dte: number;
  term_dte?: {
    enabled: boolean;
    target: number;
    min: number;
    max: number;
  };
  target_put_delta: number;
  target_call_delta: number;
  max_delta_distance: number;
  max_delta_bracket_width: number;
  skew_score_method: '52w_rank' | 'cross_sectional_percentile';
  score_thresholds: {
    low_max: number;
    high_min: number;
  };
  iv_rank_thresholds: {
    low_max: number;
    high_min: number;
  };
  alerts: {
    skew_high: number;
    skew_low: number;
    iv_high: number;
    cds_widening_bps: number;
    liquidity_stress?: number;
    sofr_iorb_bps?: number;
    srf_billions?: number;
  };
  llm_configured?: boolean;
  notifications?: {
    webhook_configured: boolean;
    webhook_masked?: string | null;
    webhook_format: string;
    desktop_enabled: boolean;
    on_auto_sync: boolean;
  };
  quote_filters: {
    min_option_mid: number;
    max_relative_spread: number;
  };
  auto_sync?: {
    enabled: boolean;
    schedule_et: string;
    last_run_date?: string | null;
    last_run_at?: string | null;
  };
  tickers: string[];
  ticker_metadata: Record<string, { sector: string; label: string }>;
}

export interface AvailableDatesResponse {
  dates: string[];
  count: number;
  latest?: string | null;
}
