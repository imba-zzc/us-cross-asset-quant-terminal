import React from 'react';
import { DashboardSummary, PublicConfig } from '../types/dashboard';
import { useLanguage } from './LanguageProvider';

interface SummaryCardsProps {
  summary: DashboardSummary;
  activeFilter: string;
  onSelectFilter: (filter: string) => void;
  viewMode?: 'skew' | 'iv_rank' | 'matrix';
  config?: PublicConfig | null;
}

export const SummaryCards: React.FC<SummaryCardsProps> = ({
  summary,
  activeFilter,
  onSelectFilter,
  viewMode = 'skew',
  config,
}) => {
  const { t } = useLanguage();
  const skewLowMax = config?.score_thresholds?.low_max ?? 25;
  const skewHighMin = config?.score_thresholds?.high_min ?? 80;
  const ivLowMax = config?.iv_rank_thresholds?.low_max ?? 30;
  const ivHighMin = config?.iv_rank_thresholds?.high_min ?? 60;

  if (viewMode === 'iv_rank') {
    return (
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 my-6">
        <button
          type="button"
          onClick={() => onSelectFilter(activeFilter === 'high' ? 'all' : 'high')}
          className={`text-left cursor-pointer rounded-lg p-5 border transition-all relative overflow-hidden ${
            activeFilter === 'high'
              ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-500 shadow-md shadow-rose-200/70 dark:shadow-lg dark:shadow-rose-950/50'
              : 'bg-white dark:bg-[#150d14]/70 border-rose-200 dark:border-rose-900/50 hover:border-rose-400 dark:hover:border-rose-600/80 hover:bg-rose-50/40 dark:hover:bg-[#1a0f19] shadow-sm dark:shadow-none'
          }`}
        >
          <div className="flex justify-between items-start">
            <span className="text-xs uppercase tracking-wider font-semibold text-rose-700 dark:text-rose-400">
              {t('高波动区', 'High Vol Zone')}
            </span>
            <span className="text-xs font-mono text-rose-700 dark:text-rose-400/80 bg-rose-100/80 dark:bg-rose-950/80 px-2 py-0.5 rounded border border-rose-200 dark:border-rose-800/60">
              {summary.iv_high_pct ?? 0}%
            </span>
          </div>
          <div className="my-3 flex items-baseline gap-2">
            <span className="text-4xl font-bold font-mono text-rose-600 dark:text-rose-500 tracking-tight">
              {summary.iv_high ?? 0}
            </span>
            <span className="text-xs text-rose-600/70 dark:text-rose-300/60 font-mono">{t('只标的', summary.iv_high === 1 ? 'TICKER' : 'TICKERS')}</span>
          </div>
          <div className="text-[13px] font-mono text-rose-700/80 dark:text-rose-400/70 border-t border-rose-200/80 dark:border-rose-900/40 pt-2 flex items-center justify-between">
            <span>IV Rank &ge; {ivHighMin}</span>
            <span className="text-[12px] text-rose-600/70 dark:text-rose-500/50">{t('波动率偏高', 'ELEVATED VOLATILITY')}</span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onSelectFilter(activeFilter === 'neutral' ? 'all' : 'neutral')}
          className={`text-left cursor-pointer rounded-lg p-5 border transition-all relative overflow-hidden ${
            activeFilter === 'neutral'
              ? 'bg-amber-50 dark:bg-amber-950/40 border-amber-500 shadow-md shadow-amber-200/70 dark:shadow-lg dark:shadow-amber-950/50'
              : 'bg-white dark:bg-[#1a160c]/70 border-amber-200 dark:border-amber-900/50 hover:border-amber-400 dark:hover:border-amber-600/80 hover:bg-amber-50/40 dark:hover:bg-[#221c0f] shadow-sm dark:shadow-none'
          }`}
        >
          <div className="flex justify-between items-start">
            <span className="text-xs uppercase tracking-wider font-semibold text-amber-700 dark:text-amber-400">
              {t('中性波动区', 'Neutral Zone')}
            </span>
            <span className="text-xs font-mono text-amber-700 dark:text-amber-400/80 bg-amber-100/80 dark:bg-amber-950/80 px-2 py-0.5 rounded border border-amber-200 dark:border-amber-800/60">
              {summary.iv_neutral_pct ?? 0}%
            </span>
          </div>
          <div className="my-3 flex items-baseline gap-2">
            <span className="text-4xl font-bold font-mono text-amber-600 dark:text-amber-400 tracking-tight">
              {summary.iv_neutral ?? 0}
            </span>
            <span className="text-xs text-amber-700/70 dark:text-amber-300/60 font-mono">{t('只标的', summary.iv_neutral === 1 ? 'TICKER' : 'TICKERS')}</span>
          </div>
          <div className="text-[13px] font-mono text-amber-700/80 dark:text-amber-400/70 border-t border-amber-200/80 dark:border-amber-900/40 pt-2 flex items-center justify-between">
            <span>{ivLowMax} &le; IV Rank &lt; {ivHighMin}</span>
            <span className="text-[12px] text-amber-600/70 dark:text-amber-500/50">{t('常规区间', 'NORMAL RANGE')}</span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => onSelectFilter(activeFilter === 'low' ? 'all' : 'low')}
          className={`text-left cursor-pointer rounded-lg p-5 border transition-all relative overflow-hidden ${
            activeFilter === 'low'
              ? 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-500 shadow-md shadow-cyan-200/70 dark:shadow-lg dark:shadow-cyan-950/50'
              : 'bg-white dark:bg-[#081724]/70 border-cyan-200 dark:border-cyan-900/50 hover:border-cyan-400 dark:hover:border-cyan-600/80 hover:bg-cyan-50/40 dark:hover:bg-[#0b1e30] shadow-sm dark:shadow-none'
          }`}
        >
          <div className="flex justify-between items-start">
            <span className="text-xs uppercase tracking-wider font-semibold text-cyan-700 dark:text-cyan-400">
              {t('低波动区', 'Low Vol Zone')}
            </span>
            <span className="text-xs font-mono text-cyan-700 dark:text-cyan-400/80 bg-cyan-100/80 dark:bg-cyan-950/80 px-2 py-0.5 rounded border border-cyan-200 dark:border-cyan-800/60">
              {summary.iv_low_pct ?? 0}%
            </span>
          </div>
          <div className="my-3 flex items-baseline gap-2">
            <span className="text-4xl font-bold font-mono text-cyan-600 dark:text-cyan-400 tracking-tight">
              {summary.iv_low ?? 0}
            </span>
            <span className="text-xs text-cyan-700/70 dark:text-cyan-300/60 font-mono">{t('只标的', summary.iv_low === 1 ? 'TICKER' : 'TICKERS')}</span>
          </div>
          <div className="text-[13px] font-mono text-cyan-700/80 dark:text-cyan-400/70 border-t border-cyan-200/80 dark:border-cyan-900/40 pt-2 flex items-center justify-between">
            <span>IV Rank &lt; {ivLowMax}</span>
            <span className="text-[12px] text-cyan-600/70 dark:text-cyan-500/50">{t('波动率压缩', 'COMPRESSED VOL')}</span>
          </div>
        </button>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4 my-6">
      <button
        type="button"
        onClick={() => onSelectFilter(activeFilter === 'high' ? 'all' : 'high')}
        className={`text-left cursor-pointer rounded-lg p-5 border transition-all relative overflow-hidden ${
          activeFilter === 'high'
            ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-500 shadow-md shadow-rose-200/70 dark:shadow-lg dark:shadow-rose-950/50'
            : 'bg-white dark:bg-[#150d14]/70 border-rose-200 dark:border-rose-900/50 hover:border-rose-400 dark:hover:border-rose-600/80 hover:bg-rose-50/40 dark:hover:bg-[#1a0f19] shadow-sm dark:shadow-none'
        }`}
      >
        <div className="flex justify-between items-start">
          <span className="text-xs uppercase tracking-wider font-semibold text-rose-700 dark:text-rose-400">
            {t('高看跌偏度', 'High Put Skew')}
          </span>
          <span className="text-xs font-mono text-rose-700 dark:text-rose-400/80 bg-rose-100/80 dark:bg-rose-950/80 px-2 py-0.5 rounded border border-rose-200 dark:border-rose-800/60">
            {summary.high_pct}%
          </span>
        </div>
        <div className="my-3 flex items-baseline gap-2">
          <span className="text-4xl font-bold font-mono text-rose-600 dark:text-rose-500 tracking-tight">
            {summary.high}
          </span>
          <span className="text-xs text-rose-600/70 dark:text-rose-300/60 font-mono">{t('只标的', summary.high === 1 ? 'TICKER' : 'TICKERS')}</span>
        </div>
        <div className="text-[13px] font-mono text-rose-700/80 dark:text-rose-400/70 border-t border-rose-200/80 dark:border-rose-900/40 pt-2 flex items-center justify-between">
          <span>{t(`偏度分位 ≥ ${skewHighMin}`, `Skew Rank ≥ ${skewHighMin}`)}</span>
          <span className="text-[12px] text-rose-600/70 dark:text-rose-500/50">{t('避险溢价抬升', 'PUT SKEW ELEVATED')}</span>
        </div>
      </button>

      <button
        type="button"
        onClick={() => onSelectFilter(activeFilter === 'balanced' ? 'all' : 'balanced')}
        className={`text-left cursor-pointer rounded-lg p-5 border transition-all relative overflow-hidden ${
          activeFilter === 'balanced'
            ? 'bg-sky-50 dark:bg-sky-950/40 border-sky-500 shadow-md shadow-sky-200/70 dark:shadow-lg dark:shadow-sky-950/50'
            : 'bg-white dark:bg-[#0d1726]/70 border-sky-200 dark:border-sky-900/50 hover:border-sky-400 dark:hover:border-sky-600/80 hover:bg-sky-50/40 dark:hover:bg-[#111e33] shadow-sm dark:shadow-none'
        }`}
      >
        <div className="flex justify-between items-start">
          <span className="text-xs uppercase tracking-wider font-semibold text-sky-700 dark:text-sky-400">
            {t('平衡偏度', 'Balanced Skew')}
          </span>
          <span className="text-xs font-mono text-sky-700 dark:text-sky-400/80 bg-sky-100/80 dark:bg-sky-950/80 px-2 py-0.5 rounded border border-sky-200 dark:border-sky-800/60">
            {summary.balanced_pct}%
          </span>
        </div>
        <div className="my-3 flex items-baseline gap-2">
          <span className="text-4xl font-bold font-mono text-sky-600 dark:text-sky-400 tracking-tight">
            {summary.balanced}
          </span>
          <span className="text-xs text-sky-700/70 dark:text-sky-300/60 font-mono">{t('只标的', summary.balanced === 1 ? 'TICKER' : 'TICKERS')}</span>
        </div>
        <div className="text-[13px] font-mono text-sky-700/80 dark:text-sky-400/70 border-t border-sky-200/80 dark:border-sky-900/40 pt-2 flex items-center justify-between">
          <span>{t(`${skewLowMax} < 偏度分位 < ${skewHighMin}`, `${skewLowMax} < Skew Rank < ${skewHighMin}`)}</span>
          <span className="text-[12px] text-sky-600/70 dark:text-sky-500/50">{t('常规区间', 'NORMAL RANGE')}</span>
        </div>
      </button>

      <button
        type="button"
        onClick={() => onSelectFilter(activeFilter === 'low' ? 'all' : 'low')}
        className={`text-left cursor-pointer rounded-lg p-5 border transition-all relative overflow-hidden ${
          activeFilter === 'low'
            ? 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-500 shadow-md shadow-emerald-200/70 dark:shadow-lg dark:shadow-emerald-950/50'
            : 'bg-white dark:bg-[#0b1915]/70 border-emerald-200 dark:border-emerald-900/50 hover:border-emerald-400 dark:hover:border-emerald-600/80 hover:bg-emerald-50/40 dark:hover:bg-[#0f221d] shadow-sm dark:shadow-none'
        }`}
      >
        <div className="flex justify-between items-start">
          <span className="text-xs uppercase tracking-wider font-semibold text-emerald-700 dark:text-emerald-400">
            {t('低看跌偏度', 'Low Put Skew')}
          </span>
          <span className="text-xs font-mono text-emerald-700 dark:text-emerald-400/80 bg-emerald-100/80 dark:bg-emerald-950/80 px-2 py-0.5 rounded border border-emerald-200 dark:border-emerald-800/60">
            {summary.low_pct}%
          </span>
        </div>
        <div className="my-3 flex items-baseline gap-2">
          <span className="text-4xl font-bold font-mono text-emerald-600 dark:text-emerald-400 tracking-tight">
            {summary.low}
          </span>
          <span className="text-xs text-emerald-700/70 dark:text-emerald-300/60 font-mono">{t('只标的', summary.low === 1 ? 'TICKER' : 'TICKERS')}</span>
        </div>
        <div className="text-[13px] font-mono text-emerald-700/80 dark:text-emerald-400/70 border-t border-emerald-200/80 dark:border-emerald-900/40 pt-2 flex items-center justify-between">
          <span>{t(`偏度分位 ≤ ${skewLowMax}`, `Skew Rank ≤ ${skewLowMax}`)}</span>
          <span className="text-[12px] text-emerald-600/70 dark:text-emerald-500/50">{t('偏平 / Call 溢价', 'CALL SKEW / FLAT')}</span>
        </div>
      </button>
    </div>
  );
};
