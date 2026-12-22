export interface CrossAssetPair {
  option_symbol: string;
  cds_symbol: string;
  entity_name: string;
  category: string;
  subsector: string;
  color: string;
  latest_cds_date?: string | null;
  cds_5y_bps?: number | null;
  cds_change_5d_bps?: number | null;
  cds_change_30d_bps?: number | null;
  latest_option_date?: string | null;
  put_25d_iv_pct?: number | null;
  atm_iv_pct?: number | null;
  raw_skew_vol?: number | null;
  iv_rank?: number | null;
  skew_score?: number | null;
  spot?: number | null;
  cds_zscore?: number | null;
  put_iv_zscore?: number | null;
  atm_iv_zscore?: number | null;
  divergence_z?: number | null;
  corr_cds_put_iv?: number | null;
  corr_cds_atm_iv?: number | null;
  aligned_points: number;
  atm_aligned_points: number;
  cds_stale: boolean;
  divergence_signal: 'credit_leading_stress' | 'options_leading_stress' | 'aligned' | 'unavailable';
  merton_implied_leverage?: number | null;
  merton_fair_cds_bps?: number | null;
  merton_residual_bps?: number | null;
  forward_hazard_curve?: {
    points: Array<{ tenor_years: number; tenor_label: string; par_spread_bps: number; avg_hazard_bps: number; cumulative_pd_pct: number }>;
    segments: Array<{ segment: string; start_year: number; end_year: number; forward_hazard_bps: number; forward_spread_bps: number; conditional_pd_pct: number | null; is_inverted: boolean }>;
    has_negative_forward_hazard: boolean;
    recovery_rate: number;
  } | null;
}

export interface CrossAssetSeriesPoint {
  date: string;
  cds_bps?: number | null;
  cds_filled: boolean;
  cds_aligned_bps?: number | null;
  merton_fair_cds_bps?: number | null;
  merton_residual_bps?: number | null;
  put_25d_iv_pct?: number | null;
  atm_iv_pct?: number | null;
  raw_skew_vol?: number | null;
  iv_rank?: number | null;
  skew_score?: number | null;
  spot?: number | null;
}

export interface CrossAssetResponse {
  as_of_date?: string | null;
  lookback_days: number;
  pairs: CrossAssetPair[];
  focus_pair?: CrossAssetPair | null;
  series: CrossAssetSeriesPoint[];
}

export interface TrajectoryPoint {
  date: string;
  skew_score: number;
  iv_rank: number;
  raw_skew_vol?: number | null;
  atm_iv_pct?: number | null;
}

export interface TrajectoryResponse {
  skew_score_method?: '52w_rank' | 'cross_sectional_percentile';
  as_of_date?: string | null;
  days: number;
  trajectories: Record<string, TrajectoryPoint[]>;
}

export interface CoverageCounts {
  universe_size: number;
  valid_count: number;
  eligible_count: number;
  excluded_count: number;
  coverage_ratio: number | null;
  exclusion_reasons: Record<string,number>;
}

export interface SectorBreadthItem extends BreadthSeriesPoint {
  sector_id: string;
  label: string;
  total_count: number;
  valid_count: number;
  median_skew_score?: number | null;
  median_iv_rank?: number | null;
  median_raw_skew_vol?: number | null;
  median_vrp_vol?: number | null;
  regime_shift_count: number | null;
  shift_samples: number;
  tickers: string[];
}

export interface BreadthSeriesPoint extends CoverageCounts {
  metrics: Record<'skew'|'iv'|'term'|'z'|'robust_z',CoverageCounts>;
  iv_coverage_ratio: number | null;
  median_historical_skew_percentile: number | null;
  median_historical_iv_percentile: number | null;
  median_minmax_rank: number | null;
  skew_z_pct: number | null;
  robust_z_pct: number | null;
  date: string;
  valid_count: number;
  high_skew_pct: number | null;
  low_skew_pct: number | null;
  high_iv_pct: number | null;
  low_iv_pct: number | null;
  backwardation_pct?: number | null;
  median_skew_vol?: number | null;
  median_atm_iv_pct?: number | null;
  spy_price?: number | null;
}

