'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts';
import { Layers, Plus, X } from 'lucide-react';
import { PeerCompareResponse } from '../../types/analytics';
import { fetchPeerComparison } from '../../lib/analyticsApi';
import { useTheme } from '../ThemeProvider';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';

const PALETTE = ['#38bdf8', '#f43f5e', '#22c55e', '#f59e0b', '#a855f7', '#06b6d4', '#fb923c', '#ec4899'];

const PEER_PRESETS = [
  { id: 'semis', zh: 'AI 半导体', en: 'AI Semis', symbols: ['NVDA', 'AMD', 'AVGO', 'SMH', 'MU'] },
  { id: 'hyperscalers', zh: '超大规模云厂', en: 'Hyperscalers', symbols: ['MSFT', 'AMZN', 'GOOG', 'META', 'ORCL'] },
  { id: 'crypto', zh: '加密与矿企', en: 'Crypto & Miners', symbols: ['MSTR', 'COIN', 'IBIT', 'MARA', 'CLSK'] },
  { id: 'macro', zh: '宏观 ETF', en: 'Macro ETFs', symbols: ['SPY', 'QQQ', 'HYG', 'GLD'] },
  { id: 'space', zh: '航天与国防', en: 'Space & Defense', symbols: ['RKLB', 'ASTS', 'LUNR', 'LMT', 'NOC'] },
];

type CompareMetric =
  | 'raw_skew_vol'
  | 'skew_score'
  | 'atm_iv_pct'
  | 'iv_rank'
  | 'term_slope_30_90'
  | 'vrp_vol';

interface PeerComparePanelProps {
  availableTickers: string[];
}

