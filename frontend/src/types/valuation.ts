export type ValuationIndexId = 'NDX' | 'SPX' | 'DJI';
export type ValuationBasis = 'ex_financials' | 'all';
export type ValuationRegime = 'low' | 'fair' | 'elevated' | 'extreme' | 'unavailable';

export interface MetricSummaryStats {
  metric: string;
  latest: number | null;
  change_1w: number | null;
  change_1m: number | null;
  change_1y: number | null;
  mean: number | null;
  median: number | null;
  std: number | null;
  plus_1sd: number | null;
  minus_1sd: number | null;
  min_val: number | null;
  max_val: number | null;
  percentile: number | null;
  regime: ValuationRegime;
  sample_count: number;
}

export interface IndexValuationSummaryCard {
  index_id: ValuationIndexId;
  name_zh: string;
  name_en: string;
  benchmark_ticker: string;
  etf_proxy: string;
  weighting_label_zh: string;
  weighting_label_en: string;

  as_of_date: string | null;
  index_price: number | null;
  price_change_1y_pct: number | null;
  total_market_cap_t: number | null;
  ttm_revenue_b: number | null;
  ttm_net_income_b: number | null;
  book_equity_b: number | null;
  ttm_ocf_b: number | null;
  ttm_capex_b: number | null;
  ttm_fcf_b: number | null;

  constituent_count: number;
  covered_pe: number;
  covered_ps: number;
  covered_pb: number;
  covered_pcf: number;
  covered_fcf: number;

  pe: MetricSummaryStats;
  ps: MetricSummaryStats;
  pb: MetricSummaryStats;
  pcf: MetricSummaryStats;
  p_fcf: MetricSummaryStats;
  fcf_yield_pct: MetricSummaryStats;
  ttm_fcf: MetricSummaryStats;
}

export interface MultiIndexChartRow {
  date: string;
  ndx: number | null;
  spx: number | null;
  dji: number | null;
}

export interface FcfBreakdownRow {
  date: string;
  ocf_b: number | null;
  capex_b: number | null;
  fcf_b: number | null;
  fcf_yield_pct: number | null;
  p_fcf: number | null;
}

export interface SpreadChartRow {
  date: string;
  ndx_minus_spx_pe: number | null;
  spx_minus_dji_pe: number | null;
  ndx_minus_spx_ps: number | null;
  ndx_minus_spx_fcf_yield: number | null;
}

export interface IndexValuationCharts {
  pe: MultiIndexChartRow[];
  ps: MultiIndexChartRow[];
  pb: MultiIndexChartRow[];
  pcf: MultiIndexChartRow[];
  p_fcf: MultiIndexChartRow[];
  fcf_yield_pct: MultiIndexChartRow[];
  ttm_fcf_b: MultiIndexChartRow[];
  index_price_rebased: MultiIndexChartRow[];
  spreads: SpreadChartRow[];
  fcf_breakdown_by_index: Record<string, FcfBreakdownRow[]>;
}

export interface ValuationMetadata {
  mode: 'point_in_time'|'restated';
  method_version: string;
  survivorship_bias: boolean;
  sources: string[];
  methodology_summary_zh: string;
  methodology_summary_en: string;
  basis: ValuationBasis;
  years: number;
  is_stale: boolean;
  warnings: string[];
}

export interface ValuationDashboardResponse {
  as_of_date: string | null;
  last_synced_at: string | null;
  basis: ValuationBasis;
  years: number;
  indices: IndexValuationSummaryCard[];
  charts: IndexValuationCharts;
  metadata: ValuationMetadata;
  status_message: string | null;
  status_message_en: string | null;
}

export interface ConstituentSnapshot {
  index_id: ValuationIndexId;
  cik: string;
  ticker: string;
  company_name: string;
  sector: string | null;
  is_financial: boolean;

  etf_weight_pct: number | null;
  price_usd: number | null;
  price_date: string | null;
  market_cap_b: number | null;

  ttm_revenue_b: number | null;
  ttm_net_income_b: number | null;
  book_equity_b: number | null;
  ttm_ocf_b: number | null;
  ttm_capex_b: number | null;
  ttm_fcf_b: number | null;

  pe: number | null;
  ps: number | null;
  pb: number | null;
  pcf: number | null;
  p_fcf: number | null;
  fcf_yield_pct: number | null;

  latest_period_end: string | null;
  latest_filed: string | null;
  filing_audit: Record<string, unknown>;
  reporting_currency: string;
  share_calibration: string;
  holdings_source: string;
}

export interface ValuationConstituentsResponse {
  index_id: ValuationIndexId;
  as_of_date: string | null;
  total_count: number;
  financial_count: number;
  constituents: ConstituentSnapshot[];
}

export interface ValuationRefreshStatus {
  status: 'idle' | 'running' | 'completed' | 'error';
  phase: string;
  completed_items: number;
  total_items: number;
  series_points_saved: number;
  constituents_saved: number;
  warnings: string[];
  status_message: string;
  status_message_en?: string;
  started_at?: string | null;
  finished_at?: string | null;
  error?: string | null;
}