export interface BreadthResponse {
  method: string;
  min_history: number;
  window_days: number;
  min_coverage: number;
  high_threshold: number;
  as_of_date?: string | null;
  lookback_days: number;
  sectors: SectorBreadthItem[];
  breadth_series: BreadthSeriesPoint[];
}

export interface PeerLatestItem {
  symbol: string;
  date: string;
  spot?: number | null;
  raw_skew_vol?: number | null;
  skew_score?: number | null;
  atm_iv_pct?: number | null;
  iv_rank?: number | null;
  term_slope_30_90?: number | null;
  vrp_vol?: number | null;
  butterfly_25d_vol?: number | null;
  normalized_skew?: number | null;
}

export interface PeerCompareResponse {
  skew_score_method?: '52w_rank' | 'cross_sectional_percentile';
  symbols: string[];
  lookback_days: number;
  latest: PeerLatestItem[];
  series: Array<Record<string, string | number | null | undefined>>;
}

export interface HorizonBacktestStats {
  skipped_missing_prices: number;
  iv_samples: number;
  skew_samples: number;
  samples: number;
  avg_return_pct?: number | null;
  median_return_pct?: number | null;
  win_rate_pct?: number | null;
  avg_max_drawdown_pct?: number | null;
  avg_iv_change_vol?: number | null;
  avg_skew_change_vol?: number | null;
}

export interface RegimeBacktestItem {
  regime_key: string;
  title: string;
  zh_title: string;
  horizons: Record<string, HorizonBacktestStats>;
}

export interface BacktestResponse {
  skew_score_method?: '52w_rank' | 'cross_sectional_percentile';
  scope: string;
  horizons: number[];
  date_start?: string | null;
  date_end?: string | null;
  trading_days: number;
  symbols_evaluated: number;
  cooldown_days?: number;
  transitions_only?: boolean;
  liquidity_filter?: string;
  thresholds: {
    skew_low_max: number;
    skew_high_min: number;
    iv_low_max: number;
    iv_high_min: number;
  };
  regimes: RegimeBacktestItem[];
}

export interface TickerHealthRow {
  symbol: string;
  sector: string;
  total_rows: number;
  valid_rows: number;
  recent_30d_valid: number;
  recent_30d_total: number;
  term_90d_rows: number;
  full_smile_rows: number;
  volume_rows: number;
  latest_date?: string | null;
  latest_status: string;
  range_source?: string | null;
  valid_rate_30d_pct: number | null;
  term_90d_coverage_pct: number | null;
  smile_coverage_pct: number | null;
  rolling_samples: number;
  anomalies: number;
  rolling_52w_ready: boolean;
  min_history_target: number;
}

export interface OptionCoverageData {
    expected_date: string;
    lag_sessions: number | null;
    latest_received: number;
    latest_valid: number;
    latest_term: number;
    latest_smile: number;
    latest_missing: string[];
    latest_valid_pct: number | null;
    latest_anomalies: number;
    latest_failures: Record<string, number>;
    valid_rows: number;
    term_90d_rows: number;
    full_smile_rows: number;
    term_90d_coverage_pct: number | null;
    smile_coverage_pct: number | null;
    term_days: number;
    smile_days: number;
    missing_sessions: string[];
    anomalies: Record<string, number>;
    anomalous_rows: number;
    quote_mismatches: Array<{symbol: string; date: string; contracts: number}>;
    reprice_tolerance_usd: number;
    recent_sessions: number;
    repair?: {status: string; completed: number; windows: number; errors: number} | null;
    universe_size: number;
    total_rows: number;
    trading_days: number;
    earliest_date?: string | null;
    latest_date?: string | null;
    rolling_52w_ready_count: number;
    baseline_fallback_count: number;
    min_history_threshold: number;
}

export interface DataHealthResponse {
  options: OptionCoverageData;
  cds: {
    entities_configured: number;
    total_rows: number;
    trading_days: number;
    earliest_date?: string | null;
    latest_date?: string | null;
    multi_tenor_curve_rows: number;
  };
  liquidity?: {
    total_indicators: number;
    available_indicators: number;
    core_available: number;
    core_total: number;
    stale_count: number;
    missing_count: number;
    as_of_date?: string | null;
    last_synced_at?: string | null;
    composite_stress_score?: number | null;
    regime?: string;
    stale_ids: string[];
    missing_ids: string[];
  };
  storage: {
    methods: Record<string,string>;
    legacy_excluded: Record<string,number>;
    legacy_quality: string | null;
    option_rows_without_chain: number;
    database_size_mb?: number | null;
    auto_sync?: {
      enabled: boolean;
      on_open: boolean;
      schedule_et: string;
      last_run_date?: string | null;
      last_run_at?: string | null;
    };
  };
  tickers: TickerHealthRow[];
}

