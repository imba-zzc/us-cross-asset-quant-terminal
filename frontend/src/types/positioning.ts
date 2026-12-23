export type PositioningAssetClass = 'equities' | 'rates' | 'commodities' | 'fx' | 'composite';
export type CftcReportMode = 'futures_only' | 'combined';
export type CftcFocusGroup = 'leveraged_funds' | 'managed_money';
export type PositioningRegime =
  | 'max_long'
  | 'long'
  | 'neutral'
  | 'short'
  | 'max_short'
  | 'crowded_long'
  | 'bullish'
  | 'bearish'
  | 'crowded_short'
  | 'unavailable';

export interface CtaScenarioStep {
  scenario_key: 'down_2sigma' | 'down_1sigma' | 'flat' | 'up_1sigma' | 'up_2sigma';
  label_zh: string;
  label_en: string;
  shock_pct: number;
  projected_price: number | null;
  projected_position_pct: number | null;
  delta_position_pct: number | null;
}

export interface CtaHistoryPoint {
  obs_date: string;
  close_price: number | null;
  cta_position_pct: number | null;
  short_signal: number | null;
  med_signal: number | null;
  long_signal: number | null;
  composite_signal: number | null;
  realized_vol_pct: number | null;
  vol_scalar: number | null;
  cftc_pct_oi_net: number | null;
}

export interface CtaContractCard {
  symbol: string;
  yahoo_symbol: string;
  name_zh: string;
  name_en: string;
  asset_class: PositioningAssetClass;
  as_of_date: string | null;
  is_live_quote: boolean;
  quote_timestamp: string | null;
  price: number | null;
  change_1d_pct: number | null;

  cta_position_pct: number | null;
  change_1d_pos: number | null;
  change_5d_pos: number | null;
  change_20d_pos: number | null;
  percentile_3y: number | null;
  percentile_1y: number | null;

  short_signal: number | null;
  med_signal: number | null;
  long_signal: number | null;
  composite_signal: number | null;
  realized_vol_pct: number | null;
  target_vol_pct: number | null;
  vol_scalar: number | null;

  pivot_short: number | null;
  pivot_med: number | null;
  pivot_long: number | null;
  nearest_pivot_price: number | null;
  nearest_pivot_horizon: string | null;
  nearest_pivot_dist_pct: number | null;

  regime: PositioningRegime;
  regime_label_zh: string;
  regime_label_en: string;
  scenarios_1w: CtaScenarioStep[];
  corr_to_cftc_1y: number | null;
}

export interface CftcHistoryPoint {
  report_date: string;
  open_interest: number | null;
  focus_long: number | null;
  focus_short: number | null;
  focus_spread: number | null;
  focus_net: number | null;
  focus_pct_oi_net: number | null;
  focus_change_net: number | null;
  asset_mgr_net: number | null;
  dealer_net: number | null;
  other_net: number | null;
  underlying_price: number | null;
  est_notional_b: number | null;
}

export interface CftcContractCard {
  symbol: string;
  cftc_code: string;
  name_zh: string;
  name_en: string;
  market_name: string;
  asset_class: 'equities' | 'rates' | 'fx' | 'commodities';
  report_type: 'tff' | 'disaggregated';
  report_mode: CftcReportMode;
  focus_group: CftcFocusGroup;
  focus_group_label_zh: string;
  focus_group_label_en: string;
  report_date: string | null;
  is_stale: boolean;

  open_interest: number | null;
  focus_long: number | null;
  focus_short: number | null;
  focus_spread: number | null;
  focus_net: number | null;
  focus_pct_oi_net: number | null;
  wow_change_net: number | null;
  wow_change_pct_oi: number | null;
  change_4w_net: number | null;

  underlying_price: number | null;
  est_notional_b: number | null;
  wow_notional_change_b: number | null;

  stat_unit?: 'pct_oi' | 'contracts' | null;
  samples_1y?: number;
  samples_3y?: number;
  zscore_3y: number | null;
  percentile_3y: number | null;
  percentile_1y: number | null;
  traders_long: number | null;
  traders_short: number | null;

  asset_mgr_net: number | null;
  asset_mgr_pct_oi: number | null;
  dealer_net: number | null;
  other_net: number | null;

  regime: PositioningRegime;
  regime_label_zh: string;
  regime_label_en: string;
  note_zh: string | null;
  note_en: string | null;
  source_dataset: string;
}

