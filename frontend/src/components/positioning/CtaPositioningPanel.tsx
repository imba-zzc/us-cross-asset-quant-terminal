'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
  ExternalLink,
  GitBranch,
  Layers,
  Loader2,
  Radar,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  BenchmarkCtaEtfCard,
  CftcReportMode,
  CtaContractCard,
  CtaHistoryPoint,
  SimplifyCtaBook,
} from '../../types/positioning';
import { fetchCtaHistory } from '../../lib/positioningApi';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';

interface CtaPositioningPanelProps {
  compositeCard: CtaContractCard | null;
  contracts: CtaContractCard[];
  defaultHistory: Record<string, CtaHistoryPoint[]>;
  simplifyBook: SimplifyCtaBook | null;
  benchmarkEtfs: BenchmarkCtaEtfCard[];
  lookbackDays: number;
  reportMode: CftcReportMode;
  assetFilter: string;
  onAssetFilterChange: (val: string) => void;
}

const QUICK_CTA_PILLS = ['US_EQ_COMP', 'ES', 'NQ', 'RTY', 'YM', 'ZN', 'ZB', 'GC', 'CL', 'HG', 'DXY', '6E', '6J'];

function fmtPrice(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  if (Math.abs(val) < 1) return val.toFixed(5);
  if (Math.abs(val) < 20) return val.toFixed(3);
  if (Math.abs(val) < 1000) return val.toFixed(2);
  return val.toLocaleString('en-US', { maximumFractionDigits: 2 });
}

function fmtSigned(val: number | null | undefined, suffix: string = '%', digits: number = 1): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  return `${val > 0 ? '+' : ''}${val.toFixed(digits)}${suffix}`;
}

function posColorClass(val: number | null | undefined): string {
  if (val === null || val === undefined) return 'text-slate-400';
  if (val >= 50) return 'text-emerald-600 dark:text-emerald-400';
  if (val >= 15) return 'text-sky-600 dark:text-sky-400';
  if (val <= -50) return 'text-rose-600 dark:text-rose-400';
  if (val <= -15) return 'text-amber-600 dark:text-amber-400';
  return 'text-slate-700 dark:text-slate-300';
}