export const PeerComparePanel: React.FC<PeerComparePanelProps> = ({ availableTickers }) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [symbols, setSymbols] = useState<string[]>(['NVDA', 'AMD', 'AVGO', 'SMH']);
  const [addInput, setAddInput] = useState('');
  const [lookback, setLookback] = useState(180);
  const [metric, setMetric] = useState<CompareMetric>('raw_skew_vol');
  const [data, setData] = useState<PeerCompareResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const { options } = useMarketRefresh();
  useEffect(() => {
    if (symbols.length === 0) {
      setData(null);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    fetchPeerComparison(symbols, lookback, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setData(res);
      })
      .catch(() => {})
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [symbols, lookback, options.revision]);

  const handleAdd = (e: React.FormEvent) => {
    e.preventDefault();
    const sym = addInput.trim().toUpperCase();
    if (!sym || symbols.includes(sym) || symbols.length >= 8) return;
    setSymbols((prev) => [...prev, sym]);
    setAddInput('');
  };

  const skewLabel = data?.skew_score_method === 'cross_sectional_percentile'
    ? t('全池偏度截面百分位', 'Universe Skew Percentile')
    : t('52周偏度排名', '52W Skew Rank');
  const metricLabel = useMemo(() => {
    const map: Record<CompareMetric, string> = {
      raw_skew_vol: t('原始看跌偏度 (vol)', 'Raw Put Skew (vol)'),
      skew_score: skewLabel,
      atm_iv_pct: t('30D ATM IV (%)', '30D ATM IV (%)'),
      iv_rank: t('52周 IV 分位', '52W IV Rank'),
      term_slope_30_90: t('期限斜率 (30D−90D)', 'Term Slope (30D−90D)'),
      vrp_vol: t('方差风险溢价 (IV30−HV20)', 'VRP (IV30−HV20)'),
    };
    return map[metric];
  }, [metric, t, skewLabel]);

  return (
    <div className="space-y-5 font-mono">
      <section className="rounded-xl terminal-panel p-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-4 border-b border-terminal-border">
          <div>
            <div className="flex items-center gap-2">
              <Layers className="w-4 h-4 text-sky-500" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('多标的同业波动率横向对比', 'Multi-Ticker Peer Volatility Comparison')}
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              {t(
                '最多同时叠加对比 8 只标的，识别波动率离散度、相对偏度性价比与 VRP 价差。',
                'Compare up to 8 peers side-by-side to identify dispersion, relative skew cheapness, and VRP spreads.'
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={metric}
              onChange={(e) => setMetric(e.target.value as CompareMetric)}
              className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border text-slate-900 dark:text-white"
            >
              <option value="raw_skew_vol">{t('原始看跌偏度 (vol)', 'Raw Put Skew (vol)')}</option>
              <option value="skew_score">{skewLabel}</option>
              <option value="atm_iv_pct">{t('30D ATM IV (%)', '30D ATM IV (%)')}</option>
              <option value="iv_rank">{t('52周 IV 分位', '52W IV Rank')}</option>
              <option value="term_slope_30_90">{t('期限斜率 (30D−90D)', 'Term Slope (30D−90D)')}</option>
              <option value="vrp_vol">{t('方差风险溢价 (IV30−HV20)', 'VRP (IV30−HV20)')}</option>
            </select>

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

        {/* Peer Presets & Custom Symbol Adder */}
        <div className="flex flex-wrap items-center gap-2 py-3 border-b border-slate-200 dark:border-slate-800/70 text-xs">
          <span className="text-[11px] text-slate-500 uppercase">{t('预设组合:', 'PRESETS:')}</span>
          {PEER_PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setSymbols(p.symbols)}
              className="px-2.5 py-1 rounded bg-slate-50 dark:bg-[#091020] border border-terminal-border text-slate-700 dark:text-slate-300 hover:border-sky-500 text-[11px]"
            >
              {isZh ? p.zh : p.en}
            </button>
          ))}
          <form onSubmit={handleAdd} className="ml-auto flex items-center gap-1.5">
            <input
              type="text"
              list="universe-ticker-list"
              value={addInput}
              onChange={(e) => setAddInput(e.target.value.toUpperCase())}
              placeholder={t('添加代码...', 'Add symbol...')}
              className="w-28 px-2 py-1 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border text-xs uppercase text-slate-900 dark:text-white"
            />
            <datalist id="universe-ticker-list">
              {availableTickers.map((tk) => (
                <option key={tk} value={tk} />
              ))}
            </datalist>
            <button
              type="submit"
              className="px-2 py-1 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs flex items-center gap-0.5"
            >
              <Plus className="w-3 h-3" />
              {t('添加', 'Add')}
            </button>
          </form>
        </div>

        {/* Active Symbol Chips */}
        <div className="flex flex-wrap items-center gap-2 py-3">
          {symbols.map((sym, idx) => (
            <span
              key={sym}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white dark:bg-slate-900 border text-xs font-bold"
              style={{ borderColor: PALETTE[idx % PALETTE.length] }}
            >
              <span
                className="w-2 h-2 rounded-full"
                style={{ backgroundColor: PALETTE[idx % PALETTE.length] }}
              />
              {sym}
              <button
                type="button"
                onClick={() => setSymbols((prev) => prev.filter((s) => s !== sym))}
                className="text-slate-400 hover:text-rose-500"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
        </div>

        {/* Multi-Line Chart */}
        <div className="h-[380px] rounded-lg bg-white dark:bg-[#070c17] border border-terminal-border p-3">
          {loading ? (
            <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
              {t('正在加载同业波动率对比曲线...', 'Loading peer volatility comparison...')}
            </div>
          ) : data && data.series.length > 1 ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.series} margin={{ top: 10, right: 20, left: 0, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={42} />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748b' }}
                  domain={metric === 'skew_score' || metric === 'iv_rank' ? [0, 100] : ['auto', 'auto']}
                  unit={metric === 'atm_iv_pct' ? '%' : ''}
                />
                {(metric === 'term_slope_30_90' || metric === 'vrp_vol' || metric === 'raw_skew_vol') && (
                  <ReferenceLine y={0} stroke={isDark ? '#475569' : '#94a3b8'} strokeDasharray="4 4" />
                )}
                <Tooltip
                  contentStyle={{
                    backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                    borderColor: '#38bdf8',
                    borderRadius: '6px',
                    fontSize: 12,
                  }}
                />
                {symbols.map((sym, idx) => (
                  <Line
                    key={sym}
                    type="monotone"
                    dataKey={`${sym}__${metric}`}
                    name={`${sym} ${metricLabel}`}
                    stroke={PALETTE[idx % PALETTE.length]}
                    strokeWidth={2}
                    dot={false}
                    connectNulls={metric !== 'vrp_vol'}
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
              {t('请至少选择一只含历史数据的标的。', 'Select at least one symbol with historical data.')}
            </div>
          )}
        </div>
      </section>

      {/* Latest Side-by-Side Comparison Table */}
      {data && data.latest.length > 0 && (
        <section className="rounded-xl terminal-panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-terminal-border bg-slate-100 dark:bg-[#080d19] text-[11px] uppercase text-slate-500">
                  <th className="py-2.5 px-4">{t('标的', 'Ticker')}</th>
                  <th className="py-2.5 px-3 text-right">{t('现价', 'Spot')}</th>
                  <th className="py-2.5 px-3 text-right">{t('原始偏度', 'Raw Skew')}</th>
                  <th className="py-2.5 px-3 text-right">{t('偏度分位', 'Skew Rank')}</th>
                  <th className="py-2.5 px-3 text-right">30D ATM IV</th>
                  <th className="py-2.5 px-3 text-right">{t('IV 分位', 'IV Rank')}</th>
                  <th className="py-2.5 px-3 text-right">VRP (IV−HV20)</th>
                  <th className="py-2.5 px-3 text-right">{t('25Δ 蝶式', '25Δ Butterfly')}</th>
                  <th className="py-2.5 px-4 text-right">{t('期限斜率', 'Term Slope')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
                {data.latest.map((row) => (
                  <tr key={row.symbol} className="hover:bg-slate-50 dark:hover:bg-[#0f182c]">
                    <td className="py-2.5 px-4 font-bold text-slate-900 dark:text-white">{row.symbol}</td>
                    <td className="py-2.5 px-3 text-right">
                      {row.spot != null ? `$${row.spot.toFixed(2)}` : 'N/A'}
                    </td>
                    <td className="py-2.5 px-3 text-right font-semibold text-sky-600 dark:text-sky-400">
                      {row.raw_skew_vol != null ? `${row.raw_skew_vol >= 0 ? '+' : ''}${row.raw_skew_vol.toFixed(1)}v` : 'N/A'}
                    </td>
                    <td className="py-2.5 px-3 text-right font-bold">
                      {row.skew_score != null ? Math.round(row.skew_score) : 'N/A'}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      {row.atm_iv_pct != null ? `${row.atm_iv_pct.toFixed(1)}%` : 'N/A'}
                    </td>
                    <td className="py-2.5 px-3 text-right font-bold text-amber-600 dark:text-amber-400">
                      {row.iv_rank != null ? Math.round(row.iv_rank) : 'N/A'}
                    </td>
                    <td className="py-2.5 px-3 text-right font-semibold">
                      {row.vrp_vol != null ? (
                        <span className={row.vrp_vol >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}>
                          {row.vrp_vol >= 0 ? '+' : ''}{row.vrp_vol.toFixed(1)}v
                        </span>
                      ) : 'N/A'}
                    </td>
                    <td className="py-2.5 px-3 text-right text-purple-600 dark:text-purple-400">
                      {row.butterfly_25d_vol != null ? `${row.butterfly_25d_vol >= 0 ? '+' : ''}${row.butterfly_25d_vol.toFixed(2)}v` : 'N/A'}
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      {row.term_slope_30_90 != null ? `${row.term_slope_30_90 >= 0 ? '+' : ''}${row.term_slope_30_90.toFixed(2)}v` : 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
};
