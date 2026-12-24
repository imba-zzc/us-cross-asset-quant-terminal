'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from 'recharts';
import { Activity, LayoutGrid } from 'lucide-react';
import { BreadthResponse } from '../../types/analytics';
import { fetchMarketBreadth } from '../../lib/analyticsApi';
import { useTheme } from '../ThemeProvider';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';
import { localizeSector } from '../../lib/i18n';

export const BreadthPanel: React.FC = () => {
  const { theme } = useTheme();
  const { locale, isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [lookback, setLookback] = useState(365);
  const [breadthMetric, setBreadthMetric] = useState<'fear' | 'backwardation' | 'median_iv'>('fear');
  const [data, setData] = useState<BreadthResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const { options } = useMarketRefresh();
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    fetchMarketBreadth(lookback, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setData(res);
      })
      .catch(() => { if (!controller.signal.aborted) setData(null); })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [lookback, options.revision]);

  const last = data?.breadth_series[data.breadth_series.length-1];
  const heatColor = (val?: number | null) => {
    if (val == null) return 'border-terminal-border bg-slate-50 dark:bg-[#0b111e]';
    if (val >= 75) return 'border-rose-400/70 bg-rose-50/70 dark:bg-rose-950/25';
    if (val >= 55) return 'border-amber-400/70 bg-amber-50/70 dark:bg-amber-950/20';
    if (val <= 30) return 'border-emerald-400/70 bg-emerald-50/60 dark:bg-emerald-950/20';
    return 'border-sky-400/60 bg-sky-50/60 dark:bg-sky-950/20';
  };

  return (
    <div className="space-y-5 font-mono">
      <section className="terminal-panel rounded-xl p-4 text-xs space-y-2">
        <h2 className="font-bold text-sky-500" title={t('历史百分位计算低于当前值的比例，并列计一半。个股评分切换不影响广度。','Historical Percentile counts lower prior values and half of ties. Ticker scoring does not affect breadth.')}>
          {t('市场恐慌广度 · 历史百分位','Market Fear Breadth · Historical Percentile')}
        </h2>
        {data && <p className="text-slate-500">{t('仅使用此前有效交易日','Prior valid sessions only')} · {data.window_days}d · n ≥ {data.min_history}
          {' · '}{t('高偏度门槛','High skew')} ≥ {data.high_threshold} · {t('最低覆盖率','Min coverage')} {100*data.min_coverage}%</p>}
        {last && <>
          <div>{t('股票池 / 有效 / 合格 / 排除','Universe / valid / eligible / excluded')} {last.universe_size} / {last.valid_count} / {last.eligible_count} / {last.excluded_count}
            {' · '}{t('覆盖率','Coverage')} {last.coverage_ratio == null ? 'N/A' : (last.coverage_ratio*100).toFixed(1)+'%'}
            {' · '}{t('IV 合格','IV eligible')} {last.metrics.iv.eligible_count} · {t('期限合格','Term eligible')} {last.metrics.term.eligible_count}</div>
          <div className="text-amber-500">{Object.entries(last.exclusion_reasons).map(([key,n]) =>
            (isZh ? ({missing:'缺失',invalid_or_missing_metric:'指标缺失或无效',insufficient_history:'历史不足'} as Record<string,string>)[key] : key.replaceAll('_',' '))+' '+n).join(' · ')}</div>
          <div>{t('原始偏度中位数','Median raw skew')} {last.median_skew_vol ?? 'N/A'} · {t('历史百分位中位数','Median percentile')} {last.median_historical_skew_percentile ?? 'N/A'}
            {' · '}{t('低偏度 %','Low skew %')} {last.low_skew_pct ?? 'N/A'} · Z % {last.skew_z_pct ?? 'N/A'} · MAD Z % {last.robust_z_pct ?? 'N/A'}</div>
        </>}
      </section>
      {/* Sector Aggregation Heatmap */}
      <section className="rounded-xl terminal-panel p-5">
        <div className="flex items-center justify-between pb-3 mb-4 border-b border-terminal-border">
          <div className="flex items-center gap-2">
            <LayoutGrid className="w-4 h-4 text-sky-500" />
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
              {t('板块波动率与偏度热图', 'Sector Volatility & Skew Heatmap')} ({data?.as_of_date || 'N/A'})
            </h2>
          </div>
          <span className="text-[11px] text-slate-500">
            {t(
              '板块内有效标的中位数 · 点击代码进入详情审计抽屉',
              'Medians across valid sector constituents · Click any ticker for audit drawer'
            )}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
          {(data?.sectors || []).map((sec) => (
            <div
              key={sec.sector_id}
              className={`p-3.5 rounded-lg border transition-all flex flex-col justify-between ${heatColor(
                sec.high_skew_pct == null ? null : sec.median_skew_score
              )}`}
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="font-bold text-slate-900 dark:text-white text-sm">
                    {localizeSector(sec.sector_id, locale, sec.label)}
                  </span>
                  <span className="text-[11px] px-1.5 py-0.5 rounded bg-white/80 dark:bg-slate-900 text-slate-600 dark:text-slate-300 border border-terminal-border">
                    {sec.eligible_count}/{sec.total_count}
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2 text-center py-2 rounded bg-white/75 dark:bg-[#070c17]/80 border border-slate-200/70 dark:border-slate-800/70">
                  <div>
                    <div className="text-[10px] text-slate-500">{t('偏度历史分位', 'SKEW PCTL')}</div>
                    <div className="text-base font-bold text-slate-900 dark:text-white">
                      {sec.median_skew_score != null ? Math.round(sec.median_skew_score) : 'N/A'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">{t('IV 历史分位', 'IV PCTL')}</div>
                    <div className="text-base font-bold text-amber-600 dark:text-amber-400">
                      {sec.median_iv_rank != null ? Math.round(sec.median_iv_rank) : 'N/A'}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">{t('中位 VRP', 'MED VRP')}</div>
                    <div
                      className={`text-base font-bold ${
                        sec.median_vrp_vol == null ? 'text-slate-500' : sec.median_vrp_vol >= 0
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {sec.median_vrp_vol != null
                        ? `${sec.median_vrp_vol >= 0 ? '+' : ''}${sec.median_vrp_vol.toFixed(1)}v`
                        : 'N/A'}
                    </div>
                  </div>
                </div>

                <div className="mt-2 flex flex-wrap justify-between text-[11px] text-slate-600 dark:text-slate-400">
                  <span>{t('高偏度', 'High Skew')} {sec.high_skew_pct != null ? `${sec.high_skew_pct}%` : 'N/A'}</span>
                  <span>{t('倒挂', 'BWD')} {sec.backwardation_pct != null ? `${sec.backwardation_pct}%` : 'N/A'}</span>
                  <span>{t('高偏度切换', 'High skew shifts')} {sec.regime_shift_count ?? 'N/A'} · n={sec.shift_samples}</span>
                </div>
              </div>

              <div className="flex flex-wrap gap-1 mt-2.5 pt-2 border-t border-slate-200/60 dark:border-slate-800/60">
                {sec.tickers.slice(0, 8).map((sym) => (
                  <Link
                    key={sym}
                    href={`/options?inspect=${encodeURIComponent(sym)}`}
                    className="px-1.5 py-0.5 rounded bg-white/90 dark:bg-[#091122] border border-terminal-border text-[10px] font-semibold text-slate-800 dark:text-slate-200 hover:border-sky-500 hover:text-sky-600 dark:hover:text-sky-300"
                  >
                    {sym}
                  </Link>
                ))}
                {sec.tickers.length > 8 && (
                  <span className="text-[10px] text-slate-500 px-1">+{sec.tickers.length - 8}</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Market Fear Breadth vs SPY Chart */}
      <section className="rounded-xl terminal-panel p-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-4 border-b border-terminal-border">
          <div>
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-amber-500" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('全市场恐慌广度时序 vs SPY 现价', 'Universe Fear Breadth Time-Series vs SPY Spot')}
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              {t(
                '追踪股票池中处于高看跌偏度、高 IV 分位或期限结构倒挂的标的占比，并与 SPY 价格叠加对照。',
                'Tracks % of universe tickers in High Put Skew, High historical IV percentile, or Term Backwardation against SPY price.'
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <div className="flex items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-950 border border-terminal-border">
              {[
                { id: 'fear' as const, zh: '高偏度 & 高IV %', en: 'High Skew & IV %' },
                { id: 'backwardation' as const, zh: '期限倒挂 %', en: 'Backwardation %' },
                { id: 'median_iv' as const, zh: '中位 ATM IV', en: 'Median ATM IV' },
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setBreadthMetric(m.id)}
                  className={`px-2.5 py-1 rounded ${
                    breadthMetric === m.id
                      ? 'bg-sky-600 text-white font-bold'
                      : 'text-slate-600 dark:text-slate-400'
                  }`}
                >
                  {isZh ? m.zh : m.en}
                </button>
              ))}
            </div>
            <div className="flex items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-950 border border-terminal-border">
              {[
                { label: '3M', days: 90 },
                { label: '6M', days: 180 },
                { label: '1Y', days: 365 },
                { label: t('全部', 'ALL'), days: 0 },
              ].map((opt) => (
                <button
                  key={opt.days}
                  type="button"
                  onClick={() => setLookback(opt.days)}
                  className={`px-2.5 py-1 rounded ${
                    lookback === opt.days
                      ? 'bg-amber-600 text-white font-bold'
                      : 'text-slate-600 dark:text-slate-400'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="h-[360px] mt-4 rounded-lg bg-white dark:bg-[#070c17] border border-terminal-border p-3">
          {loading ? (
            <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
              {t('正在计算全市场每日广度...', 'Computing daily universe breadth...')}
            </div>
          ) : data && data.breadth_series.length > 1 ? (
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data.breadth_series} margin={{ top: 10, right: 16, left: 2, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={42} />
                <YAxis
                  yAxisId="left"
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  unit="%"
                  domain={breadthMetric === 'median_iv' ? ['auto', 'auto'] : [0, 100]}
                  width={52}
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  tick={{ fontSize: 11, fill: isDark ? '#38bdf8' : '#0284c7' }}
                  tickFormatter={(v) => `$${Math.round(v)}`}
                  domain={['auto', 'auto']}
                  width={60}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                    borderColor: '#0284c7',
                    borderRadius: '6px',
                    fontSize: 12,
                  }}
                />
                {breadthMetric === 'fear' && (
                  <>
                    <Area
                      yAxisId="left"
                      type="monotone"
                      dataKey="high_skew_pct"
                      name={t('高偏度广度 (%)', 'High Skew Breadth (%)')}
                      stroke="#f43f5e"
                      fill="#f43f5e"
                      fillOpacity={0.14}
                      strokeWidth={1.8}
                      isAnimationActive={false}
                    />
                    <Area
                      yAxisId="left"
                      type="monotone"
                      dataKey="high_iv_pct"
                      name={t('高 IV 广度 (%)', 'High IV Breadth (%)')}
                      stroke="#f59e0b"
                      fill="#f59e0b"
                      fillOpacity={0.12}
                      strokeWidth={1.8}
                      isAnimationActive={false}
                    />
                  </>
                )}
                {breadthMetric === 'backwardation' && (
                  <Area
                    yAxisId="left"
                    type="monotone"
                    dataKey="backwardation_pct"
                    name={t('期限倒挂比例 (%)', 'Term Backwardation (%)')}
                    stroke="#ec4899"
                    fill="#ec4899"
                    fillOpacity={0.18}
                    strokeWidth={2}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                )}
                {breadthMetric === 'median_iv' && (
                  <Area
                    yAxisId="left"
                    type="monotone"
                    dataKey="median_atm_iv_pct"
                    name={t('全池中位 30D IV (%)', 'Universe Median 30D IV (%)')}
                    stroke="#f59e0b"
                    fill="#f59e0b"
                    fillOpacity={0.16}
                    strokeWidth={2}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                )}
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey="spy_price"
                  name={t('SPY 现价 ($)', 'SPY Spot ($)')}
                  stroke={isDark ? '#38bdf8' : '#0284c7'}
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          ) : (
            <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
              {t('暂无历史广度数据。', 'No historical breadth data available yet.')}
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