export interface EventAnnotation {
  id: number;
  event_date: string;
  scope: string;
  label: string;
  category: string;
  color: string;
  notes?: string | null;
  created_at?: string | null;
}

export interface DailyBriefResponse {
  valuation_date?: string | null;
  cds_as_of_date?: string | null;
  liquidity_as_of_date?: string | null;
  counts: {
    extreme_regimes: number;
    regime_shifts: number;
    cds_alerts: number;
    divergences: number;
    liquidity_alerts?: number;
    custom_rule_hits?: number;
    watchlist_alerts?: number;
  };
  extreme_regimes: Array<Record<string, any>>;
  regime_shifts: Array<Record<string, any>>;
  top_movers: Array<Record<string, any>>;
  cds_alerts: Array<Record<string, any>>;
  divergences: Array<Record<string, any>>;
  liquidity_snapshot?: Record<string, any>;
  liquidity_alerts?: Array<Record<string, any>>;
  watchlist_alerts?: Array<Record<string, any>>;
  custom_rule_hits?: Array<Record<string, any>>;
  summary_text: string;
  summary_text_zh?: string;
}

export interface ScreenerFilters {
  preset: string;
  skewMin: string;
  skewMax: string;
  ivMin: string;
  ivMax: string;
  vrpMin: string;
  vrpMax: string;
  termMin: string;
  termMax: string;
  excludeEarningsDays?: string;
  regimeShiftOnly: boolean;
  cdsOnly: boolean;
}

type PillarState = 'normal'|'stressed'|'unavailable'|'insufficient_data'|'stale';
type Confidence = 'high'|'medium'|'low'|'unavailable';
export interface TriPillarResponse {
  evaluated_on: string;
  confidence: Confidence;
  valid_pillar_count: number;
  missing_pillars: string[];
  stale_pillars: string[];
  overall_coverage: number;
  pillars: Record<'liquidity'|'options'|'credit', {
    date: string | null;
    state: PillarState;
    coverage: number;
    indicators: Array<{ metric: string; date: string|null; value: number|null; age_sessions: number|null;
                         max_sessions: number; threshold: number; state: PillarState; coverage: number }>;
  }>;
  as_of_dates: { options?: string | null; cds?: string | null; liquidity?: string | null };
  lookback_days: number;
  regime_clock: {
    regime: string;
    label_zh: string;
    label_en: string;
    summary_zh: string;
    summary_en: string;
  };
  snapshot: {
    liquidity_stress?: number | null;
    liquidity_regime?: string;
    high_skew_pct?: number | null;
    high_iv_pct?: number | null;
    big_tech_cds_median_bps?: number | null;
    cdx_ig_bps?: number | null;
  };
  lead_lag: {
    liquidity_to_fear_breadth: Array<{ lag_days: number; corr: number | null; samples: number }>;
    liquidity_to_big_tech_cds: Array<{ lag_days: number; corr: number | null; samples: number }>;
    move_to_spy_iv: Array<{ lag_days: number; corr: number | null; samples: number }>;
  };
  series: Array<Record<string, any>>;
}

export type CorrelationStatus = 'valid' | 'infeasible' | 'insufficient_data' | 'invalid_input';

