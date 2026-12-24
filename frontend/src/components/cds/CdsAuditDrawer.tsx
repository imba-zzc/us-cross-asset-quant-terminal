'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  X,
  Activity,
  Info,
  AlertTriangle,
  CheckCircle,
  Shield,
  FileSpreadsheet,
  ExternalLink,
  TrendingUp,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import { CdsDailyObservation, CdsEntityOverview } from '../../types/cds';
import { fetchCdsEntityHistory } from '../../lib/cdsApi';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { localizeCdsCategory } from '../../lib/i18n';
import { resolveChartColor } from '../../lib/theme';

interface CdsAuditDrawerProps {
  entity: CdsEntityOverview | null;
  lookbackDays?: number;
  onClose: () => void;
}

export const CdsAuditDrawer: React.FC<CdsAuditDrawerProps> = ({
  entity,
  lookbackDays = 365,
  onClose,
}) => {
  const { theme } = useTheme();
  const { locale, t } = useLanguage();
  const isDark = theme === 'dark';

  const [history, setHistory] = useState<CdsDailyObservation[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [metric, setMetric] = useState<'spread' | 'upfront'>('spread');

  useEffect(() => {
    if (!entity) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [entity, onClose]);

  useEffect(() => {
    if (!entity) return;
    setLoading(true);
    const controller = new AbortController();
    fetchCdsEntityHistory(entity.symbol, lookbackDays, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setHistory(res.history || []);
          setMessage(res.message || null);
        }
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        console.error('Failed loading CDS entity history:', err);
        setHistory([]);
        setMessage('Failed to load historical CDS observations.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [entity, lookbackDays]);

  if (!entity) return null;

  const latestObs = history.length > 0 ? history[history.length - 1] : null;
  const entityColor = resolveChartColor(entity.color, isDark);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`${entity.symbol} CDS Audit Drawer`}
      onClick={onClose}
      className="fixed inset-0 z-50 overflow-hidden bg-slate-900/45 dark:bg-black/65 backdrop-blur-sm flex justify-end"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-2xl bg-white dark:bg-[#090e1a] border-l border-terminal-border h-full overflow-y-auto flex flex-col shadow-2xl"
      >
        {/* Sticky Drawer Header */}
        <div className="p-5 border-b border-terminal-border flex items-center justify-between sticky top-0 bg-white/95 dark:bg-[#090e1a]/95 backdrop-blur z-10">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className="w-3 h-3 rounded-full"
                style={{ backgroundColor: entityColor }}
              />
              <h2 className="text-2xl font-bold font-mono text-slate-900 dark:text-white tracking-wider">
                {entity.symbol}
              </h2>
              <span className="px-2 py-0.5 text-[12px] font-mono uppercase rounded bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300">
                {localizeCdsCategory(entity.category, locale)}
              </span>
              {entity.red_code && (
                <span className="px-2 py-0.5 text-[12px] font-mono rounded bg-sky-50 dark:bg-sky-950/70 border border-sky-200 dark:border-sky-800/60 text-sky-700 dark:text-sky-300">
                  RED: {entity.red_code}
                </span>
              )}
            </div>
            <p className="text-xs font-mono text-slate-600 dark:text-slate-400 mt-1">
              {entity.name} · {entity.subsector}
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 space-y-6 font-mono text-xs text-slate-700 dark:text-slate-300">
          {/* Top Metrics Banner */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-4 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border">
            <div>
              <div className="text-[12px] text-slate-500 uppercase">{t('5Y 平价利差', '5Y Par Spread')}</div>
              <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
                {entity.par_spread_bps != null ? `${entity.par_spread_bps.toFixed(1)}` : 'N/A'}
              </div>
              <div className="text-[12px] text-slate-500">
                {entity.par_spread_bps != null ? `bps (${entity.tenor_label})` : t('暂无市场', 'No Market')}
              </div>
            </div>

            <div>
              <div className="text-[12px] text-slate-500 uppercase">{t('隐含5年违约率', 'Implied 5Y PD')}</div>
              <div className="text-2xl font-bold text-rose-600 dark:text-rose-400 mt-1">
                {entity.implied_pd_5y_pct != null ? `${entity.implied_pd_5y_pct.toFixed(1)}%` : 'N/A'}
              </div>
              <div className="text-[12px] text-slate-500">{t('40% 回收率假设', '40% Recovery')}</div>
            </div>

            <div>
              <div className="text-[12px] text-slate-500 uppercase">{t('净前期费用', 'Clean Upfront')}</div>
              <div className="text-2xl font-bold text-sky-600 dark:text-sky-400 mt-1">
                {entity.upfront_pct != null
                  ? `${entity.upfront_pct >= 0 ? '+' : ''}${entity.upfront_pct.toFixed(2)}%`
                  : 'N/A'}
              </div>
              <div className="text-[12px] text-slate-500">
                {t('票息', 'Cpn')} {Math.round(entity.standard_coupon_bps)} bps
              </div>
            </div>

            <div>
              <div className="text-[12px] text-slate-500 uppercase">{t('相对 CDX.IG 基差', 'vs CDX.IG Basis')}</div>
              <div className="text-xl font-bold text-amber-700 dark:text-amber-300 mt-1">
                {entity.spread_vs_ig_bps != null
                  ? `${entity.spread_vs_ig_bps >= 0 ? '+' : ''}${entity.spread_vs_ig_bps.toFixed(0)}bp`
                  : entity.period_low_bps != null && entity.period_high_bps != null
                  ? `${entity.period_low_bps.toFixed(0)}–${entity.period_high_bps.toFixed(0)}`
                  : 'N/A'}
              </div>
              <div className="text-[12px] text-slate-500">
                {entity.total_trades_count} {t('笔 DTCC 成交', 'DTCC prints')}
              </div>
            </div>
          </div>

          {/* Multi-Tenor Credit Curve (1Y / 3Y / 5Y / 10Y) */}
          {(entity.spread_1y_bps != null ||
            entity.spread_3y_bps != null ||
            entity.spread_10y_bps != null) && (
            <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-bold uppercase tracking-wider text-slate-700 dark:text-slate-200 flex items-center gap-1.5">
                  <TrendingUp className="w-3.5 h-3.5 text-sky-500" />
                  {t('信用期限结构 (1Y / 3Y / 5Y / 10Y)', 'Credit Term Structure (1Y / 3Y / 5Y / 10Y)')}
                </span>
                {entity.is_curve_inverted && (
                  <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-800">
                    {t('信用曲线倒挂警示', 'INVERTED STRESS CURVE')}
                  </span>
                )}
              </div>
              <div className="grid grid-cols-4 gap-2 text-center">
                {[
                  { label: '1Y', val: entity.spread_1y_bps },
                  { label: '3Y', val: entity.spread_3y_bps },
                  { label: t('5Y (主力)', '5Y (On-Run)'), val: entity.par_spread_bps },
                  { label: '10Y', val: entity.spread_10y_bps },
                ].map((pt) => (
                  <div
                    key={pt.label}
                    className="p-2 rounded bg-white dark:bg-[#070c17] border border-slate-200 dark:border-slate-800"
                  >
                    <div className="text-[11px] text-slate-500">{pt.label}</div>
                    <div className="text-sm font-bold text-slate-900 dark:text-white mt-0.5">
                      {pt.val != null ? `${pt.val.toFixed(1)} bp` : 'N/A'}
                    </div>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap items-center justify-between text-[11px] text-slate-500 pt-1">
                <span>
                  {t('1s5s 斜率:', '1s5s Slope:')}{' '}
                  <strong
                    className={
                      entity.slope_1s5s_bps != null && entity.slope_1s5s_bps < 0
                        ? 'text-rose-600 dark:text-rose-400'
                        : 'text-slate-800 dark:text-slate-200'
                    }
                  >
                    {entity.slope_1s5s_bps != null
                      ? `${entity.slope_1s5s_bps >= 0 ? '+' : ''}${entity.slope_1s5s_bps.toFixed(1)} bps`
                      : 'N/A'}
                  </strong>
                </span>
                <span>
                  {t('5s10s 斜率:', '5s10s Slope:')}{' '}
                  <strong className="text-slate-800 dark:text-slate-200">
                    {entity.slope_5s10s_bps != null
                      ? `${entity.slope_5s10s_bps >= 0 ? '+' : ''}${entity.slope_5s10s_bps.toFixed(1)} bps`
                      : 'N/A'}
                  </strong>
                </span>
              </div>

              {/* Piecewise Forward Hazard Rate Curve (0-1Y / 1-3Y / 3-5Y / 5-10Y) */}
              {entity.forward_hazard_curve && entity.forward_hazard_curve.segments.length > 0 && (
                <div className="pt-2.5 border-t border-slate-200 dark:border-slate-800/80 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-500 uppercase font-bold">
                      {t('远期违约强度与条件违约概率 (Forward Hazard Curve)', 'Forward Hazard Rate & Conditional PD')}
                    </span>
                    {entity.forward_hazard_curve.has_negative_forward_hazard && (
                      <span className="text-rose-600 dark:text-rose-400 font-bold">
                        {t('近端信用倒挂 (负远期强度)', 'Negative Forward Hazard')}
                      </span>
                    )}
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {entity.forward_hazard_curve.segments.map((seg) => (
                      <div
                        key={seg.segment}
                        className={`p-2 rounded border text-center ${
                          seg.is_inverted
                            ? 'bg-rose-50 dark:bg-rose-950/30 border-rose-300 dark:border-rose-800/70'
                            : 'bg-white dark:bg-[#070c17] border-slate-200 dark:border-slate-800'
                        }`}
                      >
                        <div className="text-[10px] text-slate-500">{seg.segment}</div>
                        <div className={`text-xs font-bold mt-0.5 ${seg.is_inverted ? 'text-rose-600 dark:text-rose-400' : 'text-sky-700 dark:text-sky-300'}`}>
                          {seg.forward_hazard_bps.toFixed(0)} bp/y
                        </div>
                        <div className="text-[10px] text-slate-500">
                          PD: {seg.conditional_pd_pct != null ? `${seg.conditional_pd_pct.toFixed(1)}%` : 'N/A'}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Structural Merton Fair-Value CDS vs Actual Residual */}
          {entity.merton_fair_cds_bps != null && (
            <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-purple-300/60 dark:border-purple-800/50 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-purple-700 dark:text-purple-300">
                  {t('Merton 结构化公允 5Y CDS 基准 (基于权益 IV 校准)', 'Merton Structural Fair-Value 5Y CDS Benchmark')}
                </span>
                {entity.merton_implied_leverage != null && (
                  <span className="text-[10px] text-slate-500">
                    L*={(entity.merton_implied_leverage * 100).toFixed(1)}%
                  </span>
                )}
              </div>
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="p-2 rounded bg-white dark:bg-[#070c17] border border-slate-200 dark:border-slate-800">
                  <div className="text-[10px] text-slate-500">{t('市场实盘 5Y CDS', 'Actual 5Y CDS')}</div>
                  <div className="text-sm font-bold text-slate-900 dark:text-white mt-0.5">
                    {entity.par_spread_bps != null ? `${entity.par_spread_bps.toFixed(1)} bp` : 'N/A'}
                  </div>
                </div>
                <div className="p-2 rounded bg-white dark:bg-[#070c17] border border-slate-200 dark:border-slate-800">
                  <div className="text-[10px] text-slate-500">{t('Merton 理论公允值', 'Merton Fair CDS')}</div>
                  <div className="text-sm font-bold text-purple-600 dark:text-purple-400 mt-0.5">
                    {entity.merton_fair_cds_bps.toFixed(1)} bp
                  </div>
                </div>
                <div className="p-2 rounded bg-white dark:bg-[#070c17] border border-slate-200 dark:border-slate-800">
                  <div className="text-[10px] text-slate-500">{t('信用溢价残差 (实际−理论)', 'Credit Residual')}</div>
                  <div
                    className={`text-sm font-bold mt-0.5 ${
                      (entity.merton_residual_bps ?? 0) > 10
                        ? 'text-rose-600 dark:text-rose-400'
                        : (entity.merton_residual_bps ?? 0) < -10
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : 'text-slate-700 dark:text-slate-200'
                    }`}
                  >
                    {entity.merton_residual_bps != null
                      ? `${entity.merton_residual_bps >= 0 ? '+' : ''}${entity.merton_residual_bps.toFixed(1)} bp`
                      : 'N/A'}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Cross-Asset Options Skew / IV Linkage Card */}
          {entity.options_symbol && (
            <div className="p-3.5 rounded-lg bg-gradient-to-r from-sky-50/90 to-purple-50/60 dark:from-sky-950/30 dark:to-purple-950/20 border border-sky-300/70 dark:border-sky-800/60 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider text-sky-700 dark:text-sky-300">
                  {t(
                    `跨资产权益期权波动率曲面 (${entity.options_symbol})`,
                    `Cross-Asset Equity Options Surface (${entity.options_symbol})`
                  )}
                </div>
                <div className="text-xs text-slate-800 dark:text-slate-200 mt-0.5 flex flex-wrap gap-3">
                  <span>
                    IV Rank: <strong>{entity.options_iv_rank != null ? Math.round(entity.options_iv_rank) : 'N/A'}</strong>
                  </span>
                  <span>
                    {t('偏度分位:', 'Skew Rank:')} <strong>{entity.options_skew_score != null ? Math.round(entity.options_skew_score) : 'N/A'}</strong>
                  </span>
                  <span>
                    30D ATM IV: <strong>{entity.options_atm_iv != null ? `${(entity.options_atm_iv * 100).toFixed(1)}%` : 'N/A'}</strong>
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <Link
                  href={`/options?inspect=${encodeURIComponent(entity.options_symbol)}`}
                  className="px-2.5 py-1 rounded bg-white dark:bg-[#090e1a] border border-sky-300 dark:border-sky-700 text-sky-700 dark:text-sky-300 text-[11px] font-semibold flex items-center gap-1"
                >
                  {t('期权审计抽屉', 'Options Drawer')}
                  <ExternalLink className="w-3 h-3" />
                </Link>
                <Link
                  href={`/analytics?tab=cross-asset&symbol=${encodeURIComponent(entity.options_symbol)}`}
                  className="px-2.5 py-1 rounded bg-purple-600 hover:bg-purple-500 text-white text-[11px] font-semibold flex items-center gap-1"
                >
                  {t('股债背离', 'Divergence')}
                  <ExternalLink className="w-3 h-3" />
                </Link>
              </div>
            </div>
          )}

          {/* Honest Unavailable Notice */}
          {entity.status === 'unavailable' && (
            <div className="p-4 rounded-lg bg-amber-50 dark:bg-amber-950/35 border border-amber-300 dark:border-amber-800/70 text-amber-900 dark:text-amber-200 space-y-2">
              <div className="flex items-center gap-2 font-bold">
                <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400" />
                {t('当前暂无活跃单名 5Y CDS 市场', 'Single-Name 5Y CDS Market Currently Unavailable')}
              </div>
              <p className="text-[13px] leading-relaxed text-amber-800 dark:text-amber-200/85">
                {message ||
                  entity.coverage_note ||
                  t(
                    'DTCC SEC SBSDR 公开成交记录中暂未检索到该发行人的标准 5Y 美元高级无担保单名 CDS 成交。遵循严格零伪造原则，缺失市场数据标注为 N/A。',
                    'No standard 5Y senior single-name USD CDS trades were disseminated by DTCC SEC SBSDR for this issuer. Per strict quantitative rules, unavailable market data is marked N/A rather than fabricated.'
                  )}
              </p>
            </div>
          )}

          {/* Stale Liquidity Notice */}
          {entity.status !== 'unavailable' && entity.is_stale && entity.stale_days != null && (
            <div className="p-3.5 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-300 dark:border-amber-800/70 text-amber-900 dark:text-amber-200 flex items-center gap-2 text-[12px]">
              <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0" />
              <span>
                {t(
                  `场外成交稀疏提示：最近一笔有效 5Y DTCC 成交发生于 ${entity.latest_date}（距最新成交带日期已过去 ${entity.stale_days} 个自然日）。`,
                  `Sparse OTC liquidity: last qualifying 5Y DTCC trade was on ${entity.latest_date} (${entity.stale_days} calendar days prior to the latest tape date).`
                )}
              </span>
            </div>
          )}

          {/* Individual Historical Trend Chart */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider">
                <Activity className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                <span>{t('历史趋势', 'Historical Trend')}</span>
                <div className="flex items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-800">
                  <button
                    onClick={() => setMetric('spread')}
                    className={`px-2 py-0.5 rounded text-[12px] ${
                      metric === 'spread'
                        ? 'bg-sky-600 text-white font-bold'
                        : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                    }`}
                  >
                    {t('平价利差 (bps)', 'Par Spread (bps)')}
                  </button>
                  <button
                    onClick={() => setMetric('upfront')}
                    className={`px-2 py-0.5 rounded text-[12px] ${
                      metric === 'upfront'
                        ? 'bg-amber-600 text-white font-bold'
                        : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                    }`}
                  >
                    {t('净前期费用 (%)', 'Clean Upfront (%)')}
                  </button>
                </div>
              </div>
              <span className="text-[12px] text-slate-500">
                {history.length} {t('个活跃交易日', 'ACTIVE TRADING DAYS')}
              </span>
            </div>

            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border h-52 flex items-center justify-center">
              {loading ? (
                <div className="text-slate-500">{t('正在加载 DTCC 历史成交序列...', 'Loading DTCC trade history...')}</div>
              ) : history.length > 1 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={history}
                    margin={{ top: 8, right: 34, left: -6, bottom: 0 }}
                  >
                    <defs>
                      <linearGradient id="cdsDrawerGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor={entityColor} stopOpacity={0.28} />
                        <stop offset="100%" stopColor={entityColor} stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} vertical={false} />
                    <XAxis
                      dataKey="trade_date"
                      stroke={isDark ? '#475569' : '#94a3b8'}
                      tick={{ fontSize: 12, fill: '#64748b' }}
                      tickLine={false}
                      minTickGap={42}
                    />
                    <YAxis
                      stroke={isDark ? '#475569' : '#94a3b8'}
                      tick={{ fontSize: 12, fill: '#64748b' }}
                      tickLine={false}
                      axisLine={false}
                      domain={['auto', 'auto']}
                      unit={metric === 'upfront' ? '%' : ''}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                        borderColor: '#0284c7',
                        borderRadius: '6px',
                        fontSize: 13,
                        fontFamily: 'monospace',
                        color: isDark ? '#f8fafc' : '#0f172a',
                        boxShadow: isDark ? '0 8px 24px rgba(0,0,0,0.5)' : '0 8px 24px rgba(15,23,42,0.12)',
                      }}
                      labelStyle={{
                        color: isDark ? '#94a3b8' : '#64748b',
                      }}
                      formatter={(val: any) => [
                        metric === 'spread'
                          ? `${Number(val).toFixed(1)} bps`
                          : `${Number(val).toFixed(2)}%`,
                        metric === 'spread' ? '5Y Par Spread' : 'Clean Upfront',
                      ]}
                    />
                    <Area
                      type="monotone"
                      dataKey={metric === 'spread' ? 'par_spread_bps' : 'upfront_pct'}
                      stroke={entityColor}
                      strokeWidth={2}
                      fill="url(#cdsDrawerGrad)"
                      connectNulls={true}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div className="text-center text-slate-500 text-xs px-4">
                  <Info className="w-4 h-4 mx-auto mb-1 text-slate-400 dark:text-slate-600" />
                  {message || t('有效交易日不足，暂无法绘制历史走势。', 'Insufficient trading days to plot trend.')}
                </div>
              )}
            </div>
          </div>

          {/* Daily Trade Activity Bar Chart */}
          {history.length > 1 && (
            <div className="space-y-2">
              <div className="text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider flex items-center justify-between">
                <span>{t('每日 DTCC 成交笔数', 'Daily DTCC Trade Print Count')}</span>
                <span className="text-[12px] text-slate-500 font-normal">
                  {entity.data_source === 'DTCC_CFTC_SDR'
                    ? t('CFTC SDR 有效 5Y 成交笔数', 'CFTC SDR QUALIFYING 5Y PRINTS')
                    : t('SEC SBSDR 有效 5Y 成交笔数', 'SEC SBSDR QUALIFYING 5Y PRINTS')}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border h-28">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={history}
                    margin={{ top: 4, right: 10, left: -24, bottom: 0 }}
                  >
                    <XAxis dataKey="trade_date" hide />
                    <YAxis
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      tickLine={false}
                      axisLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                        borderColor: isDark ? '#1e293b' : '#cbd5e1',
                        borderRadius: '6px',
                        fontSize: 13,
                        fontFamily: 'monospace',
                        color: isDark ? '#f8fafc' : '#0f172a',
                      }}
                      formatter={(val: any) => [t(`${val} 笔成交`, `${val} trades`), t('DTCC 成交笔数', 'DTCC Prints')]}
                    />
                    <Bar dataKey="trade_count" fill={isDark ? '#38bdf8' : '#0284c7'} radius={[2, 2, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Latest Observation Audit Trail */}
          {latestObs && (
            <div className="space-y-3">
              <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider">
                <Shield className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                {t(`最新观测日模型审计 (${latestObs.trade_date})`, `Latest Observation Model Audit (${latestObs.trade_date})`)}
              </div>
              <div className="divide-y divide-slate-200 dark:divide-slate-800/80 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border text-[13px]">
                <div className="p-2.5 flex justify-between">
                  <span className="text-slate-500">{t('数据来源:', 'Data Source:')}</span>
                  <span className="text-sky-700 dark:text-sky-300 font-medium">{latestObs.data_source}</span>
                </div>
                <div className="p-2.5 flex justify-between">
                  <span className="text-slate-500">{t('定价方式:', 'Pricing Method:')}</span>
                  <span className="text-slate-900 dark:text-white">
                    {latestObs.pricing_method} ({latestObs.direct_spread_count} {t('直报', 'direct')} /{' '}
                    {latestObs.upfront_implied_count} UFRO)
                  </span>
                </div>
                <div className="p-2.5 flex justify-between">
                  <span className="text-slate-500">{t('基准到期日 / 期限:', 'Benchmark Maturity / Tenor:')}</span>
                  <span className="text-slate-900 dark:text-white">
                    {latestObs.maturity_date || 'N/A'} ({latestObs.tenor_years ?? 'N/A'}Y)
                  </span>
                </div>
                <div className="p-2.5 flex justify-between">
                  <span className="text-slate-500">{t('日内成交利差区间:', 'Intraday Spread Range:')}</span>
                  <span className="text-slate-900 dark:text-white">
                    {latestObs.spread_min_bps?.toFixed(1) ?? 'N/A'} –{' '}
                    {latestObs.spread_max_bps?.toFixed(1) ?? 'N/A'} bps
                  </span>
                </div>
                <div className="p-2.5 flex justify-between">
                  <span className="text-slate-500">{t('折现利率 (5Y 美债):', 'Discount Rate (5Y Treasury):')}</span>
                  <span className="text-slate-900 dark:text-white">
                    {latestObs.risk_free_rate != null
                      ? `${(latestObs.risk_free_rate * 100).toFixed(2)}%`
                      : 'N/A'}{' '}
                    <span className="text-slate-500">[{latestObs.rate_source || 'N/A'}]</span>
                  </span>
                </div>
                <div className="p-2.5 flex justify-between">
                  <span className="text-slate-500">{t('回收率假设:', 'Recovery Rate Assumption:')}</span>
                  <span className="text-slate-900 dark:text-white">
                    {Math.round(latestObs.recovery_rate * 100)}% ({t('ISDA 高级无担保标准', 'ISDA Senior Unsecured')})
                  </span>
                </div>
              </div>

              {/* Sample Raw DTCC Trade Prints */}
              <div className="my-3 text-xs font-mono text-slate-500">
                {t('因果估计 · 置信度','Causal estimate · confidence')} {latestObs.confidence} ·
                {t(' 最近直报锚点',' Last direct anchor')} {latestObs.anchor_date || 'N/A'} ({latestObs.anchor_age_days ?? 'N/A'}d)
                · {latestObs.anchor_bps?.toFixed(2) ?? 'N/A'} bp
                {latestObs.directions.map((x,i) => <div key={i}>
                  + {x.positive_bps?.toFixed(2) ?? 'N/A'} / − {x.negative_bps?.toFixed(2) ?? 'N/A'} → {x.chosen_bps?.toFixed(2) ?? 'N/A'} bp · {x.reason}
                </div>)}
              </div>
              {latestObs.sample_trades && latestObs.sample_trades.length > 0 && (
                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider">
                    <FileSpreadsheet className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                    {t(`DTCC 原始成交记录样本 (${latestObs.trade_date})`, `Sample DTCC Trade Tape Prints (${latestObs.trade_date})`)}
                  </div>
                  <div className="overflow-x-auto rounded-lg bg-slate-50 dark:bg-[#070b14] border border-slate-200 dark:border-slate-800">
                    <table className="w-full text-[12px] text-left">
                      <thead>
                        <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                          <th className="py-2 px-2.5">DTCC ID</th>
                          <th className="py-2 px-2">{t('到期日', 'Maturity')}</th>
                          <th className="py-2 px-2 text-right">{t('名义本金', 'Notional')}</th>
                          <th className="py-2 px-2 text-right">{t('前期费 / 报价', 'UFRO / Rep')}</th>
                          <th className="py-2 px-2.5 text-right">{t('平价利差', 'Par Spread')}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-800/60">
                        {latestObs.sample_trades.map((tr, i) => (
                          <tr key={i} className="text-slate-700 dark:text-slate-300">
                            <td className="py-1.5 px-2.5 text-slate-500 dark:text-slate-400">
                              {tr.dissemination_id ? tr.dissemination_id.slice(-10) : '—'}
                            </td>
                            <td className="py-1.5 px-2">{tr.maturity_date || '—'}</td>
                            <td className="py-1.5 px-2 text-right">
                              ${tr.notional_display || '—'}
                            </td>
                            <td className="py-1.5 px-2 text-right">
                              {tr.reported_spread_bps != null
                                ? `${tr.reported_spread_bps.toFixed(1)}bp`
                                : tr.upfront_amount != null
                                ? `$${Math.round(tr.upfront_amount).toLocaleString()}`
                                : '—'}
                            </td>
                            <td className="py-1.5 px-2.5 text-right font-bold text-sky-700 dark:text-sky-300">
                              {tr.derived_par_spread_bps != null
                                ? `${tr.derived_par_spread_bps.toFixed(1)} bp`
                                : 'N/A'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Warnings */}
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
                {latestObs.warnings.length === 0 ? (
                  <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 text-[13px]">
                    <CheckCircle className="w-3.5 h-3.5" />
                    {t('全部 DTCC 成交过滤与 ISDA 平价校验已通过，无异常告警。', 'All DTCC trade filter & ISDA parity checks passed with zero anomalies.')}
                  </div>
                ) : (
                  <ul className="space-y-1 text-amber-700 dark:text-amber-400 text-[13px]">
                    {latestObs.warnings.map((w, idx) => (
                      <li key={idx} className="flex items-center gap-1.5">
                        <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
