'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
} from 'recharts';
import { Network, ArrowUpRight } from 'lucide-react';
import { DispersionResponse } from '../../types/analytics';
import { fetchDispersionAnalytics } from '../../lib/analyticsApi';
import { useTheme } from '../ThemeProvider';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';
import { localizeSector } from '../../lib/i18n';

export const DispersionPanel: React.FC = () => {
  const { theme } = useTheme();
  const { isZh, locale, t } = useLanguage();
  const isDark = theme === 'dark';

  const [lookback, setLookback] = useState(180);
  const [focusBasket, setFocusBasket] = useState('qqq_mag7');
  const [data, setData] = useState<DispersionResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const { options } = useMarketRefresh();
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setData(null);
    fetchDispersionAnalytics(lookback, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setData(res);
      })
      .catch(() => {})
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [lookback, options.revision]);

  if (loading) {
    return (
      <div className="py-20 text-center font-mono text-xs text-slate-500">
        {t('正在计算指数与成分股隐含相关性及波动率离散度...', 'Computing implied correlation proxy & volatility dispersion...')}
      </div>
    );
  }

  if (!data || !data.baskets.length) {
    return (
      <div className="py-16 text-center font-mono text-xs text-slate-500">
        {t('暂无有效期权波动率快照用于离散度计算。', 'No valid options snapshots available for dispersion analytics.')}
      </div>
    );
  }

  const gridStroke = isDark ? '#1e293b' : '#e2e8f0';
  const axisStroke = isDark ? '#64748b' : '#475569';
  const tooltipStyle = {
    backgroundColor: isDark ? '#091122' : '#ffffff',
    borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
    borderRadius: '8px',
    fontSize: '11px',
    fontFamily: 'monospace',
  };

  return (
    <div className="space-y-5 font-mono">
      {/* Top Implied Correlation & Dispersion Basket Cards */}
      <section className="rounded-xl terminal-panel p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Network className="w-4 h-4 text-cyan-500" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('隐含相关性与波动率离散度监控 (Implied Correlation & Dispersion)', 'Implied Correlation & Volatility Dispersion Monitor')}
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {t(
                '用本地估算的 ATM IV 反推 ETF 与所选等权篮子的隐含相关性代理。自选股票及权重可能与 ETF 实际持仓不同。',
                'Local ATM IV estimates imply a correlation proxy for each ETF against a selected equal-weight basket. Stocks and weights may differ from ETF holdings.'
              )}
            </p>
          </div>
          <div className="flex items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-950 border border-terminal-border text-xs">
            {[
              { label: '3M', days: 90 },
              { label: '6M', days: 180 },
              { label: '1Y', days: 365 },
            ].map((opt) => (
              <button
                key={opt.days}
                type="button"
                onClick={() => setLookback(opt.days)}
                className={`px-2.5 py-1 rounded ${
                  lookback === opt.days ? 'bg-cyan-600 text-white font-bold' : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {data.baskets.map((b) => {
            const active = focusBasket === b.id;
            return (
              <button
                key={b.id}
                type="button"
                onClick={() => setFocusBasket(b.id)}
                className={`text-left p-4 rounded-xl border transition-all ${
                  active
                    ? 'bg-cyan-50/70 dark:bg-cyan-950/30 border-cyan-500 shadow-sm'
                    : 'bg-white dark:bg-[#080e1d] border-terminal-border hover:border-cyan-500/50'
                }`}
              >
                <div className="flex items-center justify-between text-xs font-bold text-slate-900 dark:text-white">
                  <span>{isZh ? b.title_zh : b.title_en}</span>
                  <span className="text-[10px] text-slate-500">n={b.constituent_count}</span>
                </div>
                <div className="grid grid-cols-2 gap-2 mt-3">
                  <div>
                    <div className="text-[10px] text-slate-500 uppercase">{t('隐含相关性代理 ρ', 'Implied Corr Proxy')}</div>
                    <div className="text-xl font-bold text-cyan-600 dark:text-cyan-400">
                      {b.implied_correlation_pct != null ? `${b.implied_correlation_pct.toFixed(1)}%` : 'N/A'}
                    </div>
                    {b.correlation_status === 'infeasible' && (
                      <div className="text-[10px] text-amber-500">
                        {t('等相关模型无法匹配当前输入', 'Equal-correlation model cannot match these inputs')}
                      </div>
                    )}
                    {b.correlation_status === 'insufficient_data' && (
                      <div className="text-[10px] text-slate-500">{t('有效数据不足', 'Insufficient data')}</div>
                    )}
                    {b.correlation_status === 'invalid_input' && (
                      <div className="text-[10px] text-amber-500">{t('输入无效', 'Invalid inputs')}</div>
                    )}
                    {b.corr_valid_count != null && (
                      <div className="text-[10px] text-slate-500">{t('有效样本', 'Valid dates')} {b.corr_valid_count}</div>
                    )}
                    {b.corr_percentile != null && (
                      <div className="text-[10px] text-slate-500">
                        {t('分位', 'Pct')} {b.corr_percentile.toFixed(0)}%
                      </div>
                    )}
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500 uppercase">{t('IV 离散度', 'IV Dispersion')}</div>
                    <div className="text-xl font-bold text-amber-600 dark:text-amber-400">
                      {b.dispersion_vol_points != null ? `${b.dispersion_vol_points >= 0 ? '+' : ''}${b.dispersion_vol_points.toFixed(1)}v` : 'N/A'}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      {b.index_symbol} {b.index_iv_pct != null ? `${b.index_iv_pct.toFixed(1)}%` : 'N/A'}
                    </div>
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        {/* Historical Implied Correlation & Dispersion Chart */}
        {data.series.length >= 2 && (
          <div className="h-[300px] pt-2">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data.series} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 10 }} minTickGap={30} />
                <YAxis yAxisId="left" stroke={axisStroke} tick={{ fontSize: 10 }} domain={[-100, 100]} tickFormatter={(v) => `${v}%`} />
                <YAxis yAxisId="right" orientation="right" stroke={axisStroke} tick={{ fontSize: 10 }} tickFormatter={(v) => `${v}v`} />
                <ReferenceLine yAxisId="left" y={0} stroke={axisStroke} strokeDasharray="3 3" />
                <Tooltip filterNull={false} content={({ active, payload, label }) => {
                  if (!active || !payload?.length) return null;
                  return (
                    <div className="border p-2" style={tooltipStyle}>
                      <div>{label}</div>
                      {payload.map(({ dataKey, value, name, color }) => {
                        const corr = String(dataKey).endsWith('__corr_pct');
                        const formatted = value == null ? 'N/A' : `${Number(value).toFixed(corr ? 1 : 2)}${corr ? '%' : 'v'}`;
                        return <div key={String(dataKey)} style={{ color }}>{name} {formatted}</div>;
                      })}
                    </div>
                  );
                }} />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line
                  yAxisId="left"
                  type="monotone"
                  dataKey={`${focusBasket}__corr_pct`}
                  name={t('等权隐含相关性代理 ρ (%, 左)', 'Equal-weight implied ρ proxy (%, L)')}
                  stroke="#06b6d4"
                  strokeWidth={2.4}
                  dot={false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
                <Line
                  yAxisId="right"
                  type="monotone"
                  dataKey={`${focusBasket}__disp_vol`}
                  name={t('波动率离散度 (个股中位−指数, vol, 右)', 'IV Dispersion (Med Stock − Idx, vol, R)')}
                  stroke="#f59e0b"
                  strokeWidth={2.1}
                  dot={false}
                  connectNulls={false}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* Cross-Sectional Relative Skew & Vol Ratio vs SPY Leaderboard */}
      <section className="rounded-xl terminal-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 dark:text-white">
              {t('相对大盘偏度与波动率倍数排行 (vs SPY)', 'Relative Put Skew & Volatility Ratio Leaderboard (vs SPY)')}
            </h3>
            <div className="text-[11px] text-slate-500 mt-0.5">
              SPY ATM IV: <strong>{data.spy_atm_iv_pct != null ? `${data.spy_atm_iv_pct.toFixed(1)}%` : 'N/A'}</strong> · SPY Raw Skew:{' '}
              <strong>{data.spy_raw_skew_vol != null ? `${data.spy_raw_skew_vol >= 0 ? '+' : ''}${data.spy_raw_skew_vol.toFixed(2)}v` : 'N/A'}</strong>
            </div>
          </div>
        </div>
        <div className="overflow-x-auto max-h-[380px] overflow-y-auto">
          <table className="w-full text-xs border-collapse">
            <thead className="sticky top-0 bg-slate-100 dark:bg-[#091122] text-[11px] text-slate-500 uppercase">
              <tr>
                <th className="p-2 text-left">{t('代码', 'Symbol')}</th>
                <th className="p-2 text-left">{t('板块', 'Sector')}</th>
                <th className="p-2 text-right">ATM IV</th>
                <th className="p-2 text-right">{t('相对 SPY 波比', 'Vol / SPY')}</th>
                <th className="p-2 text-right">{t('原始偏度', 'Raw Skew')}</th>
                <th className="p-2 text-right">{t('相对 SPY 偏度', 'Skew − SPY')}</th>
                <th className="p-2 text-right">Skew Rank</th>
                <th className="p-2 text-right">IV Rank</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border">
              {data.relative_rankings.slice(0, 40).map((row) => (
                <tr key={row.symbol} className="hover:bg-slate-50 dark:hover:bg-slate-900/40">
                  <td className="p-2 font-bold">
                    <Link href={`/options?inspect=${encodeURIComponent(row.symbol)}`} className="text-sky-600 dark:text-sky-400 hover:underline inline-flex items-center gap-0.5">
                      {row.symbol}
                      <ArrowUpRight className="w-3 h-3 opacity-60" />
                    </Link>
                  </td>
                  <td className="p-2 text-slate-500">{localizeSector(row.sector, locale, row.sector)}</td>
                  <td className="p-2 text-right">{row.atm_iv_pct != null ? `${row.atm_iv_pct.toFixed(1)}%` : 'N/A'}</td>
                  <td className="p-2 text-right font-semibold text-purple-600 dark:text-purple-400">
                    {row.vol_ratio_vs_spy != null ? `${row.vol_ratio_vs_spy.toFixed(2)}x` : 'N/A'}
                  </td>
                  <td className="p-2 text-right">
                    {row.raw_skew_vol != null ? `${row.raw_skew_vol >= 0 ? '+' : ''}${row.raw_skew_vol.toFixed(2)}v` : 'N/A'}
                  </td>
                  <td
                    className={`p-2 text-right font-bold ${
                      (row.relative_skew_vs_spy ?? 0) > 2
                        ? 'text-rose-600 dark:text-rose-400'
                        : (row.relative_skew_vs_spy ?? 0) < -2
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : 'text-slate-600 dark:text-slate-300'
                    }`}
                  >
                    {row.relative_skew_vs_spy != null ? `${row.relative_skew_vs_spy >= 0 ? '+' : ''}${row.relative_skew_vs_spy.toFixed(2)}v` : 'N/A'}
                  </td>
                  <td className="p-2 text-right">{row.skew_score != null ? Math.round(row.skew_score) : 'N/A'}</td>
                  <td className="p-2 text-right">{row.iv_rank != null ? Math.round(row.iv_rank) : 'N/A'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