export const CtaPositioningPanel: React.FC<CtaPositioningPanelProps> = ({
  compositeCard,
  contracts,
  defaultHistory,
  simplifyBook,
  benchmarkEtfs,
  lookbackDays,
  reportMode,
  assetFilter,
  onAssetFilterChange,
}) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [selectedSymbol, setSelectedSymbol] = useState<string>('US_EQ_COMP');
  const [showPriceOverlay, setShowPriceOverlay] = useState<boolean>(true);
  const [showSubSignals, setShowSubSignals] = useState<boolean>(false);
  const [showCftcOverlay, setShowCftcOverlay] = useState<boolean>(false);

  const [fetchedHistory, setFetchedHistory] = useState<Record<string, CtaHistoryPoint[]>>({});
  const [loadingSymbol, setLoadingSymbol] = useState<boolean>(false);

  // A new dashboard snapshot also invalidates on-demand history.
  useEffect(() => {
    setFetchedHistory({});
  }, [lookbackDays, reportMode, defaultHistory]);

  // Fetch non-preloaded CTA symbol history on demand
  useEffect(() => {
    if (defaultHistory[selectedSymbol] || fetchedHistory[selectedSymbol]) return;
    let cancelled = false;
    setLoadingSymbol(true);
    fetchCtaHistory(selectedSymbol, lookbackDays, reportMode)
      .then((res) => {
        if (!cancelled) {
          setFetchedHistory((prev) => ({ ...prev, [selectedSymbol]: res.history || [] }));
        }
      })
      .catch((err) => {
        console.error('Failed to fetch CTA contract history:', err);
      })
      .finally(() => {
        if (!cancelled) setLoadingSymbol(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSymbol, defaultHistory, fetchedHistory, lookbackDays, reportMode]);

  const cardBySymbol = useMemo(() => {
    const map: Record<string, CtaContractCard> = {};
    if (compositeCard) map[compositeCard.symbol] = compositeCard;
    contracts.forEach((c) => {
      map[c.symbol] = c;
    });
    return map;
  }, [compositeCard, contracts]);

  const activeCard = cardBySymbol[selectedSymbol] || compositeCard || contracts[0] || null;
  const activeHistory = defaultHistory[selectedSymbol] || fetchedHistory[selectedSymbol] || [];

  const filteredContracts = useMemo(() => {
    if (assetFilter === 'all') return contracts;
    return contracts.filter((c) => c.asset_class === assetFilter);
  }, [contracts, assetFilter]);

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
            <Radar className="w-5 h-5 text-amber-500" />
            {t('一、CTA 实时仓位、历史走势与未来一周资金流推演', '1. Systematic CTA Live Positioning, History & 1W Flow Scenarios')}
          </h2>
          <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-0.5">
            {t(
              '基于 Yahoo Finance 真实期货实时/日线行情的多周期趋势跟踪 + 波动率目标缩放模型（模型推算，附 Simplify CTA 实盘持仓与 DBMF/KMLM 基准交叉验证）',
              'Multi-horizon trend-following + vol-targeting model computed strictly on real live Yahoo Futures OHLCV (model-derived, validated vs Simplify CTA book & DBMF/KMLM)'
            )}
          </p>
        </div>
        <span className="self-start md:self-auto px-2.5 py-1 rounded text-[11px] font-mono bg-amber-50 dark:bg-amber-950/50 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800/70">
          {t('量纲：-100% (满仓空) ↔ 0% (空仓) ↔ +100% (满仓多)', 'Scale: -100% (Max Short) ↔ 0% (Flat) ↔ +100% (Max Long)')}
        </span>
      </div>

      {/* Main CTA Chart + 1W Scenario Simulator Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Left 8 Cols: CTA Historical Trend & Dual-Axis Overlay */}
        <div className="xl:col-span-8 terminal-panel rounded-2xl p-5 flex flex-col">
          {/* Quick Contract Pills */}
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {QUICK_CTA_PILLS.map((sym) => {
                const active = selectedSymbol === sym;
                const label = sym === 'US_EQ_COMP' ? t('美股综合 CTA', 'US Eq Comp') : sym;
                return (
                  <button
                    key={sym}
                    type="button"
                    onClick={() => setSelectedSymbol(sym)}
                    className={`px-2.5 py-1 rounded-md text-xs font-mono font-bold transition-all border ${
                      active
                        ? 'bg-amber-600 text-white border-amber-500 shadow-sm'
                        : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>

            {/* Chart Overlay Toggles */}
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono">
              <button
                type="button"
                onClick={() => setShowPriceOverlay((v) => !v)}
                className={`px-2 py-1 rounded border transition-colors ${
                  showPriceOverlay
                    ? 'bg-sky-50 dark:bg-sky-950/60 border-sky-400 dark:border-sky-600 text-sky-700 dark:text-sky-300 font-semibold'
                    : 'border-terminal-border text-slate-500'
                }`}
              >
                {t('价格叠加', 'Price')}
              </button>
              <button
                type="button"
                onClick={() => setShowSubSignals((v) => !v)}
                className={`px-2 py-1 rounded border transition-colors ${
                  showSubSignals
                    ? 'bg-purple-50 dark:bg-purple-950/60 border-purple-400 dark:border-purple-600 text-purple-700 dark:text-purple-300 font-semibold'
                    : 'border-terminal-border text-slate-500'
                }`}
              >
                {t('短/中/长周期', 'Fast/Med/Slow')}
              </button>
              <button
                type="button"
                onClick={() => setShowCftcOverlay((v) => !v)}
                className={`px-2 py-1 rounded border transition-colors ${
                  showCftcOverlay
                    ? 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-400 dark:border-emerald-600 text-emerald-700 dark:text-emerald-300 font-semibold'
                    : 'border-terminal-border text-slate-500'
                }`}
              >
                {t('CFTC %OI 对照', 'CFTC %OI')}
              </button>
            </div>
          </div>

          {/* Active Contract Telemetry Bar */}
          {activeCard && (
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 mb-4 p-3 rounded-xl bg-slate-50/90 dark:bg-[#070e1d]/90 border border-terminal-border font-mono text-xs">
              <div>
                <div className="text-[10px] text-slate-500">{isZh ? activeCard.name_zh : activeCard.name_en}</div>
                <div className="font-bold text-slate-900 dark:text-slate-100 mt-0.5 flex items-center gap-1.5">
                  <span>{fmtPrice(activeCard.price)}</span>
                  {activeCard.change_1d_pct !== null && (
                    <span className={`text-[10px] ${activeCard.change_1d_pct >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
                      {fmtSigned(activeCard.change_1d_pct, '%', 2)}
                    </span>
                  )}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('CTA 实时仓位', 'CTA Live Pos')}</div>
                <div className={`text-sm font-bold mt-0.5 ${posColorClass(activeCard.cta_position_pct)}`}>
                  {fmtSigned(activeCard.cta_position_pct, '%', 1)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('1日 / 5日变化', '1D / 5D Δ')}</div>
                <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                  {fmtSigned(activeCard.change_1d_pos, '%', 1)} / {fmtSigned(activeCard.change_5d_pos, '%', 1)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('短 / 中 / 长信号', 'F / M / S Sig')}</div>
                <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5 text-[11px]">
                  {activeCard.short_signal !== null ? Math.round(activeCard.short_signal) : 'N/A'} /{' '}
                  {activeCard.med_signal !== null ? Math.round(activeCard.med_signal) : 'N/A'} /{' '}
                  {activeCard.long_signal !== null ? Math.round(activeCard.long_signal) : 'N/A'}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('实现波 / 缩放', 'Vol / Scalar')}</div>
                <div className="font-semibold text-slate-800 dark:text-slate-200 mt-0.5">
                  {activeCard.realized_vol_pct !== null ? `${activeCard.realized_vol_pct.toFixed(1)}%` : 'N/A'}{' '}
                  <span className="text-slate-500">({activeCard.vol_scalar !== null ? `${activeCard.vol_scalar.toFixed(2)}x` : 'N/A'})</span>
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">{t('最近翻转触发位', 'Nearest Pivot')}</div>
                <div className="font-semibold text-amber-700 dark:text-amber-400 mt-0.5">
                  {fmtPrice(activeCard.nearest_pivot_price)}{' '}
                  {activeCard.nearest_pivot_dist_pct !== null && (
                    <span className="text-[10px]">({fmtSigned(activeCard.nearest_pivot_dist_pct, '%', 1)})</span>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Dual-Axis Historical Trend Chart */}
          <div className="flex-1 min-h-[340px] w-full relative">
            {loadingSymbol ? (
              <div className="h-[340px] flex items-center justify-center font-mono text-xs text-slate-500 gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-amber-500" />
                {t(`正在加载 ${selectedSymbol} CTA 历史序列...`, `Loading ${selectedSymbol} CTA history...`)}
              </div>
            ) : activeHistory.length === 0 ? (
              <div className="h-[340px] flex items-center justify-center font-mono text-xs text-slate-500">
                {t('暂无历史数据，请先同步实时行情。', 'No historical data yet. Please run sync.')}
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={350}>
                <ComposedChart data={activeHistory} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
                  <defs>
                    <linearGradient id="ctaPosGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#f59e0b" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                  <XAxis
                    dataKey="obs_date"
                    stroke={axisStroke}
                    tick={{ fontSize: 10, fontFamily: 'monospace' }}
                    minTickGap={32}
                  />
                  <YAxis
                    yAxisId="left"
                    domain={[-100, 100]}
                    ticks={[-100, -50, 0, 50, 100]}
                    stroke={axisStroke}
                    tick={{ fontSize: 10, fontFamily: 'monospace' }}
                    tickFormatter={(v) => `${v}%`}
                  />
                  {showPriceOverlay && (
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      domain={['auto', 'auto']}
                      stroke="#38bdf8"
                      tick={{ fontSize: 10, fontFamily: 'monospace' }}
                      tickFormatter={(v) => fmtPrice(Number(v))}
                    />
                  )}
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(value: any, name: string) => {
                      if (value === null || value === undefined) return ['N/A', name];
                      const num = Number(value);
                      if (name.includes('Price') || name.includes('价格')) return [fmtPrice(num), name];
                      return [`${num > 0 ? '+' : ''}${num.toFixed(1)}%`, name];
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                  <ReferenceLine yAxisId="left" y={0} stroke={isDark ? '#64748b' : '#94a3b8'} strokeWidth={1.2} />
                  <ReferenceLine yAxisId="left" y={70} stroke="#10b981" strokeDasharray="3 3" strokeOpacity={0.5} />
                  <ReferenceLine yAxisId="left" y={-70} stroke="#f43f5e" strokeDasharray="3 3" strokeOpacity={0.5} />

                  <Area
                    yAxisId="left"
                    type="monotone"
                    dataKey="cta_position_pct"
                    name={t('CTA 综合仓位 (%)', 'CTA Position (%)')}
                    stroke="#f59e0b"
                    strokeWidth={2.2}
                    fill="url(#ctaPosGradient)"
                    dot={false}
                    connectNulls
                  />

                  {showSubSignals && (
                    <>
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="short_signal"
                        name={t('短周期 10/30', 'Fast 10/30')}
                        stroke="#a855f7"
                        strokeWidth={1.2}
                        strokeDasharray="3 3"
                        dot={false}
                        connectNulls
                      />
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="med_signal"
                        name={t('中周期 20/60', 'Med 20/60')}
                        stroke="#34d399"
                        strokeWidth={1.2}
                        dot={false}
                        connectNulls
                      />
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="long_signal"
                        name={t('长周期 50/200', 'Slow 50/200')}
                        stroke="#f43f5e"
                        strokeWidth={1.3}
                        dot={false}
                        connectNulls
                      />
                    </>
                  )}

                  {showCftcOverlay && (
                    <Line
                      yAxisId="left"
                      type="stepAfter"
                      dataKey="cftc_pct_oi_net"
                      name={t('CFTC 净持仓 %OI', 'CFTC Net %OI')}
                      stroke="#10b981"
                      strokeWidth={1.8}
                      dot={false}
                      connectNulls={false}
                    />
                  )}

                  {showPriceOverlay && (
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="close_price"
                      name={t('标的期货价格', 'Futures Price')}
                      stroke="#38bdf8"
                      strokeWidth={1.6}
                      dot={false}
                      connectNulls
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Right 4 Cols: 1W 5-Scenario CTA Flow Simulator & Trigger Pivot Matrix */}
        <div className="xl:col-span-4 terminal-panel rounded-2xl p-5 flex flex-col justify-between gap-4">
          <div>
            <div className="flex items-center justify-between gap-2 mb-1">
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
                <GitBranch className="w-4 h-4 text-amber-500" />
                {t('未来 1 周五情景 CTA 资金流推演', '1-Week CTA Flow Scenarios')}
              </h3>
              <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-bold">
                {activeCard?.symbol || 'N/A'}
              </span>
            </div>
            <p className="text-[11px] font-mono text-slate-500 dark:text-slate-400 mb-3">
              {t(
                '模拟未来 5 个交易日不同涨跌幅下，均线切换与波动率变化共同驱动的预期 CTA 调仓幅度 (Δ%)',
                'Simulated 5-day CTA delta (% position change) under -2σ to +2σ moves including dynamic volatility re-scaling'
              )}
            </p>

            {activeCard && activeCard.scenarios_1w.length > 0 ? (
              <>
                <div className="h-[175px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={activeCard.scenarios_1w}
                      margin={{ top: 10, right: 8, left: -12, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
                      <XAxis
                        dataKey={isZh ? 'label_zh' : 'label_en'}
                        stroke={axisStroke}
                        tick={{ fontSize: 10, fontFamily: 'monospace' }}
                      />
                      <YAxis
                        stroke={axisStroke}
                        tick={{ fontSize: 10, fontFamily: 'monospace' }}
                        tickFormatter={(v) => `${v > 0 ? '+' : ''}${v}%`}
                      />
                      <Tooltip
                        contentStyle={tooltipStyle}
                        formatter={(val: any) => [
                          val !== null ? `${Number(val) > 0 ? '+' : ''}${Number(val).toFixed(2)}%` : 'N/A',
                          t('预期 CTA 调仓 Δ', 'Projected Δ Pos'),
                        ]}
                      />
                      <ReferenceLine y={0} stroke={isDark ? '#64748b' : '#94a3b8'} />
                      <Bar dataKey="delta_position_pct" radius={[4, 4, 0, 0]}>
                        {activeCard.scenarios_1w.map((sc) => (
                          <Cell
                            key={sc.scenario_key}
                            fill={(sc.delta_position_pct ?? 0) >= 0 ? '#10b981' : '#f43f5e'}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                {/* Scenario Detail Rows */}
                <div className="mt-3 space-y-1.5 font-mono text-[11px]">
                  {activeCard.scenarios_1w.map((sc) => {
                    const isBuy = (sc.delta_position_pct ?? 0) >= 0;
                    return (
                      <div
                        key={sc.scenario_key}
                        className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-50/80 dark:bg-[#070d1b]/80 border border-terminal-border"
                      >
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-800 dark:text-slate-200 w-20">
                            {isZh ? sc.label_zh : sc.label_en}
                          </span>
                          <span className="text-slate-500">
                            {fmtPrice(sc.projected_price)} ({fmtSigned(sc.shock_pct, '%', 1)})
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-slate-500">→ {fmtSigned(sc.projected_position_pct, '%', 1)}</span>
                          <span
                            className={`font-bold px-1.5 py-0.5 rounded text-[10px] ${
                              isBuy
                                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                                : 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300'
                            }`}
                          >
                            {isBuy ? t('买', 'BUY') : t('卖', 'SELL')} {fmtSigned(sc.delta_position_pct, '%', 1)}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : (
              <div className="py-12 text-center font-mono text-xs text-slate-500">
                {t('暂无情景推演数据', 'Scenario data unavailable')}
              </div>
            )}
          </div>

          {/* CTA Exact Trigger Pivots Strip */}
          {activeCard && (
            <div className="pt-3 border-t border-terminal-border">
              <div className="text-[11px] font-mono font-bold text-slate-700 dark:text-slate-300 mb-2">
                {t('三周期均线翻转触发位 (5日收敛锚点)', '3-Horizon CTA Flip Trigger Levels')}
              </div>
              <div className="grid grid-cols-3 gap-2 font-mono text-xs">
                {[
                  { label: t('短周期 (10/30)', 'Fast 10/30'), val: activeCard.pivot_short },
                  { label: t('中周期 (20/60)', 'Med 20/60'), val: activeCard.pivot_med },
                  { label: t('长周期 (50/200)', 'Slow 50/200'), val: activeCard.pivot_long },
                ].map((pv) => {
                  const dist =
                    pv.val !== null && activeCard.price && activeCard.price > 0
                      ? ((pv.val - activeCard.price) / activeCard.price) * 100
                      : null;
                  return (
                    <div
                      key={pv.label}
                      className="p-2 rounded-lg bg-slate-50 dark:bg-[#081021] border border-terminal-border text-center"
                    >
                      <div className="text-[10px] text-slate-500">{pv.label}</div>
                      <div className="font-bold text-slate-900 dark:text-slate-100 mt-0.5">
                        {fmtPrice(pv.val)}
                      </div>
                      <div
                        className={`text-[10px] ${
                          dist !== null && Math.abs(dist) <= 2.0
                            ? 'text-amber-600 dark:text-amber-400 font-bold'
                            : 'text-slate-500'
                        }`}
                      >
                        {dist !== null ? fmtSigned(dist, '%', 2) : 'N/A'}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Cross-Asset 18-Contract CTA Positioning Matrix Table */}
      <div className="terminal-panel rounded-2xl p-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-3">
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
              <Activity className="w-4 h-4 text-amber-500" />
              {t('全球跨资产 CTA 实时仓位全景矩阵 (点击行切换走势图)', 'Cross-Asset Systematic CTA Positioning Matrix (Click Row to Chart)')}
            </h3>
          </div>
          <div className="flex flex-wrap gap-1 font-mono text-xs">
            {[
              { id: 'all', zh: '全部 (18)', en: 'All (18)' },
              { id: 'equities', zh: '美股指', en: 'Equities' },
              { id: 'rates', zh: '美债', en: 'Rates' },
              { id: 'commodities', zh: '大宗商品', en: 'Commodities' },
              { id: 'fx', zh: '外汇', en: 'FX' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => onAssetFilterChange(tab.id)}
                className={`px-2.5 py-1 rounded-md border transition-colors ${
                  assetFilter === tab.id
                    ? 'bg-amber-600 text-white border-amber-500 font-bold'
                    : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {isZh ? tab.zh : tab.en}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse font-mono text-xs">
            <thead>
              <tr className="border-b border-terminal-border text-[10px] uppercase tracking-wider text-slate-500">
                <th className="py-2 pr-3">{t('品种', 'Contract')}</th>
                <th className="py-2 px-2 text-right">{t('实时价 / 1D%', 'Live Price / 1D')}</th>
                <th className="py-2 px-3 w-48">{t('CTA 仓位 (-100% ~ +100%)', 'CTA Position (-100% ~ +100%)')}</th>
                <th className="py-2 px-2 text-right">{t('5D / 20D Δ', '5D / 20D Δ')}</th>
                <th className="py-2 px-2 text-center">{t('短 / 中 / 长', 'Fast / Med / Slow')}</th>
                <th className="py-2 px-2 text-right">{t('波动率 (缩放)', 'Vol (Scale)')}</th>
                <th className="py-2 px-2 text-right">{t('最近翻转位', 'Nearest Pivot')}</th>
                <th className="py-2 pl-2 text-right">{t('3Y 分位', '3Y Pct')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border/60">
              {filteredContracts.map((c) => {
                const isSel = selectedSymbol === c.symbol;
                const pos = c.cta_position_pct;
                const barWidth = pos !== null ? Math.min(50, Math.abs(pos) / 2) : 0;
                return (
                  <tr
                    key={c.symbol}
                    onClick={() => setSelectedSymbol(c.symbol)}
                    className={`cursor-pointer transition-colors ${
                      isSel
                        ? 'bg-amber-50/90 dark:bg-amber-950/30'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-900/50'
                    }`}
                  >
                    <td className="py-2.5 pr-3">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900 dark:text-slate-100">{c.symbol}</span>
                        <span className="text-[11px] text-slate-500 dark:text-slate-400 truncate max-w-[160px]">
                          {isZh ? c.name_zh.replace(/\s*\([^)]*\)$/, '') : c.name_en.replace(/\s*\([^)]*\)$/, '')}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap">
                      <span className="text-slate-900 dark:text-slate-100 font-semibold">{fmtPrice(c.price)}</span>
                      <span
                        className={`ml-1.5 text-[10px] ${
                          (c.change_1d_pct ?? 0) >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'
                        }`}
                      >
                        {fmtSigned(c.change_1d_pct, '%', 2)}
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2">
                        <div className="relative flex-1 h-2.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                          <div className="absolute left-1/2 top-0 bottom-0 w-[1px] bg-slate-400 dark:bg-slate-600 z-10" />
                          {pos !== null && (
                            <div
                              className={`absolute top-0 bottom-0 rounded-sm ${
                                pos >= 0 ? 'bg-emerald-500' : 'bg-rose-500'
                              }`}
                              style={{
                                left: pos >= 0 ? '50%' : `${50 - barWidth}%`,
                                width: `${barWidth}%`,
                              }}
                            />
                          )}
                        </div>
                        <span className={`w-14 text-right font-bold ${posColorClass(pos)}`}>
                          {fmtSigned(pos, '%', 1)}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap text-[11px]">
                      <span className={(c.change_5d_pos ?? 0) >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}>
                        {fmtSigned(c.change_5d_pos, '%', 1)}
                      </span>
                      <span className="text-slate-400 mx-1">/</span>
                      <span className="text-slate-600 dark:text-slate-400">{fmtSigned(c.change_20d_pos, '%', 1)}</span>
                    </td>
                    <td className="py-2.5 px-2 text-center whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        {[c.short_signal, c.med_signal, c.long_signal].map((sig, idx) => (
                          <span
                            key={idx}
                            className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${
                              sig === null
                                ? 'bg-slate-100 dark:bg-slate-800 text-slate-400'
                                : sig >= 15
                                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                                : sig <= -15
                                ? 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300'
                                : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400'
                            }`}
                          >
                            {sig !== null ? `${sig > 0 ? '+' : ''}${Math.round(sig)}` : 'N/A'}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap text-slate-600 dark:text-slate-300">
                      {c.realized_vol_pct !== null ? `${c.realized_vol_pct.toFixed(1)}%` : 'N/A'}{' '}
                      <span className="text-[10px] text-slate-500">
                        ({c.vol_scalar !== null ? `${c.vol_scalar.toFixed(2)}x` : 'N/A'})
                      </span>
                    </td>
                    <td className="py-2.5 px-2 text-right whitespace-nowrap">
                      <span className="text-slate-800 dark:text-slate-200">{fmtPrice(c.nearest_pivot_price)}</span>
                      {c.nearest_pivot_dist_pct !== null && (
                        <span
                          className={`ml-1 text-[10px] ${
                            Math.abs(c.nearest_pivot_dist_pct) <= 2.0
                              ? 'text-amber-600 dark:text-amber-400 font-bold'
                              : 'text-slate-500'
                          }`}
                        >
                          ({fmtSigned(c.nearest_pivot_dist_pct, '%', 1)})
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pl-2 text-right font-semibold text-slate-700 dark:text-slate-300">
                      {c.percentile_3y !== null ? `${c.percentile_3y.toFixed(0)}%` : 'N/A'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Real-Money Institutional CTA Reference Strip (Simplify Official Book + Benchmark ETFs) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Official Simplify CTA Live Daily Futures Book */}
        <div className="lg:col-span-7 terminal-panel rounded-2xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-emerald-500" />
                {t('机构实盘 CTA 持仓交叉验证：Simplify CTA 官方每日期货簿', 'Real-Money CTA Cross-Check: Simplify CTA Official Daily Futures Book')}
              </h3>
              <p className="text-[11px] font-mono text-slate-500 dark:text-slate-400 mt-0.5">
                {simplifyBook
                  ? t(
                      `直接解析 Simplify 官网每日 EOD 持仓表 · 截至 ${simplifyBook.as_of_date} · 规模 $${simplifyBook.aum_usd_m?.toFixed(1) ?? 'N/A'}M · 仅交易利率与商品期货`,
                      `Parsed directly from Simplify official EOD tracker · As of ${simplifyBook.as_of_date} · AUM $${simplifyBook.aum_usd_m?.toFixed(1) ?? 'N/A'}M · Rates & Commodities Mandate`
                    )
                  : t('等待同步 Simplify CTA 官网每日持仓数据', 'Awaiting Simplify CTA official daily holdings sync')}
              </p>
            </div>
            {simplifyBook?.source_url && (
              <a
                href={simplifyBook.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-[11px] font-mono text-sky-600 dark:text-sky-400 hover:underline"
              >
                {t('官方源 XLSX', 'Official XLSX')}
                <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>

          {simplifyBook && simplifyBook.holdings.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 font-mono text-xs">
              {simplifyBook.holdings.map((h) => {
                const isLong = h.direction === 'long';
                return (
                  <div
                    key={`${h.ticker}-${h.contract_name}`}
                    className="p-2.5 rounded-xl bg-slate-50/90 dark:bg-[#070e1d]/90 border border-terminal-border flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                            isLong
                              ? 'bg-emerald-100 dark:bg-emerald-950/70 text-emerald-700 dark:text-emerald-300'
                              : 'bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300'
                          }`}
                        >
                          {isLong ? t('多 LONG', 'LONG') : t('空 SHORT', 'SHORT')}
                        </span>
                        <span className="font-bold text-slate-900 dark:text-slate-100 truncate">
                          {h.contract_name}
                        </span>
                      </div>
                      <div className="text-[10px] text-slate-500 mt-1">
                        {h.ticker} · {h.quantity.toLocaleString()} {t('手', 'cts')} ·{' '}
                        ${(h.notional_usd / 1e6).toFixed(1)}M
                        {h.vol_contrib_pct !== null && ` · Vol ${h.vol_contrib_pct.toFixed(1)}%`}
                      </div>
                    </div>
                    <div className={`text-sm font-bold shrink-0 ${isLong ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}`}>
                      {fmtSigned(h.weight_pct, '%', 1)}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="py-8 text-center font-mono text-xs text-slate-500">
              {t('暂无 Simplify CTA 实盘持仓记录。', 'No Simplify CTA official holdings available.')}
            </div>
          )}
        </div>

        {/* Benchmark Live CTA ETFs Performance & Empirical Model Validation */}
        <div className="lg:col-span-5 terminal-panel rounded-2xl p-5">
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 flex items-center gap-1.5 mb-1">
            <Layers className="w-4 h-4 text-sky-500" />
            {t('上市 CTA 标杆 ETF 实盘业绩与模型相关性检验', 'Listed CTA Benchmark ETFs & Empirical Model Validation')}
          </h3>
          <p className="text-[11px] font-mono text-slate-500 dark:text-slate-400 mb-3">
            {t(
              '对比全球三大实盘管理期货 ETF 表现，检验看板中 CTA 趋势模型 1 年日收益跟踪相关度',
              'Live performance of flagship US Managed Futures ETFs with 1Y daily return correlation against our CTA model'
            )}
          </p>

          <div className="space-y-2.5 font-mono text-xs">
            {benchmarkEtfs.map((etf) => (
              <div
                key={etf.ticker}
                className="p-3 rounded-xl bg-slate-50/90 dark:bg-[#070e1d]/90 border border-terminal-border"
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="px-2 py-0.5 rounded bg-sky-100 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300 font-bold">
                      {etf.ticker}
                    </span>
                    <span className="text-slate-800 dark:text-slate-200 font-semibold truncate">
                      {isZh ? etf.name_zh : etf.name_en}
                    </span>
                  </div>
                  <span className="font-bold text-slate-900 dark:text-slate-100 shrink-0">
                    ${etf.price !== null ? etf.price.toFixed(2) : 'N/A'}
                  </span>
                </div>
                <div className="grid grid-cols-4 gap-2 text-[11px]">
                  <div>
                    <span className="text-slate-500 block">1M</span>
                    <span className={(etf.return_1m_pct ?? 0) >= 0 ? 'text-emerald-600 dark:text-emerald-400 font-semibold' : 'text-rose-600 dark:text-rose-400 font-semibold'}>
                      {fmtSigned(etf.return_1m_pct, '%', 2)}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">3M</span>
                    <span className={(etf.return_3m_pct ?? 0) >= 0 ? 'text-emerald-600 dark:text-emerald-400 font-semibold' : 'text-rose-600 dark:text-rose-400 font-semibold'}>
                      {fmtSigned(etf.return_3m_pct, '%', 2)}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">YTD</span>
                    <span className={(etf.return_ytd_pct ?? 0) >= 0 ? 'text-emerald-600 dark:text-emerald-400 font-semibold' : 'text-rose-600 dark:text-rose-400 font-semibold'}>
                      {fmtSigned(etf.return_ytd_pct, '%', 2)}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">{t('模型相关 r', 'Model r')}</span>
                    <span className="text-amber-700 dark:text-amber-400 font-bold">
                      {etf.corr_to_cta_model_1y !== null ? fmtSigned(etf.corr_to_cta_model_1y, '', 2) : 'N/A'}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
};
