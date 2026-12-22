'use client';

import { equityCoverage } from './coverage';

import React, { useEffect, useMemo, useState } from 'react';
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
  Info,
  Landmark,
  Loader2,
  Scale,
  Search,
  Users,
} from 'lucide-react';
import {
  CftcContractCard,
  CftcHistoryPoint,
  CftcReportMode,
  EquityAggregateCftcPoint,
  PositioningRegime,
} from '../../types/positioning';
import { fetchCftcHistory } from '../../lib/positioningApi';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';

interface LeveragedFundsPanelProps {
  contracts: CftcContractCard[];
  equityAggregate: EquityAggregateCftcPoint[];
  defaultHistory: Record<string, CftcHistoryPoint[]>;
  lookbackDays: number;
  reportMode: CftcReportMode;
  assetFilter: string;
  onAssetFilterChange: (val: string) => void;
}

type CftcChartView = 'eq_aggregate' | 'single';
type SingleMetricMode = 'pct_oi' | 'net_contracts' | 'notional_b' | 'counterparties';

const QUICK_CFTC_PILLS = ['ES', 'NQ', 'RTY', 'YM', 'VX', 'ZN', 'ZT', 'ZB', 'GC', 'CL', 'HG', 'DXY', '6E', '6J', 'BTC'];

function fmtContracts(val: number | null | undefined, signed: boolean = true): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  const sign = signed && val > 0 ? '+' : '';
  if (Math.abs(val) >= 1_000_000) return `${sign}${(val / 1_000_000).toFixed(2)}M`;
  if (Math.abs(val) >= 10_000) return `${sign}${(val / 1_000).toFixed(1)}k`;
  return `${sign}${Math.round(val).toLocaleString('en-US')}`;
}

function fmtBillions(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  return `${val > 0 ? '+' : ''}$${val.toFixed(2)}B`;
}

function fmtSigned(val: number | null | undefined, suffix: string = '%', digits: number = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  return `${val > 0 ? '+' : ''}${val.toFixed(digits)}${suffix}`;
}

function regimeBadgeClass(regime: PositioningRegime): string {
  switch (regime) {
    case 'crowded_long':
      return 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-300 dark:border-amber-700/80';
    case 'bullish':
      return 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-700/80';
    case 'bearish':
      return 'bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-700/80';
    case 'crowded_short':
      return 'bg-rose-100 dark:bg-rose-950/80 text-rose-800 dark:text-rose-200 border-rose-400 dark:border-rose-700';
    case 'neutral':
      return 'bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/80';
    default:
      return 'bg-slate-100 dark:bg-slate-800 text-slate-500 border-slate-300 dark:border-slate-700';
  }
}

