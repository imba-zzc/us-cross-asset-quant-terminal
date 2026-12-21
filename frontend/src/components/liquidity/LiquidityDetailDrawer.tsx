'use client';

import React, { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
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
  AlertTriangle,
  BookOpen,
  ExternalLink,
  Info,
  Loader2,
  Scale,
  X,
} from 'lucide-react';
import {
  LiquidityIndicatorCard,
  LiquidityIndicatorHistoryResponse,
} from '../../types/liquidity';
import { fetchLiquidityIndicatorHistory } from '../../lib/liquidityApi';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { formatFrequency, getRegimeVisual } from './regimeStyles';

interface LiquidityDetailDrawerProps {
  indicator: LiquidityIndicatorCard | null;
  onClose: () => void;
}

export const LiquidityDetailDrawer: React.FC<LiquidityDetailDrawerProps> = ({
  indicator,
  onClose,
}) => {
  const { theme } = useTheme();
  const { locale, isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [lookback, setLookback] = useState<number>(730);
  const [detail, setDetail] = useState<LiquidityIndicatorHistoryResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!indicator) {
      setDetail(null);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    fetchLiquidityIndicatorHistory(indicator.id, lookback, controller.signal)
      .then((res) => setDetail(res))
      .catch((err) => {
        if (err?.name !== 'AbortError') console.error('Failed loading indicator history:', err);
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [indicator, lookback]);

  useEffect(() => {
    if (!indicator) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [indicator, onClose]);

  if (!indicator) return null;

  const activeInd = detail?.indicator || indicator;
  const history = detail?.history || indicator.sparkline;
  const vis = getRegimeVisual(activeInd.status, isDark);
  const gridStroke = isDark ? '#1e293b' : '#e2e8f0';
  const axisStroke = isDark ? '#64748b' : '#475569';

  const isRde = activeInd.id === 'rde';
  const rdeChartData = isRde
    ? history.map((pt) => ({
        date: pt.date,
        value: pt.value,
        p16: pt.meta?.p16 ?? null,
        p84: pt.meta?.p84 ?? null,
        p025: pt.meta?.p025 ?? null,
        p975: pt.meta?.p975 ?? null,
      }))
    : history;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className="relative w-full max-w-2xl bg-white dark:bg-[#080e1c] border-l border-terminal-border h-full overflow-y-auto p-6 shadow-2xl z-10">
        {/* Top Close & Title */}
        <div className="flex items-start justify-between gap-4 pb-4 border-b border-terminal-border">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
                {isZh ? activeInd.name_zh : activeInd.name_en}
              </h2>
              {activeInd.is_core && (
                <span className="px-2 py-0.5 text-[11px] font-mono font-bold rounded bg-sky-100 dark:bg-sky-950 text-sky-700 dark:text-sky-300 border border-sky-300 dark:border-sky-800">
                  {t('核心指标', 'CORE')}
                </span>
              )}
              <span className={`px-2 py-0.5 text-[11px] font-mono font-semibold rounded-full border ${vis.badgeClass}`}>
                {isZh
                  ? activeInd.status_label_zh
                  : activeInd.status_label_en || activeInd.status_label_zh}
              </span>
            </div>
            <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-1">
              {isZh ? activeInd.name_en : activeInd.source_series} ·{' '}
              {isZh ? activeInd.pillar_zh : activeInd.pillar_en || activeInd.pillar_zh} ·{' '}
              {formatFrequency(activeInd.frequency, locale)}
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label={t('关闭指标详情抽屉', 'Close detail drawer')}
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Hero Metrics Bar */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 my-4 font-mono">
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-[#0c1528] border border-terminal-border">
            <div className="text-[11px] text-slate-500">{t('最新真实读数', 'Latest Official Reading')}</div>
            <div className={`text-xl font-bold mt-0.5 ${vis.textClass}`}>{activeInd.display_value}</div>
            <div className="text-[10px] text-slate-500 mt-0.5">{activeInd.latest_date || 'N/A'}</div>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-[#0c1528] border border-terminal-border">
            <div className="text-[11px] text-slate-500">{t('1期 / 1月变动', '1P / 1M Change')}</div>
            <div className="text-sm font-bold text-slate-900 dark:text-slate-100 mt-1">
              {activeInd.change_1p_text || 'N/A'}
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5">
              1M: {activeInd.change_1m_text || 'N/A'}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-[#0c1528] border border-terminal-border">
            <div className="text-[11px] text-slate-500">{t('近1年分位', '1Y Percentile')}</div>
            <div className="text-xl font-bold text-slate-900 dark:text-slate-100 mt-0.5">
              {activeInd.percentile_1y !== null ? `${activeInd.percentile_1y.toFixed(0)}%` : 'N/A'}
            </div>
            <div className="text-[10px] text-slate-500 mt-0.5">
              {isZh ? `样本: ${activeInd.sample_count} 条` : `Samples: ${activeInd.sample_count}`}
            </div>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-[#0c1528] border border-terminal-border">
            <div className="text-[11px] text-slate-500">{t('压力分 (0–100)', 'Stress Score (0–100)')}</div>
            <div className={`text-xl font-bold mt-0.5 ${vis.textClass}`}>
              {activeInd.stress_score !== null ? Math.round(activeInd.stress_score) : t('参考项', 'Context')}
            </div>
            <div className="text-[10px] text-slate-500 mt-0.5">
              {activeInd.direction === 'higher_is_worse'
                ? t('越高越紧', 'Higher = Tighter')
                : activeInd.direction === 'lower_is_worse'
                ? t('越低越紧', 'Lower = Tighter')
                : t('结构参考', 'Contextual Ref')}
            </div>
          </div>
        </div>

        {/* Dynamic Reading Interpretation Callout */}
        <div className="rounded-xl p-4 bg-sky-50/70 dark:bg-sky-950/25 border border-sky-200 dark:border-sky-800/60 mb-5">
          <div className="flex items-center gap-2 text-xs font-bold text-sky-800 dark:text-sky-300 mb-1.5">
            <Info className="w-4 h-4 shrink-0" />
            <span>
              {t('当前读数动态解读', 'Live Reading Diagnosis')} ·{' '}
              {isZh
                ? activeInd.reading_headline_zh
                : activeInd.reading_headline_en || activeInd.reading_headline_zh}
            </span>
          </div>
          <p className="text-sm leading-relaxed text-slate-800 dark:text-slate-200">
            {isZh
              ? activeInd.reading_interpretation_zh
              : activeInd.reading_interpretation_en || activeInd.reading_interpretation_zh}
          </p>
        </div>

        {/* Full Historical Trend Chart */}
        <div className="rounded-xl p-4 bg-slate-50 dark:bg-[#0b1325] border border-terminal-border mb-5">
          <div className="flex items-center justify-between mb-3">
            <span className="text-xs font-mono font-bold text-slate-800 dark:text-slate-200">
              {t('历史走势与阈值参考线', 'Historical Trend & Thresholds')} ({activeInd.unit || 'Index'})
            </span>
            <div className="flex items-center gap-1 font-mono text-[11px]">
              {[90, 365, 730, 1825, 0].map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => setLookback(d)}
                  className={`px-2 py-0.5 rounded border transition-colors ${
                    lookback === d
                      ? 'bg-sky-600 text-white border-sky-500 font-bold'
                      : 'bg-terminal-surface border-terminal-border text-slate-500 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  {d === 0 ? t('全部', 'ALL') : d === 90 ? '90D' : d === 365 ? '1Y' : d === 730 ? '2Y' : '5Y'}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="h-[240px] flex items-center justify-center text-slate-500 font-mono text-xs gap-2">
              <Loader2 className="w-4 h-4 animate-spin" />
              {t('正在加载完整历史序列...', 'Loading full historical series...')}
            </div>
          ) : history.length < 2 ? (
            <div className="h-[240px] flex items-center justify-center text-slate-500 font-mono text-xs">
              {t('暂无足够历史点绘制曲线', 'Insufficient historical observations to render chart')}
            </div>
          ) : (
            <div className="h-[260px]">
              <ResponsiveContainer width="100%" height="100%">
                {isRde ? (
                  <ComposedChart data={rdeChartData} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={30} />
                    <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? '#091122' : '#ffffff',
                        borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
                        borderRadius: '8px',
                        fontSize: '11px',
                        fontFamily: 'monospace',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                    <ReferenceLine y={0} stroke="#94a3b8" strokeDasharray="3 3" />
                    {activeInd.reference_lines.map((rl, idx) => (
                      <ReferenceLine
                        key={idx}
                        y={rl.value}
                        stroke={rl.color}
                        strokeDasharray="4 4"
                        label={{
                          value: isZh ? rl.label : rl.label_en || rl.label,
                          fill: rl.color,
                          fontSize: 10,
                          position: 'insideBottomLeft',
                        }}
                      />
                    ))}
                    <Line type="monotone" dataKey="p975" name="97.5%" stroke="#64748b" strokeDasharray="3 3" strokeWidth={1} dot={false} isAnimationActive={false} />
                    <Line type="monotone" dataKey="p025" name="2.5%" stroke="#64748b" strokeDasharray="3 3" strokeWidth={1} dot={false} isAnimationActive={false} />
                    <Line type="monotone" dataKey="p84" name="84%" stroke="#38bdf8" strokeWidth={1.2} strokeOpacity={0.65} dot={false} isAnimationActive={false} />
                    <Line type="monotone" dataKey="p16" name="16%" stroke="#38bdf8" strokeWidth={1.2} strokeOpacity={0.65} dot={false} isAnimationActive={false} />
                    <Line type="monotone" dataKey="value" name={t('RDE 中位数', 'RDE Median')} stroke="#fbbf24" strokeWidth={2.5} dot={false} isAnimationActive={false} />
                  </ComposedChart>
                ) : (
                  <AreaChart data={history} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
                    <defs>
                      <linearGradient id="drawer-area-grad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor={vis.strokeHex} stopOpacity={0.35} />
                        <stop offset="100%" stopColor={vis.strokeHex} stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={34} />
                    <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? '#091122' : '#ffffff',
                        borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
                        borderRadius: '8px',
                        fontSize: '11px',
                        fontFamily: 'monospace',
                      }}
                      formatter={(val: any) => [
                        typeof val === 'number' ? val.toFixed(activeInd.decimals) : val,
                        isZh ? activeInd.short_label : activeInd.short_label_en || activeInd.short_label,
                      ]}
                    />
                    {activeInd.reference_lines.map((rl, idx) => (
                      <ReferenceLine
                        key={idx}
                        y={rl.value}
                        stroke={rl.color}
                        strokeDasharray="4 4"
                        label={{
                          value: `${isZh ? rl.label : rl.label_en || rl.label} (${rl.value})`,
                          fill: rl.color,
                          fontSize: 10,
                          position: 'insideTopRight',
                        }}
                      />
                    ))}
                    <Area
                      type="monotone"
                      dataKey="value"
                      stroke={vis.strokeHex}
                      strokeWidth={2.2}
                      fill="url(#drawer-area-grad)"
                      dot={false}
                      isAnimationActive={false}
                    />
                  </AreaChart>
                )}
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Raw Audit Components */}
        {activeInd.components.length > 0 && (
          <div className="mb-5">
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400 mb-2">
              {t('原始构成与审计明细 (Audit Breakdown)', 'Raw Audit Breakdown')}
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {activeInd.components.map((comp, idx) => {
                const compLabel = isZh ? comp.label : comp.label_en || comp.label;
                const compNote = isZh ? comp.note : comp.note_en || comp.note;
                return (
                  <div
                    key={idx}
                    className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#0c1528] border border-terminal-border font-mono text-xs flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-slate-700 dark:text-slate-300 truncate">{compLabel}</div>
                      {(comp.date || compNote) && (
                        <div className="text-[10px] text-slate-500 truncate">
                          {[comp.date, compNote].filter(Boolean).join(' · ')}
                        </div>
                      )}
                    </div>
                    <div className="font-bold text-slate-900 dark:text-slate-100 shrink-0">
                      {comp.value_text}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Educational Guide: What It Measures & How to Read */}
        <div className="space-y-3 mb-5">
          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-[#0c1528] border border-terminal-border">
            <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800 dark:text-slate-200 mb-1">
              <BookOpen className="w-3.5 h-3.5 text-sky-500" />
              {t('指标含义 · 衡量什么？', 'What It Measures')}
            </div>
            <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              {isZh
                ? activeInd.what_it_measures_zh
                : activeInd.what_it_measures_en || activeInd.what_it_measures_zh}
            </p>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-[#0c1528] border border-terminal-border">
            <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800 dark:text-slate-200 mb-1">
              <Scale className="w-3.5 h-3.5 text-emerald-500" />
              {t('判读指南 · 如何解读读数变化？', 'How to Interpret Moves')}
            </div>
            <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              {isZh
                ? activeInd.how_to_read_zh
                : activeInd.how_to_read_en || activeInd.how_to_read_zh}
            </p>
          </div>
        </div>

        {/* Threshold Reference Table */}
        {activeInd.threshold_bands.length > 0 && (
          <div className="mb-5">
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400 mb-2">
              {t('读数区间判读参考表', 'Threshold Reference Table')}
            </h3>
            <div className="overflow-hidden rounded-xl border border-terminal-border">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-100 dark:bg-[#0f192d] font-mono text-[11px] text-slate-600 dark:text-slate-400">
                  <tr>
                    <th className="px-3 py-2">{t('状态', 'Regime')}</th>
                    <th className="px-3 py-2">{t('参考区间', 'Range')}</th>
                    <th className="px-3 py-2">{t('市场含义', 'Market Meaning')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-terminal-border bg-white dark:bg-[#080f1d]">
                  {activeInd.threshold_bands.map((b, idx) => {
                    const bVis = getRegimeVisual(b.regime as any, isDark);
                    return (
                      <tr key={idx}>
                        <td className="px-3 py-2 whitespace-nowrap">
                          <span className={`px-2 py-0.5 rounded-full text-[11px] font-mono border ${bVis.badgeClass}`}>
                            {isZh ? b.label_zh : b.label_en || b.label_zh}
                          </span>
                        </td>
                        <td className="px-3 py-2 font-mono font-semibold text-slate-800 dark:text-slate-200 whitespace-nowrap">
                          {b.range_text}
                        </td>
                        <td className="px-3 py-2 text-slate-600 dark:text-slate-300">
                          {isZh ? b.meaning_zh : b.meaning_en || b.meaning_zh}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Caveat & Official Data Source Footer */}
        {(isZh ? activeInd.caveat_zh : activeInd.caveat_en || activeInd.caveat_zh) && (
          <div className="p-3 rounded-xl bg-amber-50/70 dark:bg-amber-950/25 border border-amber-200 dark:border-amber-800/60 text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2 mb-4">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600 dark:text-amber-400" />
            <span>{isZh ? activeInd.caveat_zh : activeInd.caveat_en || activeInd.caveat_zh}</span>
          </div>
        )}

        <div className="p-3.5 rounded-xl bg-slate-100/80 dark:bg-[#0b1325] border border-terminal-border font-mono text-xs space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">{t('官方数据源：', 'Official Source:')}</span>
            <span className="text-slate-900 dark:text-slate-200 font-semibold">{activeInd.source_name}</span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-500">{t('序列代码：', 'Series ID:')}</span>
            <span className="text-sky-700 dark:text-sky-400">{activeInd.source_series}</span>
          </div>
          {activeInd.formula_text && (
            <div className="flex items-start justify-between gap-2">
              <span className="text-slate-500 shrink-0">{t('计算公式：', 'Formula:')}</span>
              <span className="text-slate-800 dark:text-slate-300 text-right">{activeInd.formula_text}</span>
            </div>
          )}
          {activeInd.source_url && (
            <div className="pt-1.5 border-t border-terminal-border flex justify-end">
              <a
                href={activeInd.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-sky-700 dark:text-sky-400 hover:underline flex items-center gap-1"
              >
                {t('访问官方数据页面', 'Open Official Source Page')}
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
};