export interface DispersionResponse {
  as_of_date?: string | null;
  lookback_days: number;
  spy_atm_iv_pct?: number | null;
  spy_raw_skew_vol?: number | null;
  baskets: Array<{
    id: string;
    title_en: string;
    title_zh: string;
    index_symbol: string;
    implied_correlation: number | null;
    implied_correlation_pct: number | null;
    implied_correlation_raw?: number | null;
    correlation_lower_bound?: number | null;
    correlation_status?: CorrelationStatus;
    correlation_reason?: string | null;
    corr_valid_count?: number;
    dispersion_vol_points: number | null;
    mean_constituent_iv_pct: number | null;
    median_constituent_iv_pct: number | null;
    index_iv_pct: number | null;
    iv_ratio: number | null;
    skew_dispersion_vol: number | null;
    constituent_count: number;
    corr_percentile: number | null;
  }>;
  series: Array<{
    date: string;
    [key: `${string}__corr_status`]: CorrelationStatus;
    [key: `${string}__corr_pct` | `${string}__corr_raw` | `${string}__disp_vol` | `${string}__constituent_count`]: number | null;
  }>;
  relative_rankings: Array<{
    symbol: string;
    sector: string;
    atm_iv_pct: number | null;
    vol_ratio_vs_spy: number | null;
    raw_skew_vol: number | null;
    relative_skew_vs_spy: number | null;
    iv_rank: number | null;
    skew_score: number | null;
  }>;
}

export interface CustomBacktestResponse {
  term_filter_active: boolean;
  term_observations: number;
  valid_observations: number;
  skew_score_method?: '52w_rank' | 'cross_sectional_percentile';
  scope: string;
  horizon: number;
  direction: string;
  cooldown_days: number;
  liquidity_filter: string;
  samples: number;
  signal_days: number;
  equity_status: 'complete' | 'no_entries' | 'missing_mark' | 'insolvent';
  equity_gap_date: string | null;
  skipped_missing_entry: number;
  skipped_missing_path: number;
  open_positions: number;
  avg_return_pct: number | null;
  median_return_pct: number | null;
  win_rate_pct: number | null;
  profit_factor: number | null;
  sharpe_approx: number | null;
  max_equity_drawdown_pct: number | null;
  avg_iv_change_vol: number | null;
  equity_curve: Array<{
    date: string;
    equity: number;
    trade_return_pct: number;
    signals_count: number;
    active_positions: number;
    drawdown_pct: number;
  }>;
  recent_trades: Array<{
    symbol: string;
    signal_date: string;
    entry_date: string;
    exit_date: string;
    entry_price: number;
    exit_price: number;
    return_pct: number;
    iv_change_vol: number | null;
  }>;
}

export interface AlertRule {
  id: number;
  name: string;
  scope: 'universe' | 'watchlist' | 'symbol' | 'cds' | 'liquidity';
  target?: string | null;
  metric: string;
  operator: '>=' | '>' | '<=' | '<';
  threshold: number;
  secondary_metric?: string | null;
  secondary_operator?: '>=' | '>' | '<=' | '<' | null;
  secondary_threshold?: number | null;
  severity: 'info' | 'warning' | 'critical';
  enabled: boolean;
  created_at?: string | null;
}

export interface AlertHistoryItem {
  id: number;
  rule_id?: number | null;
  rule_name: string;
  scope: string;
  target: string;
  valuation_date?: string | null;
  metric_summary: string;
  severity: string;
  delivered_channels: string[];
  triggered_at?: string | null;
}

