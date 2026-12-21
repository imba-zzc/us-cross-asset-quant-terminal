'use client';

import React, { useMemo, useState } from 'react';
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  BarChart2,
  GitCompare,
  LayoutGrid,
  Layers,
  Scale,
  TrendingUp,
} from 'lucide-react';
import {
  IndexValuationCharts,
  IndexValuationSummaryCard,
  MetricSummaryStats,
  MultiIndexChartRow,
  ValuationBasis,
  ValuationIndexId,
} from '../../types/valuation';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { ActiveMetricTab } from './IndexSummaryCards';

interface ValuationChartsPanelProps {
  indices: IndexValuationSummaryCard[];
  charts: IndexValuationCharts;
  basis: ValuationBasis;
  years: number;
  activeMetric: ActiveMetricTab;
  onSelectMetric: (metric: ActiveMetricTab) => void;
}

type FcfSubMode = 'p_fcf' | 'fcf_yield' | 'agg_fcf' | 'decomp';

const INDEX_COLORS = {
  NDX: '#38bdf8', // Cyan-Blue
  SPX: '#34d399', // Emerald
  DJI: '#f59e0b', // Amber
};

function fmtVal(val: number | null | undefined, suffix: string = 'x', digits: number = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  return `${val.toFixed(digits)}${suffix}`;
}

function fmtDelta(val: number | null | undefined, suffix: string = '', digits: number = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  return `${val > 0 ? '+' : ''}${val.toFixed(digits)}${suffix}`;
}

