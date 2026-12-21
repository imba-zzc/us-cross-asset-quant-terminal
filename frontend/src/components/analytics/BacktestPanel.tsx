'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  ComposedChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  Cell,
} from 'recharts';
import { History, SlidersHorizontal, Play, Loader2 } from 'lucide-react';
import { BacktestResponse, CustomBacktestResponse } from '../../types/analytics';
import { fetchCustomSignalBacktest, fetchRegimeBacktest } from '../../lib/analyticsApi';
import { useTheme } from '../ThemeProvider';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';

interface BacktestPanelProps {
  availableTickers: string[];
}

export const BacktestPanel: React.FC<BacktestPanelProps> = ({ availableTickers }) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [mode, setMode] = useState<'regime' | 'custom'>('regime');
  const [scope, setScope] = useState<string>('ALL');
  const [horizon, setHorizon] = useState<'5d' | '10d' | '20d'>('10d');
  const [cooldownDays, setCooldownDays] = useState<number>(0);
  const [transitionsOnly, setTransitionsOnly] = useState<boolean>(false);
  const [liquidityFilter, setLiquidityFilter] = useState<string>('all');

  const [data, setData] = useState<BacktestResponse | null>(null);
  const [loading, setLoading] = useState(true);

  // Custom Signal Backtester state
  const [cHorizon, setCHorizon] = useState<number>(10);
  const [cDir, setCDir] = useState<'long' | 'short'>('long');
  const [cSkewMin, setCSkewMin] = useState<string>('80');
  const [cSkewMax, setCSkewMax] = useState<string>('');
  const [cIvMin, setCIvMin] = useState<string>('');
  const [cIvMax, setCIvMax] = useState<string>('35');
  const [cVrpMin, setCVrpMin] = useState<string>('');
  const [cTermMin, setCTermMin] = useState<string>('');
  const [cCooldown, setCCooldown] = useState<number>(5);
  const [customRes, setCustomRes] = useState<CustomBacktestResponse | null>(null);
  const [runningCustom, setRunningCustom] = useState(false);
  const [failed, setFailed] = useState(false);
  const inputKey = JSON.stringify([scope, liquidityFilter, cHorizon, cDir, cSkewMin, cSkewMax,
    cIvMin, cIvMax, cVrpMin, cTermMin, cCooldown]);
  const [resultKey, setResultKey] = useState('');
  const showCustom = inputKey === resultKey && customRes;
  const method = mode === 'regime' ? data?.skew_score_method : customRes?.skew_score_method;

  const { options, liquidity } = useMarketRefresh();
  useEffect(() => {
    if (mode !== 'regime') return;
    const controller = new AbortController();
    setLoading(true);
    setData(null);
    setFailed(false);
    fetchRegimeBacktest(scope, [5, 10, 20], 0, controller.signal, {
      cooldownDays,
      transitionsOnly,
      liquidityFilter,
    })
      .then((res) => {
        if (!controller.signal.aborted) setData(res);
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [mode, scope, cooldownDays, transitionsOnly, liquidityFilter, options.revision, liquidity.revision]);

  const handleRunCustom = async () => {
    setRunningCustom(true);
    setFailed(false);
    setCustomRes(null);
    try {
      const numOrUndef = (s: string) => (s.trim() !== '' && Number.isFinite(Number(s)) ? Number(s) : undefined);
      const res = await fetchCustomSignalBacktest({
        symbol: scope,
        horizon: cHorizon,
        direction: cDir,
        min_skew_score: numOrUndef(cSkewMin),
        max_skew_score: numOrUndef(cSkewMax),
        min_iv_rank: numOrUndef(cIvMin),
        max_iv_rank: numOrUndef(cIvMax),
        min_vrp: numOrUndef(cVrpMin),
        min_term_slope: numOrUndef(cTermMin),
        cooldown_days: cCooldown,
        liquidity_filter: liquidityFilter,
      });
      setResultKey(inputKey);
      setCustomRes(res);
    } catch {
      setFailed(true);
    } finally {
      setRunningCustom(false);
    }
  };

  useEffect(() => {
    if (mode === 'custom' && !customRes) {
      handleRunCustom();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  const chartData = useMemo(() => {
    if (!data?.regimes) return [];
    return data.regimes.map((r) => {
      const h = r.horizons?.[horizon];
      return {
        name: r.title,
        zh: r.zh_title,
        avgReturn: h?.avg_return_pct ?? null,
        hasSamples: (h?.samples ?? 0) > 0,
        samples: h?.samples ?? 0,
        winRate: h?.win_rate_pct ?? null,
        ivChg: h?.avg_iv_change_vol ?? null,
      };
    });
  }, [data, horizon]);

  return (
    <div className="space-y-5 font-mono">
      <section className="rounded-xl terminal-panel p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-4 border-b border-terminal-border">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <History className="w-4 h-4 text-emerald-500" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('3×3 象限条件回测与自定义多因子策略实验室', '3×3 Regime Conditional & Custom Multi-Factor Backtester')}
              </h2>
              <div className="flex items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-950 border border-terminal-border text-[11px] ml-1">
                <button
                  type="button"
                  onClick={() => setMode('regime')}
                  className={`px-2.5 py-0.5 rounded ${mode === 'regime' ? 'bg-emerald-600 text-white font-bold' : 'text-slate-600 dark:text-slate-400'}`}
                >
                  {t('3×3 象限矩阵', '3×3 Regimes')}
                </button>
                <button
                  type="button"
                  onClick={() => setMode('custom')}
                  className={`px-2.5 py-0.5 rounded flex items-center gap-1 ${mode === 'custom' ? 'bg-purple-600 text-white font-bold' : 'text-slate-600 dark:text-slate-400'}`}
                >
                  <SlidersHorizontal className="w-3 h-3" />
                  {t('自定义多因子回测', 'Custom Signal')}
                </button>
              </div>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              {t(
                'T 日信号在下一交易日 EOD 入场，持有期从入场日起按美股交易日计算。缺价窗口剔除，收益未扣交易成本。',
                'Signals enter at the next US session EOD. Horizons count sessions after entry. Trade stats exclude incomplete price paths and trading costs.'
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={scope}
              onChange={(e) => setScope(e.target.value)}
              className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border text-slate-900 dark:text-white"
            >
              <option value="ALL">
                {isZh ? `全市场股票池 (${availableTickers.length} 只)` : `ALL UNIVERSE (${availableTickers.length})`}
              </option>
              {availableTickers.map((tk) => (
                <option key={tk} value={tk}>{tk}</option>
              ))}
            </select>

            <select
              value={liquidityFilter}
              onChange={(e) => setLiquidityFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border text-slate-900 dark:text-white"
            >
              <option value="all">{t('宏观流动性：全部环境', 'Macro Liq: All Regimes')}</option>
              <option value="loose_normal">{t('宏观流动性：宽松 / 正常', 'Macro Liq: Loose / Normal')}</option>
              <option value="caution_stress">{t('宏观流动性：偏紧 / 压力', 'Macro Liq: Caution / Stress')}</option>
            </select>
          </div>
        </div>

        {failed && <p role="alert" className="text-xs text-rose-500">{t('回测失败，请检查参数后重试。', 'Backtest failed. Check inputs and retry.')}</p>}
        {method && <div className="text-xs text-sky-600 dark:text-sky-400">
          {method === 'cross_sectional_percentile'
            ? t('偏度评分 · 全池截面百分位', 'Skew · Universe percentile')
            : t('偏度评分 · 52 周排名（冷启动用校准基准）', 'Skew · 52W rank with cold-start baselines')}
          {liquidityFilter !== 'all' && t(' · 宏观数据按观察日筛选，可能含事后修订', ' · Macro data by observation date may include revisions')}
        </div>}
        {mode === 'regime' ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex flex-wrap items-center gap-3">
                <label className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                  <span>{t('同象限入场间隔', 'Cooldown:')}</span>
                  <select
                    value={cooldownDays}
                    onChange={(e) => setCooldownDays(Number(e.target.value))}
                    className="px-2 py-1 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border"
                  >
                    <option value={0}>{t('0天 (逐日全样本)', '0d (All days)')}</option>
                    <option value={5}>{t('5 交易日', '5d Cooldown')}</option>
                    <option value={10}>{t('10 交易日', '10d Cooldown')}</option>
                    <option value={20}>{t('20交易日', '20d Cooldown')}</option>
                  </select>
                </label>

                <label className="flex items-center gap-1.5 cursor-pointer text-slate-700 dark:text-slate-300 px-2.5 py-1 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                  <input
                    type="checkbox"
                    checked={transitionsOnly}
                    onChange={(e) => setTransitionsOnly(e.target.checked)}
                  />
                  <span>{t('仅统计象限跃迁当日 (Transitions Only)', 'Regime Transitions Only')}</span>
                </label>
              </div>

              <div className="flex items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-950 border border-terminal-border">
                {(['5d', '10d', '20d'] as const).map((h) => (
                  <button
                    key={h}
                    type="button"
                    onClick={() => setHorizon(h)}
                    className={`px-2.5 py-1 rounded uppercase ${
                      horizon === h ? 'bg-emerald-600 text-white font-bold' : 'text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    +{h}
                  </button>
                ))}
              </div>
            </div>

            <div className="h-[280px] rounded-lg bg-white dark:bg-[#070c17] border border-terminal-border p-3">
              {loading ? (
                <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
                  {t('正在运行本地 SQLite 象限前瞻收益审计...', 'Running offline SQLite regime audit...')}
                </div>
              ) : chartData.some((d) => d.hasSamples) ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 24 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} vertical={false} />
                    <XAxis dataKey={isZh ? 'zh' : 'name'} tick={{ fontSize: 10, fill: '#64748b' }} interval={0} angle={-15} textAnchor="end" />
                    <YAxis tick={{ fontSize: 11, fill: '#64748b' }} unit="%" />
                    <ReferenceLine y={0} stroke={isDark ? '#475569' : '#94a3b8'} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                        borderColor: '#10b981',
                        borderRadius: '6px',
                        fontSize: 12,
                      }}
                      formatter={(val: any, _name: string, props: any) => [
                        `${Number(val) >= 0 ? '+' : ''}${Number(val).toFixed(2)}% (n=${props?.payload?.samples ?? 0}, ${t('胜率', 'Win')} ${props?.payload?.winRate ?? 'N/A'}%)`,
                        isZh ? `平均 +${horizon.toUpperCase()} 现价收益` : `Avg +${horizon.toUpperCase()} Return`,
                      ]}
                    />
                    <Bar dataKey="avgReturn" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                      {chartData.map((entry, index) => (
                        <Cell
                          key={`cell-${index}`}
                          fill={entry.avgReturn == null ? '#475569' : entry.avgReturn >= 0 ? '#10b981' : '#f43f5e'}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="w-full h-full flex items-center justify-center text-slate-500 text-xs">
                  {t('当前过滤条件下暂无符合样本。', 'No matching historical observations for current filters.')}
                </div>
              )}
            </div>

            {data?.regimes && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead className="bg-slate-100 dark:bg-[#091122] text-[10px] text-slate-500 uppercase">
                    <tr>
                      <th className="p-2 text-left">{t('象限名称', 'Regime')}</th>
                      <th className="p-2 text-right">{t('样本数', 'Samples')}</th>
                      <th className="p-2 text-right">{t('缺价剔除', 'Price gaps')}</th>
                      <th className="p-2 text-right">{t(`+${horizon} 均值收益`, `+${horizon} Avg Ret`)}</th>
                      <th className="p-2 text-right">{t('中位数收益', 'Median')}</th>
                      <th className="p-2 text-right">{t('胜率', 'Win Rate')}</th>
                      <th className="p-2 text-right">{t('平均最大回撤', 'Avg Max DD')}</th>
                      <th className="p-2 text-right">{t('平均 IV 变动', 'Avg IV Δ')}</th>
                      <th className="p-2 text-right">{t('平均偏度变动', 'Avg Skew Δ')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {data.regimes.map((r) => {
                      const h = r.horizons?.[horizon];
                      return (
                        <tr key={r.regime_key} className="hover:bg-slate-50 dark:hover:bg-slate-900/40">
                          <td className="p-2 font-bold text-slate-900 dark:text-white">{isZh ? r.zh_title : r.title}</td>
                          <td className="p-2 text-right">{h?.samples ?? 0}</td>
                          <td className="p-2 text-right text-amber-600 dark:text-amber-400">{h?.skipped_missing_prices ?? 'N/A'}</td>
                          <td className={`p-2 text-right font-bold ${(h?.avg_return_pct ?? 0) >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                            {h?.avg_return_pct != null ? `${h.avg_return_pct >= 0 ? '+' : ''}${h.avg_return_pct.toFixed(2)}%` : 'N/A'}
                          </td>
                          <td className="p-2 text-right">
                            {h?.median_return_pct != null ? `${h.median_return_pct >= 0 ? '+' : ''}${h.median_return_pct.toFixed(2)}%` : 'N/A'}
                          </td>
                          <td className="p-2 text-right">{h?.win_rate_pct != null ? `${h.win_rate_pct.toFixed(1)}%` : 'N/A'}</td>
                          <td className="p-2 text-right text-rose-500">
                            {h?.avg_max_drawdown_pct != null ? `${h.avg_max_drawdown_pct.toFixed(2)}%` : 'N/A'}
                          </td>
                          <td className="p-2 text-right text-sky-600 dark:text-sky-400">
                            {h?.avg_iv_change_vol != null ? `${h.avg_iv_change_vol >= 0 ? '+' : ''}${h.avg_iv_change_vol.toFixed(2)}v` : 'N/A'}
                          </td>
                          <td className="p-2 text-right">
                            {h?.avg_skew_change_vol != null ? `${h.avg_skew_change_vol >= 0 ? '+' : ''}${h.avg_skew_change_vol.toFixed(2)}v` : 'N/A'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </>
        ) : (
          /* Custom Multi-Factor Signal Backtester */
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-9 gap-2 text-xs">
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">{t('方向', 'Dir')}</span>
                <select value={cDir} onChange={(e) => setCDir(e.target.value as any)} className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                  <option value="long">LONG</option>
                  <option value="short">SHORT</option>
                </select>
              </label>
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">{t('持有交易日', 'Sessions')}</span>
                <input type="number" min={1} max={60} value={cHorizon} onChange={(e) => setCHorizon(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border" />
              </label>
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">Skew ≥</span>
                <input type="number" value={cSkewMin} onChange={(e) => setCSkewMin(e.target.value)} placeholder="0" className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border" />
              </label>
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">Skew ≤</span>
                <input type="number" value={cSkewMax} onChange={(e) => setCSkewMax(e.target.value)} placeholder="100" className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border" />
              </label>
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">IVR ≥</span>
                <input type="number" value={cIvMin} onChange={(e) => setCIvMin(e.target.value)} placeholder="0" className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border" />
              </label>
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">IVR ≤</span>
                <input type="number" value={cIvMax} onChange={(e) => setCIvMax(e.target.value)} placeholder="100" className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border" />
              </label>
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">VRP ≥</span>
                <input type="number" value={cVrpMin} onChange={(e) => setCVrpMin(e.target.value)} placeholder="e.g. 5" className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border" />
              </label>
              <label className="space-y-0.5">
                <span className="text-[10px] text-slate-500">{t('冷却期', 'Cool')}</span>
                <input type="number" min={0} max={60} value={cCooldown} onChange={(e) => setCCooldown(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border" />
              </label>
              <div className="flex items-end">
                <button
                  type="button"
                  disabled={runningCustom}
                  onClick={handleRunCustom}
                  className="w-full px-3 py-1.5 rounded bg-purple-600 hover:bg-purple-500 text-white font-bold flex items-center justify-center gap-1"
                >
                  {runningCustom ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                  {t('回测', 'Run')}
                </button>
              </div>
            </div>

            {customRes && !showCustom && <p className="text-xs text-slate-500">
              {t('参数已更改，请重新运行回测。', 'Inputs changed. Run again to update the results.')}
            </p>}
            {showCustom && customRes && (
              <>
                <div className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                  <p>{t('净值按在持信号逐日等权，每日再平衡，空仓收益为零。夏普率按日收益年化。', 'Daily equity rebalances equally across active signals. Idle cash earns zero. Sharpe uses daily returns.')}</p>
                  {customRes.term_filter_active && <p className="text-amber-500">
                    {t('期限因子覆盖', 'Term factor coverage')} {customRes.term_observations} / {customRes.valid_observations}
                    {' · '}{t('缺少合格期限数据的观测不产生信号', 'Observations without eligible tenors cannot generate signals')}
                  </p>}
                  <p>{t('入场缺价', 'Missing entry')} {customRes.skipped_missing_entry} · {t('持仓缺价', 'Missing marks')} {customRes.skipped_missing_path} · {t('尚未到期', 'Open')} {customRes.open_positions}</p>
                  {customRes.equity_status === 'missing_mark' && (
                    <p role="status" className="text-amber-600 dark:text-amber-400">
                      {customRes.equity_gap_date} · {t('持仓缺少标的价格，净值曲线在缺口前停止。全期夏普率与最大回撤不可得，单笔统计仍使用全部完整窗口。',
                        'A holding lacks a price. The curve stops before this gap. Full-period Sharpe and drawdown are unavailable. Trade statistics include all complete windows.')}
                    </p>
                  )}
                  {customRes.equity_status === 'insolvent' && <p className="text-rose-500">{t('净值耗尽，曲线已停止。', 'Equity depleted. Curve stopped.')}</p>}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-6 gap-2.5 text-center">
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('完整交易', 'Closed trades')}</div>
                    <div className="text-base font-bold text-slate-900 dark:text-white">{customRes.samples}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('单笔均值', 'Avg trade')}</div>
                    <div className={`text-base font-bold ${(customRes.avg_return_pct ?? 0) >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                      {customRes.avg_return_pct != null ? `${customRes.avg_return_pct >= 0 ? '+' : ''}${customRes.avg_return_pct.toFixed(2)}%` : 'N/A'}
                    </div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('胜率', 'Win Rate')}</div>
                    <div className="text-base font-bold text-sky-600 dark:text-sky-400">
                      {customRes.win_rate_pct != null ? `${customRes.win_rate_pct.toFixed(1)}%` : 'N/A'}
                    </div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('盈亏比 PF', 'Profit Factor')}</div>
                    <div className="text-base font-bold text-purple-600 dark:text-purple-400">
                      {customRes.profit_factor != null ? customRes.profit_factor.toFixed(2) : 'N/A'}
                    </div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">Sharpe</div>
                    <div className="text-base font-bold text-amber-600 dark:text-amber-400">
                      {customRes.sharpe_approx != null ? customRes.sharpe_approx.toFixed(2) : 'N/A'}
                    </div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('最大回撤', 'Max DD')}</div>
                    <div className="text-base font-bold text-rose-500">
                      {customRes.max_equity_drawdown_pct != null ? `${customRes.max_equity_drawdown_pct.toFixed(2)}%` : 'N/A'}
                    </div>
                  </div>
                </div>

                {customRes.equity_curve.length >= 2 && (
                  <div className="h-[240px] rounded-lg bg-white dark:bg-[#070c17] border border-terminal-border p-3">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart data={customRes.equity_curve} margin={{ top: 6, right: 12, bottom: 2, left: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} />
                        <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#64748b' }} minTickGap={30} />
                        <YAxis tick={{ fontSize: 10, fill: '#64748b' }} domain={['auto', 'auto']} />
                        <ReferenceLine y={100} stroke="#94a3b8" strokeDasharray="3 3" />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: isDark ? '#091122' : '#fff',
                            borderColor: '#a855f7',
                            fontSize: '11px',
                          }}
                        />
                        <Area type="linear" dataKey="equity" name={t('等权策略净值 (基数100)', 'Equal-Weight Equity (Base 100)')} stroke="#a855f7" fill="#a855f7" fillOpacity={0.18} strokeWidth={2.2} dot={false} isAnimationActive={false} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