export interface PortfolioRiskResponse {
  strict: boolean;
  feed: string;
  var_method: string;
  iv_method: string;
  method_version: string;
  benchmark: string;
  warnings: string[];
  priced_count: number;
  cds_covered_count: number;
  beta_covered_count: number;
  min_returns: number;
  correlation_samples: number | null;
  tail_hedge_status: string;
  valuation_date?: string | null;
  position_count: number;
  positions: Array<{
    id: number;
    symbol: string;
    asset_type: 'stock' | 'option';
    option_type?: 'call' | 'put' | null;
    strike?: number | null;
    expiration?: string | null;
    quantity: number;
    avg_cost?: number | null;
    notes?: string | null;
    created_at: string | null;
    spot?: number | null;
    pricing_status: 'available'|'unavailable';
    mark_method: 'market_quote'|'smile_interpolation'|'surface_interpolation'|'local_bsm_atm_proxy'|'underlying_eod'|'unavailable';
    confidence: Confidence;
    iv_used: number | null;
    quote_date: string | null;
    quote_source: string | null;
    quote_quality?: string;
    quote_bid?: number;
    quote_ask?: number;
    source_expirations?: string[];
    source_qualities?: string[];
    forward_used?: number;
    rate_used?: number;
    carry_used?: number;
    mark_price?: number | null;
    market_value_usd?: number | null;
    unrealized_pnl_usd?: number | null;
    delta_usd?: number | null;
    beta?: number | null;
    beta_samples: number;
    warnings: string[];
    beta_delta_usd?: number | null;
    gamma_1pct_usd?: number | null;
    vega_usd?: number | null;
    theta_daily_usd?: number | null;
    regime_key?: string | null;
    skew_score?: number | null;
    iv_rank?: number | null;
    atm_iv_pct?: number | null;
    cds_5y_bps?: number | null;
    next_earnings_date?: string | null;
    days_to_earnings?: number | null;
  }>;
  totals: {
    market_value_usd: number | null;
    unrealized_pnl_usd: number | null;
    gross_exposure_usd: number | null;
    net_delta_usd: number | null;
    beta_weighted_delta_usd: number | null;
    gamma_1pct_usd: number | null;
    vega_usd: number | null;
    theta_daily_usd: number | null;
    implied_30d_1sigma_usd: number | null;
    implied_30d_var95_usd: number | null;
    implied_30d_var95_pct: number | null;
  };
  regime_exposure: Record<string, { delta_usd: number; abs_exposure_usd: number; symbols: string[] }>;
  cds_warnings: Array<{ symbol: string; cds_symbol: string; cds_5y_bps: number; cds_change_5d_bps?: number | null }>;
  tail_hedge?: {
    benchmark: string;
    benchmark_spot: number;
    expiration?: string | null;
    dte: number;
    put_25d_strike: number;
    put_25d_iv_pct: number;
    est_put_price: number;
    put_delta: number;
    contracts_tail_35pct: number;
    cost_tail_35pct_usd: number;
    cost_pct_of_exposure: number | null;
    contracts_full_delta: number;
    est_gain_on_10pct_crash_usd: number | null;
    method: string;
  } | null;
}

export interface CalendarEventItem {
  id: number;
  event_date: string;
  event_type: 'fomc' | 'cpi' | 'nfp' | 'tax' | 'qra' | 'earnings' | string;
  symbol?: string | null;
  title: string;
  title_zh: string;
  timing?: string | null;
  importance: string;
  source: string;
  days_until?: number | null;
}

export interface StrategyFailure {
  code: string;
  reason?: string | null;
  leg?: string | number;
  field?: string;
  expiration?: string;
  distance?: number;
  max_distance?: number;
  message?: string;
}

export interface StrategyEvalResponse {
  mode?: 'strict' | 'user_scenario';
  data_label?: string;
  symbol: string;
  valuation_date: string;
  template_id?: string | null;
  regime_key?: string | null;
  spot: number;
  days_elapsed: number;
  front_dte: number;
  contract_multiplier: number;
  net_entry_per_share: number;
  net_entry_usd: number;
  is_credit: boolean;
  greeks: { delta: number; gamma: number; vega: number; theta: number; vanna: number; volga: number };
  greeks_position: { delta_dollars: number; gamma_1pct_usd: number; vega_usd: number; theta_daily_usd: number };
  max_profit_grid_usd: number | null;
  max_loss_grid_usd: number | null;
  breakevens: number[];
  breakevens_exact?: number[];
  zero_intervals?: [number, number][];
  legs: Array<{
    option_type: 'call' | 'put';
    strike: number;
    quantity: number;
    iv: number;
    dte: number;
    entry_price: number;
    label: string;
    expiration?: string;
    target_delta?: number | null;
    actual_delta?: number;
    greeks?: { delta: number; price: number };
    bid?: number | null;
    ask?: number | null;
    rate?: number;
    carry?: number;
    forward?: number;
    forward_sample_count?: number;
    price_source?: 'quote_midpoint' | 'theoretical_bsm' | 'user_scenario';
    iv_source?: 'local_bsm' | 'user_scenario';
    mark_method?: 'market_quote' | 'user_scenario';
    model_price?: number;
    quote_quality?: string;
    warnings?: string[];
  }>;
  spot_shocks_pct: number[];
  iv_shocks_vol: number[];
  pnl_matrix: Array<{
    iv_shock_vol: number;
    cells: Array<{ spot_shock_pct: number; spot_price: number; pnl_usd: number }>;
  }>;
  payoff_curve: Array<{ spot: number; spot_pct: number; pnl_expiry_usd: number; pnl_t_usd: number }>;
  method: string;
}