export interface EquityAggregateCftcPoint {
  report_date: string;
  report_mode?: CftcReportMode;
  lev_missing?: string[];
  asset_mgr_missing?: string[];
  dealer_missing?: string[];
  lev_funds_net_notional_b: number | null;
  asset_mgr_net_notional_b: number | null;
  dealer_net_notional_b: number | null;
  es_net_b: number | null;
  nq_net_b: number | null;
  rty_net_b: number | null;
  ym_net_b: number | null;
  spx_price: number | null;
}

export interface SimplifyCtaHolding {
  contract_name: string;
  ticker: string;
  direction: 'long' | 'short';
  quantity: number;
  price: number | null;
  notional_usd: number;
  weight_pct: number;
  vol_contrib_pct: number | null;
  asset_bucket: string;
}

export interface SimplifyCtaBook {
  as_of_date: string;
  fund_ticker: string;
  fund_name: string;
  aum_usd_m: number | null;
  nav: number | null;
  holdings: SimplifyCtaHolding[];
  source_url: string | null;
}

export interface BenchmarkCtaEtfCard {
  ticker: string;
  name_zh: string;
  name_en: string;
  price: number | null;
  change_1d_pct: number | null;
  return_1m_pct: number | null;
  return_3m_pct: number | null;
  return_ytd_pct: number | null;
  corr_to_cta_model_1y: number | null;
  as_of_date: string | null;
}

export interface AssetClassSummaryCard {
  asset_class: 'equities' | 'rates' | 'commodities' | 'fx';
  label_zh: string;
  label_en: string;
  cta_avg_position_pct: number | null;
  cta_change_5d: number | null;
  cta_regime: PositioningRegime;
  cftc_avg_percentile: number | null;
  cftc_total_notional_b: number | null;
  cftc_crowded_count: number | null;
  contract_count: number;
}

export interface PositioningExecutiveDiagnosis {
  equity_cta_position_pct: number | null;
  equity_cta_change_1d: number | null;
  equity_cta_change_5d: number | null;
  equity_cta_percentile_3y: number | null;
  equity_cta_regime: PositioningRegime;
  equity_cta_regime_zh: string;
  equity_cta_regime_en: string;

  equity_lev_missing?: string[] | null;
  equity_lev_notional_b: number | null;
  equity_lev_wow_b: number | null;
  equity_lev_percentile_3y: number | null;
  equity_lev_zscore_3y: number | null;
  equity_lev_regime: PositioningRegime;
  equity_lev_regime_zh: string;
  equity_lev_regime_en: string;

  headline_zh: string;
  headline_en: string;
  narrative_zh: string;
  narrative_en: string;
  watchpoints_zh: string[];
  watchpoints_en: string[];
  signals_zh: string[];
  signals_en: string[];
}

export interface PositioningMetadata {
  cta_source: string;
  cftc_source: string;
  cta_etf_source: string;
  cftc_cadence: string;
  cta_cadence: string;
  cta_as_of_date: string | null;
  cta_live_timestamp: string | null;
  cftc_as_of_date: string | null;
  simplify_as_of_date: string | null;
  cftc_report_mode: CftcReportMode;
  warnings?: string[];
  is_cftc_stale: boolean | null;
  is_cta_stale: boolean | null;
  model_etf_validation_corr: number | null;
  model_cftc_validation_corr: number | null;
}

export interface PositioningDashboardResponse {
  metadata: PositioningMetadata;
  diagnosis: PositioningExecutiveDiagnosis;
  asset_classes: AssetClassSummaryCard[];
  cta_composite_card: CtaContractCard | null;
  cta_contracts: CtaContractCard[];
  cta_default_history: Record<string, CtaHistoryPoint[]>;
  cftc_contracts: CftcContractCard[];
  cftc_equity_aggregate: EquityAggregateCftcPoint[];
  cftc_default_history: Record<string, CftcHistoryPoint[]>;
  simplify_cta_book: SimplifyCtaBook | null;
  benchmark_etfs: BenchmarkCtaEtfCard[];
  last_synced_at: string | null;
  status_message: string | null;
  status_message_en: string | null;
}

export interface CtaHistoryResponse {
  symbol: string;
  card: CtaContractCard | null;
  history: CtaHistoryPoint[];
}

export interface CftcHistoryResponse {
  symbol: string;
  report_mode: CftcReportMode;
  card: CftcContractCard | null;
  history: CftcHistoryPoint[];
}

export interface PositioningRefreshStatus {
  status: 'idle' | 'running' | 'completed' | 'error';
  phase: string;
  completed_steps: number;
  total_steps: number;
  cta_rows_saved: number;
  cftc_rows_saved: number;
  warnings: string[];
  started_at?: string | null;
  finished_at?: string | null;
  error?: string | null;
  status_message: string;
  status_message_en?: string;
}