export const ValuationChartsPanel: React.FC<ValuationChartsPanelProps> = ({
  indices,
  charts,
  basis,
  years,
  activeMetric,
  onSelectMetric,
}) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [showNdx, setShowNdx] = useState(true);
  const [showSpx, setShowSpx] = useState(true);
  const [showDji, setShowDji] = useState(true);
  const [bandIndex, setBandIndex] = useState<ValuationIndexId | 'NONE'>('SPX');
  const [fcfSubMode, setFcfSubMode] = useState<FcfSubMode>('p_fcf');
  const [decompIndex, setDecompIndex] = useState<ValuationIndexId>('NDX');
  const [spreadMode, setSpreadMode] = useState<'pe' | 'ps' | 'fcfy'>('pe');

  const gridStroke = isDark ? '#1e293b' : '#e2e8f0';
  const axisStroke = isDark ? '#64748b' : '#475569';
  const tooltipStyle = {
    backgroundColor: isDark ? '#091122' : '#ffffff',
    borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
    borderRadius: '10px',
    fontSize: '12px',
    fontFamily: 'monospace',
  };

  const cardById = useMemo(() => {
    const map: Record<string, IndexValuationSummaryCard> = {};
    indices.forEach((c) => {
      map[c.index_id] = c;
    });
    return map;
  }, [indices]);

  const TABS: { id: ActiveMetricTab; zh: string; en: string; icon: React.ReactNode }[] = [
    { id: 'pe', zh: 'PE 市盈率', en: 'P/E', icon: <TrendingUp className="w-3.5 h-3.5" /> },
    { id: 'ps', zh: 'PS 市销率', en: 'P/S', icon: <BarChart2 className="w-3.5 h-3.5" /> },
    { id: 'pb', zh: 'PB 市净率', en: 'P/B', icon: <Scale className="w-3.5 h-3.5" /> },
    { id: 'pcf', zh: 'PCF 市现率', en: 'P/CF', icon: <Activity className="w-3.5 h-3.5" /> },
    { id: 'fcf', zh: 'FCF 自由现金流', en: 'FCF Trends', icon: <Layers className="w-3.5 h-3.5" /> },
    { id: 'overview', zh: '五维全景总览', en: 'All 5 Metrics', icon: <LayoutGrid className="w-3.5 h-3.5" /> },
  ];

  // Resolve active data series, unit suffix, description, and summary stats getter
  const activeSeriesInfo = useMemo(() => {
    if (activeMetric === 'pe') {
      return {
        data: charts.pe,
        suffix: 'x',
        digits: 2,
        titleZh: 'PE (TTM 市盈率) 历史走势对比 — 纳斯达克100 · 标普500 · 道琼斯30',
        titleEn: 'P/E (TTM) Historical Valuation Trends — NDX · SPX · DJI',
        noteZh:
          'P/E = 聚合市值 ÷ 滚动12个月 (TTM) 归母净利润（道琼斯30按官方价格加权 ∑股价 ÷ ∑TTM EPS 计算）。始终涵盖全部成分股。',
        noteEn:
          'P/E = Aggregate Market Cap ÷ TTM Net Income (DJI uses official price-weighted ∑Price ÷ ∑TTM EPS). Always includes all constituents.',
        getStats: (c?: IndexValuationSummaryCard) => c?.pe,
      };
    }
    if (activeMetric === 'ps') {
      return {
        data: charts.ps,
        suffix: 'x',
        digits: 2,
        titleZh: 'PS (TTM 市销率) 历史走势对比 — 纳斯达克100 · 标普500 · 道琼斯30',
        titleEn: 'P/S (TTM) Historical Valuation Trends — NDX · SPX · DJI',
        noteZh:
          'P/S = 聚合市值 ÷ 滚动12个月 (TTM) 总营业收入（无缝衔接 ASC-606 与银行净利息+非息收入 XBRL 标签）。受利润率周期波动影响较小。',
        noteEn:
          'P/S = Aggregate Market Cap ÷ TTM Total Revenue (seamlessly bridging ASC-606 and bank net-of-interest revenue tags). Less sensitive to margin swings.',
        getStats: (c?: IndexValuationSummaryCard) => c?.ps,
      };
    }
    if (activeMetric === 'pb') {
      return {
        data: charts.pb,
        suffix: 'x',
        digits: 2,
        titleZh: 'PB (MRQ 市净率) 历史走势对比 — 纳斯达克100 · 标普500 · 道琼斯30',
        titleEn: 'P/B (MRQ) Historical Valuation Trends — NDX · SPX · DJI',
        noteZh:
          'P/B = 聚合市值 ÷ 最新季报 (MRQ) 股东权益账面价值。科技股长期高 ROE 与大规模股票回购会推升纳指 PB 相对标普与道指的结构性溢价。',
        noteEn:
          'P/B = Aggregate Market Cap ÷ MRQ Stockholders’ Equity. High tech ROE and sustained share buybacks structurally lift NDX P/B relative to SPX and DJI.',
        getStats: (c?: IndexValuationSummaryCard) => c?.pb,
      };
    }
    if (activeMetric === 'pcf') {
      return {
        data: charts.pcf,
        suffix: 'x',
        digits: 2,
        titleZh: `PCF (TTM 市现率 · ${basis === 'ex_financials' ? '剔除金融' : '全成分'}) 历史走势对比`,
        titleEn: `P/CF (TTM Operating Cash Flow · ${basis === 'ex_financials' ? 'Ex-Financials' : 'All Constituents'}) Trends`,
        noteZh:
          basis === 'ex_financials'
            ? 'P/CF = 聚合市值 ÷ 滚动12个月经营活动现金流净额 (OCF)。当前已按机构惯例剔除银行/券商/保险，避免存贷款与交易盘变动扭曲现金流倍数。'
            : 'P/CF = 聚合市值 ÷ 滚动12个月经营活动现金流净额 (OCF)。当前为全成分原始 GAAP 口径，包含大型银行交易盘与信贷现金流波动。',
        noteEn:
          basis === 'ex_financials'
            ? 'P/CF = Aggregate Market Cap ÷ TTM Operating Cash Flow (OCF). Ex-Financials mode excludes banks/insurers whose GAAP OCF swings with deposits and trading assets.'
            : 'P/CF = Aggregate Market Cap ÷ TTM Operating Cash Flow (OCF). Full-index raw GAAP mode including bank/insurer working-capital swings.',
        getStats: (c?: IndexValuationSummaryCard) => c?.pcf,
      };
    }
    // FCF sub-modes
    if (fcfSubMode === 'fcf_yield') {
      return {
        data: charts.fcf_yield_pct,
        suffix: '%',
        digits: 2,
        titleZh: `FCF Yield (自由现金流收益率 % · ${basis === 'ex_financials' ? '剔除金融' : '全成分'}) 历史走势`,
        titleEn: `FCF Yield (% · ${basis === 'ex_financials' ? 'Ex-Financials' : 'All Constituents'}) Historical Trends`,
        noteZh:
          'FCF Yield = TTM 自由现金流 (OCF − CapEx) ÷ 总市值 × 100%。收益率越高代表估值越具现金流性价比；即便 AI 资本开支激增压低 FCF，该指标仍保持平滑可比。',
        noteEn:
          'FCF Yield = TTM Free Cash Flow (OCF − CapEx) ÷ Market Cap × 100%. Higher yield signals cheaper cash-flow valuation and stays smooth during CapEx spikes.',
        getStats: (c?: IndexValuationSummaryCard) => c?.fcf_yield_pct,
      };
    }
    if (fcfSubMode === 'agg_fcf') {
      return {
        data: charts.ttm_fcf_b,
        suffix: 'B',
        digits: 1,
        titleZh: `指数成分合计 TTM 自由现金流 ($B · ${basis === 'ex_financials' ? '剔除金融' : '全成分'}) 走势`,
        titleEn: `Aggregate Constituent TTM Free Cash Flow ($B · ${basis === 'ex_financials' ? 'Ex-Financials' : 'All Constituents'})`,
        noteZh:
          '直接展示三大指数成分公司过去 12 个月合计创造的真实自由现金流总额（单位：十亿美元，OCF − CapEx），直观反映企业现金创造能力与资本开支周期。',
        noteEn:
          'Total real Trailing 12-Month Free Cash Flow ($B, OCF − CapEx) generated across each index’s constituents, highlighting earnings-to-cash conversion and CapEx cycles.',
        getStats: (c?: IndexValuationSummaryCard) => c?.ttm_fcf,
      };
    }
    return {
      data: charts.p_fcf,
      suffix: 'x',
      digits: 2,
      titleZh: `P/FCF (市自由现金流率 · ${basis === 'ex_financials' ? '剔除金融' : '全成分'}) 历史走势对比`,
      titleEn: `P/FCF (Price to Free Cash Flow · ${basis === 'ex_financials' ? 'Ex-Financials' : 'All Constituents'}) Trends`,
      noteZh:
        'P/FCF = 聚合市值 ÷ 滚动12个月自由现金流 (经营现金流 OCF − 资本开支 CapEx)。资本开支大幅扩张周期会直接推高 P/FCF 倍数。',
      noteEn:
        'P/FCF = Aggregate Market Cap ÷ TTM Free Cash Flow (OCF − CapEx). Heavy CapEx investment cycles directly lift P/FCF multiples even as OCF grows.',
      getStats: (c?: IndexValuationSummaryCard) => c?.p_fcf,
    };
  }, [activeMetric, fcfSubMode, charts, basis]);

  const bandStats: MetricSummaryStats | undefined =
    bandIndex !== 'NONE' ? activeSeriesInfo.getStats(cardById[bandIndex]) : undefined;

  const formatTick = (v: number) => {
    if (activeSeriesInfo.suffix === 'B') return `$${Math.round(v)}B`;
    if (activeSeriesInfo.suffix === '%') return `${v.toFixed(1)}%`;
    return `${v.toFixed(1)}x`;
  };

  const renderMiniChart = (
    titleZh: string,
    titleEn: string,
    data: MultiIndexChartRow[],
    suffix: string,
    tabTarget: ActiveMetricTab
  ) => (
    <div className="rounded-xl p-4 bg-slate-50/75 dark:bg-[#081020]/90 border border-slate-200 dark:border-slate-800/90 flex flex-col">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h3 className="text-xs font-mono font-bold text-slate-900 dark:text-slate-100">
          {isZh ? titleZh : titleEn}
        </h3>
        <button
          type="button"
          onClick={() => onSelectMetric(tabTarget)}
          className="text-[11px] font-mono text-sky-600 dark:text-sky-400 hover:underline"
        >
          {t('放大查看 →', 'Expand →')}
        </button>
      </div>
      {data.length < 2 ? (
        <div className="h-[220px] flex items-center justify-center font-mono text-xs text-slate-500">
          {t('暂无数据', 'No data')}
        </div>
      ) : (
        <div className="h-[225px]">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} margin={{ top: 6, right: 10, bottom: 2, left: -6 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
              <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 10 }} minTickGap={40} />
              <YAxis
                stroke={axisStroke}
                tick={{ fontSize: 10 }}
                domain={['auto', 'auto']}
                tickFormatter={(v) =>
                  suffix === 'B' ? `$${Math.round(Number(v))}B` : `${Number(v).toFixed(1)}${suffix}`
                }
              />
              <Tooltip
                contentStyle={tooltipStyle}
                formatter={(val: any, name: string) => [
                  val !== null && val !== undefined
                    ? suffix === 'B'
                      ? `$${Number(val).toFixed(1)}B`
                      : `${Number(val).toFixed(2)}${suffix}`
                    : 'N/A',
                  name,
                ]}
              />
              <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
              {showNdx && (
                <Line
                  type="monotone"
                  dataKey="ndx"
                  name={t('纳指100 (NDX)', 'NDX')}
                  stroke={INDEX_COLORS.NDX}
                  strokeWidth={2}
                  dot={false}
                  connectNulls
                  isAnimationActive={false}
                />
              )}
              {showSpx && (
                <Line
                  type="monotone"
                  dataKey="spx"
                  name={t('标普500 (SPX)', 'SPX')}
                  stroke={INDEX_COLORS.SPX}
                  strokeWidth={2}
                  dot={false}
                  connectNulls
                  isAnimationActive={false}
                />
              )}
              {showDji && (
                <Line
                  type="monotone"
                  dataKey="dji"
                  name={t('道琼斯30 (DJI)', 'DJI')}
                  stroke={INDEX_COLORS.DJI}
                  strokeWidth={2}
                  dot={false}
                  connectNulls
                  isAnimationActive={false}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );

  return (
    <div className="space-y-6 mb-8">
      {/* Primary Valuation Trend Chart Section */}
      <section className="terminal-panel rounded-2xl p-5">
        <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {activeMetric === 'overview'
                ? t('三大指数五维估值全景走势 (PE · PS · PB · PCF · FCF)', 'All-in-One 5-Metric Valuation Overview (PE · PS · PB · PCF · FCF)')
                : isZh
                ? activeSeriesInfo.titleZh
                : activeSeriesInfo.titleEn}
            </h2>
            <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-0.5">
              {t(
                `周频同步历史序列 · 窗口 ${years === 0 ? '全部可用历史' : `近 ${years} 年`} · 严格基于美国 SEC EDGAR 10-K/10-Q/20-F 官方财报`,
                `Synchronized weekly series · ${years === 0 ? 'Full available history' : `${years}Y window`} · Strictly derived from official U.S. SEC EDGAR filings`
              )}
            </p>
          </div>

          {/* Metric Tabs */}
          <div className="flex flex-wrap gap-1.5">
            {TABS.map((tab) => {
              const active = activeMetric === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onSelectMetric(tab.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-mono transition-all flex items-center gap-1.5 border ${
                    active
                      ? 'bg-indigo-600 text-white border-indigo-500 font-bold shadow-md shadow-indigo-600/25'
                      : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  {tab.icon}
                  <span>{isZh ? tab.zh : tab.en}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Sub-Toolbar: Index Visibility Toggles + FCF Sub-Mode + Valuation Band Selector */}
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4 pb-3 border-b border-terminal-border">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-mono text-slate-500 uppercase">
              {t('显示指数:', 'INDICES:')}
            </span>
            <button
              type="button"
              onClick={() => setShowNdx((v) => !v)}
              className={`px-2.5 py-1 rounded text-xs font-mono font-semibold border transition-all flex items-center gap-1.5 ${
                showNdx
                  ? 'bg-sky-50 dark:bg-sky-950/60 border-sky-400 dark:border-sky-600 text-sky-800 dark:text-sky-300'
                  : 'bg-terminal-surface border-terminal-border text-slate-400 opacity-60'
              }`}
            >
              <span className="w-2 h-2 rounded-full bg-sky-400" />
              {t('纳斯达克100 (NDX)', 'Nasdaq 100 (NDX)')}
            </button>
            <button
              type="button"
              onClick={() => setShowSpx((v) => !v)}
              className={`px-2.5 py-1 rounded text-xs font-mono font-semibold border transition-all flex items-center gap-1.5 ${
                showSpx
                  ? 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-400 dark:border-emerald-600 text-emerald-800 dark:text-emerald-300'
                  : 'bg-terminal-surface border-terminal-border text-slate-400 opacity-60'
              }`}
            >
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
              {t('标普500 (SPX)', 'S&P 500 (SPX)')}
            </button>
            <button
              type="button"
              onClick={() => setShowDji((v) => !v)}
              className={`px-2.5 py-1 rounded text-xs font-mono font-semibold border transition-all flex items-center gap-1.5 ${
                showDji
                  ? 'bg-amber-50 dark:bg-amber-950/60 border-amber-400 dark:border-amber-600 text-amber-800 dark:text-amber-300'
                  : 'bg-terminal-surface border-terminal-border text-slate-400 opacity-60'
              }`}
            >
              <span className="w-2 h-2 rounded-full bg-amber-400" />
              {t('道琼斯30 (DJI)', 'Dow Jones 30 (DJI)')}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {activeMetric === 'fcf' && (
              <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80">
                {(
                  [
                    { id: 'p_fcf', zh: 'P/FCF 倍数', en: 'P/FCF' },
                    { id: 'fcf_yield', zh: 'FCF Yield (%)', en: 'FCF Yield %' },
                    { id: 'agg_fcf', zh: '合计 FCF ($B)', en: 'Agg FCF ($B)' },
                    { id: 'decomp', zh: 'OCF vs CapEx 拆解', en: 'OCF vs CapEx' },
                  ] as { id: FcfSubMode; zh: string; en: string }[]
                ).map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setFcfSubMode(m.id)}
                    className={`px-2.5 py-1 rounded text-[11px] font-mono font-semibold transition-all ${
                      fcfSubMode === m.id
                        ? 'bg-emerald-600 text-white shadow-sm'
                        : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                    }`}
                  >
                    {isZh ? m.zh : m.en}
                  </button>
                ))}
              </div>
            )}

            {activeMetric !== 'overview' && !(activeMetric === 'fcf' && fcfSubMode === 'decomp') && (
              <div className="flex items-center gap-1.5 text-xs font-mono">
                <span className="text-slate-500">{t('均值/±1σ 参考线:', 'Mean/±1σ Band:')}</span>
                <select
                  aria-label={t('选择均值与标准差参考线指数', 'Select index for Mean and ±1σ bands')}
                  value={bandIndex}
                  onChange={(e) => setBandIndex(e.target.value as ValuationIndexId | 'NONE')}
                  className="px-2 py-1 rounded bg-terminal-surface border border-terminal-border text-slate-800 dark:text-slate-200 text-xs font-mono focus:outline-none focus:border-indigo-500"
                >
                  <option value="NONE">{t('关闭', 'Off')}</option>
                  <option value="NDX">NDX</option>
                  <option value="SPX">SPX</option>
                  <option value="DJI">DJI</option>
                </select>
              </div>
            )}
          </div>
        </div>

        {/* VIEW 1: ALL-IN-ONE 5-METRIC OVERVIEW GRID */}
        {activeMetric === 'overview' ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
            {renderMiniChart('1) PE (TTM 市盈率)', '1) P/E (TTM)', charts.pe, 'x', 'pe')}
            {renderMiniChart('2) PS (TTM 市销率)', '2) P/S (TTM)', charts.ps, 'x', 'ps')}
            {renderMiniChart('3) PB (MRQ 市净率)', '3) P/B (MRQ)', charts.pb, 'x', 'pb')}
            {renderMiniChart('4) PCF (TTM 市现率)', '4) P/CF (TTM)', charts.pcf, 'x', 'pcf')}
            {renderMiniChart('5a) P/FCF (市自由现金流率)', '5a) P/FCF (TTM)', charts.p_fcf, 'x', 'fcf')}
            {renderMiniChart('5b) 合计 TTM 自由现金流 ($B)', '5b) Aggregate TTM FCF ($B)', charts.ttm_fcf_b, 'B', 'fcf')}
          </div>
        ) : activeMetric === 'fcf' && fcfSubMode === 'decomp' ? (
          /* VIEW 2: FCF DECOMPOSITION (OCF vs CAPEX vs FCF) */
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="text-xs text-slate-600 dark:text-slate-400">
                <strong className="text-emerald-700 dark:text-emerald-400">
                  {t('现金流与资本开支拆解：', 'Cash Flow & CapEx Decomposition: ')}
                </strong>
                {t(
                  '自由现金流 (FCF) = 经营现金流 (OCF) − 资本开支 (CapEx)。可直接观察近年 AI 基础设施资本开支激增如何影响各大指数的自由现金流留存率。',
                  'Free Cash Flow (FCF) = Operating Cash Flow (OCF) − CapEx. Directly observe how surging AI infrastructure CapEx shapes FCF conversion across each index.'
                )}
              </div>
              <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80">
                {(['NDX', 'SPX', 'DJI'] as ValuationIndexId[]).map((id) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setDecompIndex(id)}
                    className={`px-3 py-1 rounded text-xs font-mono font-bold transition-all ${
                      decompIndex === id
                        ? 'bg-sky-600 text-white'
                        : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                    }`}
                  >
                    {id}
                  </button>
                ))}
              </div>
            </div>

            {(charts.fcf_breakdown_by_index[decompIndex] || []).length < 2 ? (
              <div className="h-[370px] flex items-center justify-center font-mono text-xs text-slate-500">
                {t('暂无 FCF 拆解数据，请先同步真实数据。', 'No FCF decomposition history available.')}
              </div>
            ) : (
              <div className="h-[380px]">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={charts.fcf_breakdown_by_index[decompIndex] || []}
                    margin={{ top: 10, right: 16, bottom: 5, left: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={36} />
                    <YAxis
                      yAxisId="left"
                      stroke={axisStroke}
                      tick={{ fontSize: 11 }}
                      domain={['auto', 'auto']}
                      tickFormatter={(v) => `$${Math.round(Number(v))}B`}
                    />
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      stroke={axisStroke}
                      tick={{ fontSize: 11 }}
                      domain={['auto', 'auto']}
                      tickFormatter={(v) => `${Number(v).toFixed(1)}%`}
                    />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(val: any, name: string) => {
                        if (val === null || val === undefined) return ['N/A', name];
                        const isPct = name.includes('%');
                        return [isPct ? `${Number(val).toFixed(2)}%` : `$${Number(val).toFixed(1)}B`, name];
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px', fontFamily: 'monospace' }} />
                    <Area
                      yAxisId="left"
                      type="monotone"
                      dataKey="ocf_b"
                      name={`${decompIndex} ${t('经营现金流 OCF ($B)', 'TTM OCF ($B)')}`}
                      stroke="#38bdf8"
                      fill="#38bdf8"
                      fillOpacity={0.12}
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Area
                      yAxisId="left"
                      type="monotone"
                      dataKey="capex_b"
                      name={`${decompIndex} ${t('资本开支 CapEx ($B)', 'TTM CapEx ($B)')}`}
                      stroke="#f97316"
                      fill="#f97316"
                      fillOpacity={0.18}
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="fcf_b"
                      name={`${decompIndex} ${t('自由现金流 FCF ($B)', 'TTM FCF ($B)')}`}
                      stroke="#34d399"
                      strokeWidth={2.5}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="fcf_yield_pct"
                      name={`${decompIndex} ${t('FCF Yield (%, 右轴)', 'FCF Yield (%, Right)')}`}
                      stroke="#c084fc"
                      strokeDasharray="4 3"
                      strokeWidth={1.8}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        ) : (
          /* VIEW 3: PRIMARY MULTI-INDEX OVERLAY CHART */
          <div>
            <div className="text-xs text-slate-600 dark:text-slate-400 mb-3 bg-slate-50 dark:bg-[#081020] rounded-lg px-3 py-2 border border-slate-200 dark:border-slate-800/80">
              <strong className="text-sky-700 dark:text-sky-400">{t('口径说明：', 'Definition: ')}</strong>
              {isZh ? activeSeriesInfo.noteZh : activeSeriesInfo.noteEn}
            </div>

            {activeSeriesInfo.data.length < 2 ? (
              <div className="h-[370px] flex items-center justify-center font-mono text-xs text-slate-500">
                {t('暂无历史估值曲线数据，请先同步 SEC 财报与行情。', 'No valuation time series available. Please sync SEC & price data first.')}
              </div>
            ) : (
              <div className="h-[390px]">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={activeSeriesInfo.data} margin={{ top: 12, right: 18, bottom: 5, left: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={36} />
                    <YAxis
                      stroke={axisStroke}
                      tick={{ fontSize: 11 }}
                      domain={['auto', 'auto']}
                      tickFormatter={(v) => formatTick(Number(v))}
                    />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(val: any, name: string) => [
                        val !== null && val !== undefined
                          ? activeSeriesInfo.suffix === 'B'
                            ? `$${Number(val).toFixed(1)}B`
                            : `${Number(val).toFixed(activeSeriesInfo.digits)}${activeSeriesInfo.suffix}`
                          : 'N/A',
                        name,
                      ]}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px', fontFamily: 'monospace' }} />

                    {bandStats && bandStats.mean !== null && (
                      <ReferenceLine
                        y={bandStats.mean}
                        stroke={bandIndex !== 'NONE' ? INDEX_COLORS[bandIndex] : '#94a3b8'}
                        strokeDasharray="5 4"
                        strokeOpacity={0.75}
                        label={{
                          value: `${bandIndex} μ=${fmtVal(bandStats.mean, activeSeriesInfo.suffix, 1)}`,
                          fill: bandIndex !== 'NONE' ? INDEX_COLORS[bandIndex] : '#94a3b8',
                          fontSize: 10,
                          position: 'insideTopLeft',
                        }}
                      />
                    )}
                    {bandStats && bandStats.plus_1sd !== null && (
                      <ReferenceLine
                        y={bandStats.plus_1sd}
                        stroke="#f43f5e"
                        strokeDasharray="3 4"
                        strokeOpacity={0.6}
                        label={{
                          value: `${bandIndex} +1σ=${fmtVal(bandStats.plus_1sd, activeSeriesInfo.suffix, 1)}`,
                          fill: '#f43f5e',
                          fontSize: 10,
                          position: 'insideTopRight',
                        }}
                      />
                    )}
                    {bandStats && bandStats.minus_1sd !== null && (
                      <ReferenceLine
                        y={bandStats.minus_1sd}
                        stroke="#10b981"
                        strokeDasharray="3 4"
                        strokeOpacity={0.6}
                        label={{
                          value: `${bandIndex} -1σ=${fmtVal(bandStats.minus_1sd, activeSeriesInfo.suffix, 1)}`,
                          fill: '#10b981',
                          fontSize: 10,
                          position: 'insideBottomRight',
                        }}
                      />
                    )}

                    {showNdx && (
                      <Line
                        type="monotone"
                        dataKey="ndx"
                        name={t('纳斯达克100 (NDX)', 'Nasdaq 100 (NDX)')}
                        stroke={INDEX_COLORS.NDX}
                        strokeWidth={2.5}
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                    )}
                    {showSpx && (
                      <Line
                        type="monotone"
                        dataKey="spx"
                        name={t('标普500 (SPX)', 'S&P 500 (SPX)')}
                        stroke={INDEX_COLORS.SPX}
                        strokeWidth={2.5}
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                    )}
                    {showDji && (
                      <Line
                        type="monotone"
                        dataKey="dji"
                        name={t('道琼斯30 (DJI)', 'Dow Jones 30 (DJI)')}
                        stroke={INDEX_COLORS.DJI}
                        strokeWidth={2.4}
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}

            {/* Cross-Index Statistical Comparison Strip */}
            <div className="mt-4 overflow-x-auto rounded-xl border border-terminal-border">
              <table className="w-full text-xs font-mono">
                <thead className="bg-slate-100/90 dark:bg-[#091224] text-slate-600 dark:text-slate-400">
                  <tr>
                    <th className="text-left py-2 px-3">{t('指数', 'Index')}</th>
                    <th className="text-right py-2 px-3">{t('最新值', 'Latest')}</th>
                    <th className="text-right py-2 px-3">{t('1周变化', '1W Δ')}</th>
                    <th className="text-right py-2 px-3">{t('1月变化', '1M Δ')}</th>
                    <th className="text-right py-2 px-3">{t('1年变化', '1Y Δ')}</th>
                    <th className="text-right py-2 px-3">{t('区间均值', 'Mean')}</th>
                    <th className="text-right py-2 px-3">{t('中位数', 'Median')}</th>
                    <th className="text-right py-2 px-3">-1σ ~ +1σ</th>
                    <th className="text-right py-2 px-3">{t('最低 ~ 最高', 'Min ~ Max')}</th>
                    <th className="text-right py-2 px-3">{t('历史分位', 'Percentile')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-terminal-border bg-white/60 dark:bg-[#070d1b]/60">
                  {indices.map((card) => {
                    const st = activeSeriesInfo.getStats(card);
                    const sfx = activeSeriesInfo.suffix;
                    const dg = activeSeriesInfo.digits;
                    return (
                      <tr key={card.index_id} className="hover:bg-slate-100/60 dark:hover:bg-slate-800/30">
                        <td className="py-2 px-3 font-bold flex items-center gap-2 text-slate-900 dark:text-slate-100">
                          <span
                            className="w-2 h-2 rounded-full"
                            style={{ backgroundColor: INDEX_COLORS[card.index_id] }}
                          />
                          {isZh ? card.name_zh : card.name_en} ({card.index_id})
                        </td>
                        <td className="py-2 px-3 text-right font-bold text-slate-900 dark:text-white">
                          {sfx === 'B' && st?.latest !== null && st?.latest !== undefined
                            ? `$${st.latest.toFixed(1)}B`
                            : fmtVal(st?.latest, sfx, dg)}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-600 dark:text-slate-300">
                          {fmtDelta(st?.change_1w, sfx === 'B' ? 'B' : '', dg)}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-600 dark:text-slate-300">
                          {fmtDelta(st?.change_1m, sfx === 'B' ? 'B' : '', dg)}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-600 dark:text-slate-300">
                          {fmtDelta(st?.change_1y, sfx === 'B' ? 'B' : '', dg)}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-700 dark:text-slate-300">
                          {fmtVal(st?.mean, sfx, dg)}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-700 dark:text-slate-300">
                          {fmtVal(st?.median, sfx, dg)}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-500 dark:text-slate-400">
                          {st?.minus_1sd !== null && st?.minus_1sd !== undefined && st?.plus_1sd !== null && st?.plus_1sd !== undefined
                            ? `${st.minus_1sd.toFixed(1)} ~ ${st.plus_1sd.toFixed(1)}`
                            : 'N/A'}
                        </td>
                        <td className="py-2 px-3 text-right text-slate-500 dark:text-slate-400">
                          {st?.min_val !== null && st?.min_val !== undefined && st?.max_val !== null && st?.max_val !== undefined
                            ? `${st.min_val.toFixed(1)} ~ ${st.max_val.toFixed(1)}`
                            : 'N/A'}
                        </td>
                        <td className="py-2 px-3 text-right font-bold text-sky-700 dark:text-sky-400">
                          {st?.percentile !== null && st?.percentile !== undefined ? `${st.percentile.toFixed(1)}%` : 'N/A'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {/* Secondary Cross-Index Analytics Row: Valuation Spreads & Rebased Index Price */}
      <section className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        {/* Left: Cross-Index Valuation Spreads */}
        <div className="terminal-panel rounded-2xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-2">
              <GitCompare className="w-4 h-4 text-sky-500" />
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                {t('跨指数估值溢价 / 利差走势', 'Cross-Index Relative Valuation Spreads')}
              </h3>
            </div>
            <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 text-[11px] font-mono">
              <button
                type="button"
                onClick={() => setSpreadMode('pe')}
                className={`px-2 py-0.5 rounded font-semibold ${
                  spreadMode === 'pe' ? 'bg-sky-600 text-white' : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                PE {t('溢价', 'Spread')}
              </button>
              <button
                type="button"
                onClick={() => setSpreadMode('ps')}
                className={`px-2 py-0.5 rounded font-semibold ${
                  spreadMode === 'ps' ? 'bg-sky-600 text-white' : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                PS {t('溢价', 'Spread')}
              </button>
              <button
                type="button"
                onClick={() => setSpreadMode('fcfy')}
                className={`px-2 py-0.5 rounded font-semibold ${
                  spreadMode === 'fcfy' ? 'bg-sky-600 text-white' : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                FCF Yield {t('差', 'Diff')}
              </button>
            </div>
          </div>

          {charts.spreads.length < 2 ? (
            <div className="h-[260px] flex items-center justify-center font-mono text-xs text-slate-500">
              {t('暂无相对估值利差数据', 'No spread data available')}
            </div>
          ) : (
            <div className="h-[270px]">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={charts.spreads} margin={{ top: 8, right: 12, bottom: 2, left: -4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                  <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 10 }} minTickGap={38} />
                  <YAxis
                    stroke={axisStroke}
                    tick={{ fontSize: 10 }}
                    domain={['auto', 'auto']}
                    tickFormatter={(v) =>
                      spreadMode === 'fcfy' ? `${Number(v).toFixed(1)}%` : `${Number(v).toFixed(1)}x`
                    }
                  />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                  <ReferenceLine y={0} stroke={axisStroke} strokeDasharray="3 3" />
                  {spreadMode === 'pe' && (
                    <>
                      <Area
                        type="monotone"
                        dataKey="ndx_minus_spx_pe"
                        name={t('NDX − SPX PE 溢价 (x)', 'NDX − SPX P/E Premium (x)')}
                        stroke="#38bdf8"
                        fill="#38bdf8"
                        fillOpacity={0.16}
                        strokeWidth={2}
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="spx_minus_dji_pe"
                        name={t('SPX − DJI PE 溢价 (x)', 'SPX − DJI P/E Spread (x)')}
                        stroke="#f59e0b"
                        strokeWidth={2}
                        dot={false}
                        connectNulls
                        isAnimationActive={false}
                      />
                    </>
                  )}
                  {spreadMode === 'ps' && (
                    <Area
                      type="monotone"
                      dataKey="ndx_minus_spx_ps"
                      name={t('NDX − SPX PS 溢价 (x)', 'NDX − SPX P/S Premium (x)')}
                      stroke="#a855f7"
                      fill="#a855f7"
                      fillOpacity={0.18}
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                      isAnimationActive={false}
                    />
                  )}
                  {spreadMode === 'fcfy' && (
                    <Bar
                      dataKey="ndx_minus_spx_fcf_yield"
                      name={t('NDX − SPX FCF Yield 差 (%)', 'NDX − SPX FCF Yield Diff (%)')}
                      fill="#34d399"
                      fillOpacity={0.75}
                      isAnimationActive={false}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Right: Rebased Index Price Performance (=100) */}
        <div className="terminal-panel rounded-2xl p-5">
          <div className="flex items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-emerald-500" />
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                {t('三大指数点位归一化对比 (窗口起点 = 100)', 'Rebased Benchmark Index Price (Window Start = 100)')}
              </h3>
            </div>
            <span className="text-[11px] font-mono text-slate-500">^NDX · ^GSPC · ^DJI</span>
          </div>

          {charts.index_price_rebased.length < 2 ? (
            <div className="h-[260px] flex items-center justify-center font-mono text-xs text-slate-500">
              {t('暂无指数点位数据', 'No benchmark price history available')}
            </div>
          ) : (
            <div className="h-[270px]">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={charts.index_price_rebased} margin={{ top: 8, right: 12, bottom: 2, left: -4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                  <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 10 }} minTickGap={38} />
                  <YAxis stroke={axisStroke} tick={{ fontSize: 10 }} domain={['auto', 'auto']} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                  <ReferenceLine y={100} stroke={axisStroke} strokeDasharray="3 3" />
                  {showNdx && (
                    <Line
                      type="monotone"
                      dataKey="ndx"
                      name="NDX (^NDX)"
                      stroke={INDEX_COLORS.NDX}
                      strokeWidth={2.2}
                      dot={false}
                      connectNulls
                      isAnimationActive={false}
                    />
                  )}
                  {showSpx && (
                    <Line
                      type="monotone"
                      dataKey="spx"
                      name="SPX (^GSPC)"
                      stroke={INDEX_COLORS.SPX}
                      strokeWidth={2.2}
                      dot={false}
                      connectNulls
                      isAnimationActive={false}
                    />
                  )}
                  {showDji && (
                    <Line
                      type="monotone"
                      dataKey="dji"
                      name="DJI (^DJI)"
                      stroke={INDEX_COLORS.DJI}
                      strokeWidth={2.2}
                      dot={false}
                      connectNulls
                      isAnimationActive={false}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