export const LeveragedFundsPanel: React.FC<LeveragedFundsPanelProps> = ({
  contracts,
  equityAggregate,
  defaultHistory,
  lookbackDays,
  reportMode,
  assetFilter,
  onAssetFilterChange,
}) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const latest = equityAggregate[equityAggregate.length - 1];
  // Insert an empty display separator when an entire report week is absent.
  const chartWeeks = useMemo(() => equityAggregate.flatMap<Partial<EquityAggregateCftcPoint>>((p, i) => {
    const previous = equityAggregate[i - 1];
    const weekMs = 7 * 24 * 60 * 60 * 1000;
    if (previous && Date.parse(p.report_date) - Date.parse(previous.report_date) >= 2 * weekMs) {
      return [{ report_date: '…', lev_funds_net_notional_b: null, asset_mgr_net_notional_b: null,
        spx_price: null }, p];
    }
    return [p];
  }), [equityAggregate]);
  const statLabel = (c: CftcContractCard) => c.stat_unit && c.samples_3y != null
    ? `${c.stat_unit === 'contracts' ? t('净合约数', 'Net contracts') : '%OI'} · n=${c.samples_3y}`
    : 'N/A';
  const [chartView, setChartView] = useState<CftcChartView>('eq_aggregate');
  const [selectedSymbol, setSelectedSymbol] = useState<string>('ES');
  const [singleMetric, setSingleMetric] = useState<SingleMetricMode>('pct_oi');
  const [showAggAssetMgr, setShowAggAssetMgr] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState<string>('');

  const [fetchedHistory, setFetchedHistory] = useState<Record<string, CftcHistoryPoint[]>>({});
  const [loadingSymbol, setLoadingSymbol] = useState<boolean>(false);

  useEffect(() => {
    setFetchedHistory({});
  }, [lookbackDays, reportMode, defaultHistory]);

  useEffect(() => {
    if (chartView !== 'single') return;
    if (defaultHistory[selectedSymbol] || fetchedHistory[selectedSymbol]) return;
    let cancelled = false;
    setLoadingSymbol(true);
    fetchCftcHistory(selectedSymbol, lookbackDays, reportMode)
      .then((res) => {
        if (!cancelled) {
          setFetchedHistory((prev) => ({ ...prev, [selectedSymbol]: res.history || [] }));
        }
      })
      .catch((err) => {
        console.error('Failed to fetch CFTC contract history:', err);
      })
      .finally(() => {
        if (!cancelled) setLoadingSymbol(false);
      });
    return () => {
      cancelled = true;
    };
  }, [chartView, selectedSymbol, defaultHistory, fetchedHistory, lookbackDays, reportMode]);

  const cardBySymbol = useMemo(() => {
    const map: Record<string, CftcContractCard> = {};
    contracts.forEach((c) => {
      map[c.symbol] = c;
    });
    return map;
  }, [contracts]);

  const activeCard = cardBySymbol[selectedSymbol] || contracts[0] || null;
  const activeHistory = defaultHistory[selectedSymbol] || fetchedHistory[selectedSymbol] || [];

  const filteredContracts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return contracts.filter((c) => {
      if (assetFilter !== 'all' && c.asset_class !== assetFilter) return false;
      if (!q) return true;
      return (
        c.symbol.toLowerCase().includes(q) ||
        c.name_zh.toLowerCase().includes(q) ||
        c.name_en.toLowerCase().includes(q) ||
        c.cftc_code.toLowerCase().includes(q)
      );
    });
  }, [contracts, assetFilter, searchQuery]);

  const handleSelectRow = (sym: string) => {
    setSelectedSymbol(sym);
    setChartView('single');
  };

  const gridStroke = isDark ? '#1e293b' : '#e2e8f0';
  const axisStroke = isDark ? '#64748b' : '#475569';
  const tooltipStyle = {
    backgroundColor: isDark ? '#091122' : '#ffffff',
    borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
    borderRadius: '10px',
    fontSize: '12px',
    fontFamily: 'monospace',
  };

  return (
    <section className="space-y-5 mb-8">
      {/* Section Heading */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Landmark className="w-5 h-5 text-sky-500" />
            {t('二、U.S. CFTC 官方杠杆基金 (Leveraged Funds) 与管理基金净仓位', '2. Official U.S. CFTC Leveraged Funds & Managed Money Net Positioning')}
          </h2>
          <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-0.5">
            {t(
              '100% 美国商品期货交易委员会 (CFTC) 官方 Socrata API 监管周报：金融期货取 TFF 杠杆基金，大宗商品取 Disaggregated 管理基金 (CTA/商品对冲基金)',
              '100% Official U.S. CFTC Socrata API Weekly COT: TFF Leveraged Funds (Financials) & Disaggregated Managed Money (Commodities)'
            )}
          </p>
        </div>
        <span className="self-start md:self-auto px-2.5 py-1 rounded text-[11px] font-mono bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-300 dark:border-sky-800/70">
          {reportMode === 'futures_only'
            ? t('当前口径：仅期货 (gpe5-46if / 72hh-3qpy)', 'Scope: Futures Only (gpe5-46if / 72hh-3qpy)')
            : t('当前口径：期货+期权合并 (yw9f-hn96 / kh3c-gbw2)', 'Scope: Futures & Options Combined (yw9f-hn96 / kh3c-gbw2)')}
        </span>
      </div>

      {/* Main CFTC Historical Chart Panel */}
      <div className="terminal-panel rounded-2xl p-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-4">
          {/* View Mode Toggle: Equity Aggregate vs Single Contract */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 font-mono text-xs">
              <button
                type="button"
                onClick={() => setChartView('eq_aggregate')}
                className={`px-3 py-1.5 rounded-md font-bold transition-all ${
                  chartView === 'eq_aggregate'
                    ? 'bg-sky-600 text-white shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {t('美股四大指合计 ($B)', 'US Equity Aggregate ($B)')}
              </button>
              <button
                type="button"
                onClick={() => setChartView('single')}
                className={`px-3 py-1.5 rounded-md font-bold transition-all ${
                  chartView === 'single'
                    ? 'bg-sky-600 text-white shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {t(`单品种深度走势 (${selectedSymbol})`, `Single Contract (${selectedSymbol})`)}
              </button>
            </div>

            {chartView === 'eq_aggregate' && (
              <button
                type="button"
                onClick={() => setShowAggAssetMgr((v) => !v)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-mono border transition-colors ${
                  showAggAssetMgr
                    ? 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-400 dark:border-emerald-600 text-emerald-700 dark:text-emerald-300 font-semibold'
                    : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400'
                }`}
              >
                {t('对比资管机构 ($B)', 'Compare Asset Mgrs ($B)')}
              </button>
            )}

            {chartView === 'single' && (
              <div className="flex flex-wrap items-center gap-1 font-mono text-[11px]">
                {(
                  [
                    { id: 'pct_oi', zh: '净持仓 %OI', en: 'Net % OI' },
                    { id: 'net_contracts', zh: '净合约张数', en: 'Net Contracts' },
                    { id: 'notional_b', zh: '净名义 ($B)', en: 'Net Notional $B' },
                    { id: 'counterparties', zh: '多空对手盘拆解', en: 'Counterparties' },
                  ] as const
                ).map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setSingleMetric(m.id)}
                    className={`px-2.5 py-1 rounded border transition-colors ${
                      singleMetric === m.id
                        ? 'bg-amber-600 text-white border-amber-500 font-bold'
                        : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                    }`}
                  >
                    {isZh ? m.zh : m.en}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Quick Contract Pills (auto-switch into single view) */}
          <div className="flex flex-wrap items-center gap-1">
            {QUICK_CFTC_PILLS.map((sym) => {
              const active = chartView === 'single' && selectedSymbol === sym;
              return (
                <button
                  key={sym}
                  type="button"
                  onClick={() => handleSelectRow(sym)}
                  className={`px-2 py-0.5 rounded text-[11px] font-mono font-bold border transition-colors ${
                    active
                      ? 'bg-sky-600 text-white border-sky-500'
                      : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  {sym}
                </button>
              );
            })}
          </div>
        </div>

        {/* Single Contract Provenance & Basis-Trade Context Bar */}
        {chartView === 'single' && activeCard && (
          <div className="mb-4 space-y-2">
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 p-3 rounded-xl bg-slate-50/90 dark:bg-[#070e1d]/90 border border-terminal-border font-mono text-xs">
              <div>
                <div className="text-[10px] text-slate-500">
                  {isZh ? activeCard.name_zh : activeCard.name_en} · #{activeCard.cftc_code}
                </div>
                <div className="font-bold text-slate-900 dark:text-slate-100 mt-0.5">
                  {isZh ? activeCard.focus_group_label_zh.split(' ')[0] : activeCard.focus_group_label_en}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('净合约 / 周变动', 'Net / WoW')}</div>
                <div className="font-bold text-slate-900 dark:text-slate-100 mt-0.5">
                  <span className={!activeCard.focus_net ? 'text-slate-500' : activeCard.focus_net > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}>
                    {fmtContracts(activeCard.focus_net)}
                  </span>
                  <span className="text-[10px] text-slate-500 ml-1">({fmtContracts(activeCard.wow_change_net)})</span>
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('多头 / 空头合约', 'Long / Short')}</div>
                <div className="font-semibold text-slate-700 dark:text-slate-300 mt-0.5">
                  {fmtContracts(activeCard.focus_long, false)} / {fmtContracts(activeCard.focus_short, false)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('净占比 %OI / 名义', 'Net %OI / $B')}</div>
                <div className="font-bold text-sky-700 dark:text-sky-400 mt-0.5">
                  {fmtSigned(activeCard.focus_pct_oi_net, '%', 1)} · {fmtBillions(activeCard.est_notional_b)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('3Y 分位 / Z-Score', '3Y Pct / Z')} · {statLabel(activeCard)}</div>
                <div className="font-bold text-amber-700 dark:text-amber-400 mt-0.5">
                  {activeCard.percentile_3y !== null ? `${activeCard.percentile_3y.toFixed(1)}%` : 'N/A'} /{' '}
                  {activeCard.zscore_3y !== null ? fmtSigned(activeCard.zscore_3y, '', 2) : 'N/A'}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">
                  {activeCard.report_type === 'tff' ? t('对手盘：资管净头寸', 'Asset Mgr Net') : t('对手盘：产业商净头寸', 'Prod/Merc Net')}
                </div>
                <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                  {fmtContracts(activeCard.asset_mgr_net)}{' '}
                  {activeCard.traders_long !== null && activeCard.traders_short !== null && (
                    <span className="text-[10px] text-slate-500">
                      ({activeCard.traders_long}L/{activeCard.traders_short}S {t('家', 'firms')})
                    </span>
                  )}
                </div>
              </div>
            </div>

            {(activeCard.note_zh || activeCard.note_en) && (
              <div className="px-3.5 py-2 rounded-lg bg-sky-50/70 dark:bg-sky-950/25 border border-sky-200 dark:border-sky-900/50 text-xs text-sky-900 dark:text-sky-200 flex items-start gap-2">
                <Info className="w-4 h-4 text-sky-500 shrink-0 mt-0.5" />
                <span>{isZh ? activeCard.note_zh : activeCard.note_en}</span>
              </div>
            )}
          </div>
        )}

        {chartView === 'eq_aggregate' && latest && (
          <div className="font-mono text-xs text-slate-600 dark:text-slate-300">
            {latest.report_date} · {t('杠杆基金', 'Lev Funds')} {fmtBillions(latest.lev_funds_net_notional_b)}
            {' '}{equityCoverage(latest.lev_missing, isZh)}
            {showAggAssetMgr && <> · {t('资管', 'Asset managers')} {fmtBillions(latest.asset_mgr_net_notional_b)}
              {' '}{equityCoverage(latest.asset_mgr_missing, isZh)}</>}
          </div>
        )}
        {/* Chart Area */}
        <div className="h-[340px] w-full">
          {chartView === 'eq_aggregate' ? (
            equityAggregate.length === 0 ? (
              <div className="h-full flex items-center justify-center font-mono text-xs text-slate-500">
                {t('暂无 CFTC 美股杠杆基金历史数据。', 'No CFTC Equity Leveraged Funds history available.')}
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartWeeks} margin={{ top: 10, right: 16, left: 4, bottom: 5 }}>
                  <defs>
                    <linearGradient id="levFundsAggGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.03} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                  <XAxis dataKey="report_date" stroke={axisStroke} tick={{ fontSize: 10, fontFamily: 'monospace' }} minTickGap={28} />
                  <YAxis
                    yAxisId="left"
                    stroke={axisStroke}
                    tick={{ fontSize: 10, fontFamily: 'monospace' }}
                    tickFormatter={(v) => `$${v}B`}
                  />
                  <YAxis
                    yAxisId="right"
                    orientation="right"
                    domain={['auto', 'auto']}
                    stroke="#f59e0b"
                    tick={{ fontSize: 10, fontFamily: 'monospace' }}
                  />
                  <Tooltip
                    filterNull={false}
                    content={({ active, payload }) => {
                      const p = payload?.[0]?.payload as EquityAggregateCftcPoint | undefined;
                      if (!active || !p) return null;
                      return (
                        <div style={tooltipStyle} className="border p-2 text-slate-800 dark:text-slate-200">
                          <strong>{p.report_date}</strong>
                          <div>{t('杠杆基金', 'Lev Funds')} {fmtBillions(p.lev_funds_net_notional_b)}
                            {' '}{equityCoverage(p.lev_missing, isZh)}</div>
                          {showAggAssetMgr && <div>{t('资管', 'Asset managers')} {fmtBillions(p.asset_mgr_net_notional_b)}
                            {' '}{equityCoverage(p.asset_mgr_missing, isZh)}</div>}
                          <div>ES {p.spx_price?.toFixed(1) ?? 'N/A'}</div>
                        </div>
                      );
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                  <ReferenceLine yAxisId="left" y={0} stroke={isDark ? '#64748b' : '#94a3b8'} strokeWidth={1.2} />
                  <Area
                    yAxisId="left"
                    type="monotone"
                    dataKey="lev_funds_net_notional_b"
                    name={t('杠杆基金美股净敞口 ($B)', 'Leveraged Funds Equity Net ($B)')}
                    stroke="#38bdf8"
                    strokeWidth={2.2}
                    fill="url(#levFundsAggGrad)"
                    dot={false}
                    connectNulls={false}
                  />
                  {showAggAssetMgr && (
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="asset_mgr_net_notional_b"
                      name={t('资产管理机构净敞口 ($B)', 'Asset Managers Net ($B)')}
                      stroke="#10b981"
                      strokeWidth={1.8}
                      dot={false}
                      connectNulls={false}
                    />
                  )}
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="spx_price"
                    name={t('标普500 期货 (ES)', 'E-mini S&P 500 (ES)')}
                    stroke="#f59e0b"
                    strokeWidth={1.6}
                    dot={false}
                    connectNulls={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            )
          ) : loadingSymbol ? (
            <div className="h-full flex items-center justify-center font-mono text-xs text-slate-500 gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-sky-500" />
              {t(`正在加载 ${selectedSymbol} CFTC 官方周报序列...`, `Loading ${selectedSymbol} CFTC weekly series...`)}
            </div>
          ) : activeHistory.length === 0 ? (
            <div className="h-full flex items-center justify-center font-mono text-xs text-slate-500">
              {t('该品种暂无 CFTC 历史记录。', 'No CFTC history available for this contract.')}
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={activeHistory} margin={{ top: 10, right: 16, left: 4, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                <XAxis dataKey="report_date" stroke={axisStroke} tick={{ fontSize: 10, fontFamily: 'monospace' }} minTickGap={28} />
                <YAxis
                  yAxisId="left"
                  stroke={axisStroke}
                  tick={{ fontSize: 10, fontFamily: 'monospace' }}
                  tickFormatter={(v) => {
                    const n = Number(v);
                    if (singleMetric === 'pct_oi') return `${n}%`;
                    if (singleMetric === 'notional_b') return `$${n}B`;
                    return fmtContracts(n, false);
                  }}
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  domain={['auto', 'auto']}
                  stroke="#f59e0b"
                  tick={{ fontSize: 10, fontFamily: 'monospace' }}
                />
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(val: any, name: string) => {
                    if (val === null || val === undefined) return ['N/A', name];
                    const n = Number(val);
                    if (name.includes('价格') || name.includes('Price')) return [n.toFixed(n < 2 ? 4 : 2), name];
                    if (singleMetric === 'pct_oi') return [`${n > 0 ? '+' : ''}${n.toFixed(2)}%`, name];
                    if (singleMetric === 'notional_b') return [`${n > 0 ? '+' : ''}$${n.toFixed(2)}B`, name];
                    return [fmtContracts(n, true), name];
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                <ReferenceLine yAxisId="left" y={0} stroke={isDark ? '#64748b' : '#94a3b8'} strokeWidth={1.2} />

                {singleMetric === 'pct_oi' && (
                  <Area
                    yAxisId="left"
                    type="monotone"
                    dataKey="focus_pct_oi_net"
                    name={t('净仓位占未平仓比例 (% OI)', 'Net Positioning (% OI)')}
                    stroke="#38bdf8"
                    strokeWidth={2.2}
                    fill="#38bdf8"
                    fillOpacity={0.18}
                    dot={false}
                    connectNulls={false}
                  />
                )}
                {singleMetric === 'net_contracts' && (
                  <Bar
                    yAxisId="left"
                    dataKey="focus_net"
                    name={t('净持仓合约张数', 'Net Contracts')}
                    fill="#38bdf8"
                    fillOpacity={0.75}
                  />
                )}
                {singleMetric === 'notional_b' && (
                  <Area
                    yAxisId="left"
                    type="monotone"
                    dataKey="est_notional_b"
                    name={t('估算净名义敞口 ($B)', 'Est. Net Notional ($B)')}
                    stroke="#10b981"
                    strokeWidth={2.2}
                    fill="#10b981"
                    fillOpacity={0.18}
                    dot={false}
                    connectNulls={false}
                  />
                )}
                {singleMetric === 'counterparties' && (
                  <>
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="focus_net"
                      name={activeCard?.report_type === 'tff' ? t('杠杆基金净头寸', 'Leveraged Funds Net') : t('管理基金 (CTA) 净头寸', 'Managed Money Net')}
                      stroke="#38bdf8"
                      strokeWidth={2.2}
                      dot={false}
                      connectNulls={false}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="asset_mgr_net"
                      name={activeCard?.report_type === 'tff' ? t('资产管理机构净头寸', 'Asset Managers Net') : t('产业商净头寸', 'Producers/Merchants Net')}
                      stroke="#10b981"
                      strokeWidth={1.8}
                      dot={false}
                      connectNulls={false}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="dealer_net"
                      name={activeCard?.report_type === 'tff' ? t('做市商/银行净头寸', 'Dealers Net') : t('互换交易商净头寸', 'Swap Dealers Net')}
                      stroke="#a855f7"
                      strokeWidth={1.5}
                      strokeDasharray="3 3"
                      dot={false}
                      connectNulls={false}
                    />
                  </>
                )}

                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="underlying_price"
                  name={t('标的期货周二收盘价', 'Futures Price')}
                  stroke="#f59e0b"
                  strokeWidth={1.5}
                  dot={false}
                  connectNulls={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* Full 24-Contract Cross-Asset CFTC Table */}
      <div className="terminal-panel rounded-2xl p-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2">
            <Users className="w-4 h-4 text-sky-500" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              {t('全市场 24 品种 CFTC 杠杆基金 & 管理基金净仓位明细 (点击行查看走势与对手盘)', '24-Contract Official CFTC Leveraged Funds & Managed Money Ledger (Click Row to Inspect)')}
            </h3>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={t('筛选代码/名称...', 'Filter symbol/name...')}
                className="pl-7 pr-2.5 py-1 text-xs font-mono rounded-md bg-terminal-surface border border-terminal-border text-slate-800 dark:text-slate-200 focus:outline-none focus:border-sky-500 w-40"
              />
            </div>

            <div className="flex flex-wrap gap-1 font-mono text-xs">
              {[
                { id: 'all', zh: '全部 (24)', en: 'All (24)' },
                { id: 'equities', zh: '美股指 (5)', en: 'Equities (5)' },
                { id: 'rates', zh: '美债利率 (6)', en: 'Rates (6)' },
                { id: 'commodities', zh: '商品/CTA (5)', en: 'Commod (5)' },
                { id: 'fx', zh: '外汇/BTC (8)', en: 'FX/BTC (8)' },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onAssetFilterChange(tab.id)}
                  className={`px-2.5 py-1 rounded-md border transition-colors ${
                    assetFilter === tab.id
                      ? 'bg-sky-600 text-white border-sky-500 font-bold'
                      : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  {isZh ? tab.zh : tab.en}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse font-mono text-xs">
            <thead>
              <tr className="border-b border-terminal-border text-[10px] uppercase tracking-wider text-slate-500">
                <th className="py-2 pr-3">{t('品种 / 统计组', 'Contract / Group')}</th>
                <th className="py-2 px-2 text-right">{t('净持仓 (张)', 'Net Contracts')}</th>
                <th className="py-2 px-2 text-right">{t('周变动 (WoW)', 'WoW Δ')}</th>
                <th className="py-2 px-2 text-right">{t('4周变动', '4W Δ')}</th>
                <th className="py-2 px-3 w-40">{t('净占比 (% OI)', 'Net % of OI')}</th>
                <th className="py-2 px-2 text-right">{t('净名义 ($B)', 'Est. Notional')}</th>
                <th className="py-2 px-2 text-right">{t('3Y Z值 / 分位', '3Y Z / Pct')}</th>
                <th className="py-2 px-2 text-right">{t('资管/产业对手盘', 'Counterparty Net')}</th>
                <th className="py-2 pl-2 text-right">{t('拥挤度状态', 'Regime')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border/60">
              {filteredContracts.map((c) => {
                const isSel = chartView === 'single' && selectedSymbol === c.symbol;
                const pctOi = c.focus_pct_oi_net;
                const barW = pctOi !== null ? Math.min(50, (Math.abs(pctOi) / 50) * 50) : 0;
                return (
                  <tr
                    key={c.symbol}
                    onClick={() => handleSelectRow(c.symbol)}
                    className={`cursor-pointer transition-colors ${
                      isSel
                        ? 'bg-sky-50/90 dark:bg-sky-950/30'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-900/50'
                    }`}
                  >
                    <td className="py-2.5 pr-3">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900 dark:text-slate-100 w-9">{c.symbol}</span>
                        <div className="min-w-0">
                          <div className="text-[11px] text-slate-800 dark:text-slate-200 truncate max-w-[175px]">
                            {isZh ? c.name_zh.replace(/\s*\([^)]*\)$/, '') : c.name_en.replace(/\s*\([^)]*\)$/, '')}
                          </div>
                          <div className="text-[10px] text-slate-500">
                            {c.focus_group === 'leveraged_funds' ? t('杠杆基金', 'Lev Funds') : t('管理基金/CTA', 'Managed Money')} · #{c.cftc_code}
                          </div>
                        </div>
                      </div>
                    </td>
                    <td
                      className={`py-2.5 px-2 text-right font-bold whitespace-nowrap ${
                        c.focus_net === null
                          ? 'text-slate-400'
                          : c.focus_net >= 0
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {fmtContracts(c.focus_net)}
                    </td>
                    <td
                      className={`py-2.5 px-2 text-right whitespace-nowrap ${
                        !c.wow_change_net ? 'text-slate-500' : c.wow_change_net > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {fmtContracts(c.wow_change_net)}
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap text-slate-600 dark:text-slate-400">
                      {fmtContracts(c.change_4w_net)}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2">
                        <div className="relative flex-1 h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                          <div className="absolute left-1/2 top-0 bottom-0 w-[1px] bg-slate-400 dark:bg-slate-600 z-10" />
                          {pctOi !== null && (
                            <div
                              className={`absolute top-0 bottom-0 rounded-sm ${pctOi >= 0 ? 'bg-sky-500' : 'bg-rose-500'}`}
                              style={{
                                left: pctOi >= 0 ? '50%' : `${50 - barW}%`,
                                width: `${barW}%`,
                              }}
                            />
                          )}
                        </div>
                        <span className="w-12 text-right font-semibold text-slate-800 dark:text-slate-200">
                          {fmtSigned(pctOi, '%', 1)}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap font-semibold text-slate-800 dark:text-slate-200">
                      {fmtBillions(c.est_notional_b)}
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap">
                      <span className="text-slate-700 dark:text-slate-300">
                        {c.zscore_3y !== null ? fmtSigned(c.zscore_3y, '', 2) : 'N/A'}
                        <small className="ml-1">{statLabel(c)}</small>
                      </span>
                      <span className="text-slate-400 mx-1">/</span>
                      <span className="font-bold text-amber-700 dark:text-amber-400">
                        {c.percentile_3y !== null ? `${c.percentile_3y.toFixed(0)}%` : 'N/A'}
                      </span>
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap text-slate-600 dark:text-slate-400">
                      {fmtContracts(c.asset_mgr_net)}
                    </td>
                    <td className="py-2.5 pl-2 text-right whitespace-nowrap">
                      <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold border ${regimeBadgeClass(c.regime)}`}>
                        {isZh ? c.regime_label_zh.split(' ')[0] : c.regime_label_en.split(' (')[0]}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="mt-3 pt-3 border-t border-terminal-border flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-500 dark:text-slate-400">
          <div className="flex items-center gap-1.5">
            <Scale className="w-3.5 h-3.5 text-sky-500" />
            {t(
              '提示：美债 (ZT/ZF/ZN/ZB/UB) 与 BTC 杠杆基金净空头包含大量现货-期货基差套利头寸；商品类显示 CFTC 分项报告中管理基金 (Managed Money / CTA) 官方头寸。',
              'Note: UST (ZT/ZF/ZN/ZB/UB) & BTC Leveraged Funds shorts embed Cash-Futures Basis Trades; Commodities report official CFTC Disaggregated Managed Money (CTA/HF).'
            )}
          </div>
          <span>U.S. CFTC Socrata Open Data</span>
        </div>
      </div>
    </section>
  );
};
