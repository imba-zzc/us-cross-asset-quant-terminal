'use client';

import { equityCoverage } from './coverage';

import React from 'react';
import { AlertTriangle, CheckCircle2, Compass, Layers } from 'lucide-react';
import {
  AssetClassSummaryCard,
  PositioningExecutiveDiagnosis,
  PositioningMetadata,
  PositioningRegime,
} from '../../types/positioning';
import { RadialGauge } from '../RadialGauge';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';

interface PositioningHeroSummaryProps {
  diagnosis: PositioningExecutiveDiagnosis;
  assetClasses: AssetClassSummaryCard[];
  metadata: PositioningMetadata;
  activeAssetFilter: string;
  onSelectAssetFilter: (asset: string) => void;
}

function getCtaGaugeVisual(pos: number | null, isDark: boolean) {
  if (pos === null) {
    return {
      stroke: isDark ? '#475569' : '#94a3b8',
      glow: 'rgba(148,163,184,0.35)',
      badge: 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border-slate-300 dark:border-slate-700',
    };
  }
  if (pos >= 60) {
    return {
      stroke: isDark ? '#34d399' : '#059669',
      glow: 'rgba(52,211,153,0.45)',
      badge: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-700/80',
    };
  }
  if (pos >= 15) {
    return {
      stroke: isDark ? '#38bdf8' : '#0284c7',
      glow: 'rgba(56,189,248,0.45)',
      badge: 'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-300 dark:border-sky-700/80',
    };
  }
  if (pos > -15) {
    return {
      stroke: isDark ? '#fbbf24' : '#d97706',
      glow: 'rgba(251,191,36,0.4)',
      badge: 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-300 dark:border-amber-700/80',
    };
  }
  return {
    stroke: isDark ? '#fb7185' : '#e11d48',
    glow: 'rgba(251,113,133,0.45)',
    badge: 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-700/80',
  };
}

function getCftcGaugeVisual(pct: number | null, isDark: boolean) {
  if (pct === null) {
    return {
      stroke: isDark ? '#475569' : '#94a3b8',
      glow: 'rgba(148,163,184,0.35)',
      badge: 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border-slate-300 dark:border-slate-700',
    };
  }
  if (pct >= 85) {
    return {
      stroke: isDark ? '#f59e0b' : '#d97706',
      glow: 'rgba(245,158,11,0.45)',
      badge: 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-300 dark:border-amber-700/80',
    };
  }
  if (pct >= 65) {
    return {
      stroke: isDark ? '#34d399' : '#059669',
      glow: 'rgba(52,211,153,0.4)',
      badge: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-700/80',
    };
  }
  if (pct > 35) {
    return {
      stroke: isDark ? '#38bdf8' : '#0284c7',
      glow: 'rgba(56,189,248,0.4)',
      badge: 'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-300 dark:border-sky-700/80',
    };
  }
  return {
    stroke: isDark ? '#fb7185' : '#e11d48',
    glow: 'rgba(251,113,133,0.45)',
    badge: 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-700/80',
  };
}

function regimeTextColor(regime: PositioningRegime): string {
  if (regime === 'max_long' || regime === 'long' || regime === 'bullish') {
    return 'text-emerald-600 dark:text-emerald-400';
  }
  if (regime === 'max_short' || regime === 'short' || regime === 'bearish' || regime === 'crowded_short') {
    return 'text-rose-600 dark:text-rose-400';
  }
  if (regime === 'crowded_long') {
    return 'text-amber-600 dark:text-amber-400';
  }
  return 'text-sky-600 dark:text-sky-400';
}

export const PositioningHeroSummary: React.FC<PositioningHeroSummaryProps> = ({
  diagnosis,
  assetClasses,
  metadata,
  activeAssetFilter,
  onSelectAssetFilter,
}) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const ctaPos = diagnosis.equity_cta_position_pct;
  // Map [-100, +100] smoothly to [0, 100] gauge arc where 50 = Flat (0%)
  const ctaGaugeVal = ctaPos !== null ? (ctaPos + 100) / 2 : null;
  const ctaVis = getCtaGaugeVisual(ctaPos, isDark);

  const levPct = diagnosis.equity_lev_percentile_3y;
  const levVis = getCftcGaugeVisual(levPct, isDark);

  const watchpoints = isZh ? diagnosis.watchpoints_zh : diagnosis.watchpoints_en;
  const signals = isZh ? diagnosis.signals_zh : diagnosis.signals_en;

  return (
    <section className="mb-6 space-y-4">
      <div className="terminal-panel rounded-2xl p-5 md:p-6">
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-center">
          {/* Dual Neon Gauges: Equity CTA + Equity Leveraged Funds */}
          <div className="xl:col-span-5 grid grid-cols-1 sm:grid-cols-2 gap-4 border-b xl:border-b-0 xl:border-r border-terminal-border pb-4 xl:pb-0 xl:pr-5">
            {/* Gauge 1: US Equity CTA Live Positioning */}
            <div className="flex flex-col items-center justify-center p-2 rounded-xl bg-slate-50/70 dark:bg-[#070d1b]/70 border border-terminal-border">
              <RadialGauge
                idPrefix="pos-cta-eq"
                symbol={t('美股 CTA', 'EQ CTA')}
                label={t('-100%空 · +100%多', '-100% · +100%')}
                value={ctaGaugeVal}
                displayText={ctaPos !== null ? `${ctaPos > 0 ? '+' : ''}${ctaPos.toFixed(1)}%` : undefined}
                isUnavailable={ctaPos === null}
                color={ctaVis.stroke}
                glowColor={ctaVis.glow}
                isDark={isDark}
                valueFontClass="text-lg font-bold"
              />
              <span className={`mt-1 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-semibold border ${ctaVis.badge}`}>
                {isZh ? diagnosis.equity_cta_regime_zh : diagnosis.equity_cta_regime_en}
              </span>
              <div className="mt-2 flex flex-wrap justify-center gap-x-3 gap-y-0.5 text-[11px] font-mono text-slate-500 dark:text-slate-400">
                <span>
                  1D:{' '}
                  <b className={diagnosis.equity_cta_change_1d && diagnosis.equity_cta_change_1d > 0 ? 'text-emerald-600 dark:text-emerald-400' : diagnosis.equity_cta_change_1d && diagnosis.equity_cta_change_1d < 0 ? 'text-rose-600 dark:text-rose-400' : ''}>
                    {diagnosis.equity_cta_change_1d !== null ? `${diagnosis.equity_cta_change_1d > 0 ? '+' : ''}${diagnosis.equity_cta_change_1d.toFixed(1)}%` : 'N/A'}
                  </b>
                </span>
                <span>
                  5D:{' '}
                  <b className={diagnosis.equity_cta_change_5d && diagnosis.equity_cta_change_5d > 0 ? 'text-emerald-600 dark:text-emerald-400' : diagnosis.equity_cta_change_5d && diagnosis.equity_cta_change_5d < 0 ? 'text-rose-600 dark:text-rose-400' : ''}>
                    {diagnosis.equity_cta_change_5d !== null ? `${diagnosis.equity_cta_change_5d > 0 ? '+' : ''}${diagnosis.equity_cta_change_5d.toFixed(1)}%` : 'N/A'}
                  </b>
                </span>
                <span>
                  {t('3Y分位:', '3Y Pct:')}{' '}
                  <b className="text-slate-800 dark:text-slate-200">
                    {diagnosis.equity_cta_percentile_3y !== null ? `${diagnosis.equity_cta_percentile_3y.toFixed(0)}%` : 'N/A'}
                  </b>
                </span>
              </div>
            </div>

            {/* Gauge 2: US Equity Leveraged Funds CFTC 3Y Percentile */}
            <div className="flex flex-col items-center justify-center p-2 rounded-xl bg-slate-50/70 dark:bg-[#070d1b]/70 border border-terminal-border">
              <RadialGauge
                idPrefix="pos-lev-eq"
                symbol={t('杠杆基金', 'LEV FUNDS')}
                label={t('美股3Y分位 (0-100)', 'EQ 3Y PCT (0-100)')}
                value={levPct}
                displayText={levPct !== null ? `${Math.round(levPct)}P` : undefined}
                isUnavailable={levPct === null}
                color={levVis.stroke}
                glowColor={levVis.glow}
                isDark={isDark}
                valueFontClass="text-lg font-bold"
              />
              <span className={`mt-1 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-semibold border ${levVis.badge}`}>
                {isZh ? diagnosis.equity_lev_regime_zh : diagnosis.equity_lev_regime_en}
                {' '}{equityCoverage(diagnosis.equity_lev_missing, isZh)}
              </span>
              <div className="mt-2 flex flex-wrap justify-center gap-x-3 gap-y-0.5 text-[11px] font-mono text-slate-500 dark:text-slate-400">
                <span>
                  {t('净敞口:', 'Net:')}{' '}
                  <b className={!diagnosis.equity_lev_notional_b ? 'text-slate-500' : diagnosis.equity_lev_notional_b < 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'}>
                    {diagnosis.equity_lev_notional_b !== null ? `${diagnosis.equity_lev_notional_b > 0 ? '+' : ''}$${diagnosis.equity_lev_notional_b.toFixed(1)}B` : 'N/A'}
                  </b>
                </span>
                <span>
                  WoW:{' '}
                  <b className={diagnosis.equity_lev_wow_b && diagnosis.equity_lev_wow_b > 0 ? 'text-emerald-600 dark:text-emerald-400' : diagnosis.equity_lev_wow_b && diagnosis.equity_lev_wow_b < 0 ? 'text-rose-600 dark:text-rose-400' : ''}>
                    {diagnosis.equity_lev_wow_b !== null ? `${diagnosis.equity_lev_wow_b > 0 ? '+' : ''}$${diagnosis.equity_lev_wow_b.toFixed(2)}B` : 'N/A'}
                  </b>
                </span>
                <span>
                  Z:{' '}
                  <b className="text-slate-800 dark:text-slate-200">
                    {diagnosis.equity_lev_zscore_3y !== null ? `${diagnosis.equity_lev_zscore_3y > 0 ? '+' : ''}${diagnosis.equity_lev_zscore_3y.toFixed(2)}` : 'N/A'}
                  </b>
                </span>
              </div>
            </div>
          </div>

          {/* Right: Executive Narrative + Watchpoints & Empirical Validation Strip */}
          <div className="xl:col-span-7 space-y-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Compass className="w-5 h-5 text-amber-600 dark:text-amber-400" />
                <h2 className="text-base md:text-lg font-bold text-slate-900 dark:text-slate-100">
                  {isZh ? diagnosis.headline_zh : diagnosis.headline_en}
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                {metadata.model_etf_validation_corr !== null && (
                  <span
                    className="px-2 py-0.5 rounded bg-sky-50 dark:bg-sky-950/50 text-sky-700 dark:text-sky-300 border border-sky-200 dark:border-sky-800/70"
                    title={t(
                      '多资产 CTA 模型模拟日收益与真实 SG CTA 复制 ETF (DBMF) 过去 1 年日收益相关系数',
                      '1Y daily return correlation between our multi-asset CTA model and real DBMF CTA replication ETF'
                    )}
                  >
                    {t('模型 vs DBMF 实盘相关:', 'Model vs DBMF r:')} {metadata.model_etf_validation_corr > 0 ? '+' : ''}
                    {metadata.model_etf_validation_corr.toFixed(2)}
                  </span>
                )}
                {metadata.model_cftc_validation_corr !== null && (
                  <span
                    className="px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/70"
                    title={t(
                      '商品 CTA 模型仓位与 U.S. CFTC 官方周频管理基金 (Managed Money) 净持仓占比平均相关系数',
                      'Mean correlation between our Commodity CTA model and official U.S. CFTC Managed Money Net % OI'
                    )}
                  >
                    {t('模型 vs CFTC 管理基金:', 'Model vs CFTC MM r:')} {metadata.model_cftc_validation_corr > 0 ? '+' : ''}
                    {metadata.model_cftc_validation_corr.toFixed(2)}
                  </span>
                )}
              </div>
            </div>

            <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300 bg-slate-50/90 dark:bg-[#081020]/90 border border-slate-200 dark:border-slate-800/90 rounded-xl px-4 py-3">
              {isZh ? diagnosis.narrative_zh : diagnosis.narrative_en}
            </p>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="rounded-xl p-3.5 bg-amber-50/50 dark:bg-amber-950/15 border border-amber-200/80 dark:border-amber-900/40">
                <div className="flex items-center gap-1.5 text-xs font-mono font-bold text-amber-800 dark:text-amber-300 mb-2">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  {t('关键触发位与拥挤度警报', 'Near-Trigger & Crowding Watchpoints')} ({watchpoints.length})
                </div>
                {watchpoints.length > 0 ? (
                  <ul className="space-y-1 text-xs text-slate-700 dark:text-slate-300">
                    {watchpoints.map((w, idx) => (
                      <li key={idx} className="leading-snug flex items-start gap-1.5">
                        <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-amber-500 shrink-0" />
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t('当前暂无临近 CTA 翻转位或极端拥挤品种。', 'No imminent CTA flip triggers or crowded extremes right now.')}
                  </p>
                )}
              </div>

              <div className="rounded-xl p-3.5 bg-sky-50/50 dark:bg-sky-950/15 border border-sky-200/80 dark:border-sky-900/40">
                <div className="flex items-center gap-1.5 text-xs font-mono font-bold text-sky-800 dark:text-sky-300 mb-2">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {t('跨资产强趋势 CTA 信号 (|仓位| ≥ 65%)', 'High-Conviction CTA Trends (|Pos| ≥ 65%)')} ({signals.length})
                </div>
                {signals.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {signals.map((sig, idx) => (
                      <span
                        key={idx}
                        className="px-2 py-1 rounded text-[11px] font-mono bg-white/90 dark:bg-[#091521] border border-sky-200 dark:border-sky-800/60 text-sky-800 dark:text-sky-300"
                      >
                        {sig}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t('当前跨资产波动率抬升或处于趋势切换期，暂未出现 ≥65% 单边满仓趋势。', 'Elevated realized vol or transitional trends; no markets currently exceed ±65% CTA conviction.')}
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 4 Asset-Class Interactive Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {assetClasses.map((ac) => {
          const selected = activeAssetFilter === ac.asset_class;
          return (
            <button
              key={ac.asset_class}
              type="button"
              onClick={() => onSelectAssetFilter(selected ? 'all' : ac.asset_class)}
              className={`text-left rounded-xl p-3.5 border transition-all font-mono ${
                selected
                  ? 'bg-amber-50 dark:bg-amber-950/35 border-amber-500 shadow-md shadow-amber-500/10'
                  : 'terminal-panel hover:border-amber-500/50'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-bold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-amber-500" />
                  {isZh ? ac.label_zh : ac.label_en}
                </span>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400">
                  {ac.contract_count} {t('品种', 'mkts')}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <div className="text-[10px] text-slate-500">{t('CTA 均值仓位', 'CTA Mean Pos')}</div>
                  <div className={`text-sm font-bold ${regimeTextColor(ac.cta_regime)}`}>
                    {ac.cta_avg_position_pct !== null
                      ? `${ac.cta_avg_position_pct > 0 ? '+' : ''}${ac.cta_avg_position_pct.toFixed(1)}%`
                      : 'N/A'}
                  </div>
                  <div className="text-[10px] text-slate-500">
                    5D: {ac.cta_change_5d !== null ? `${ac.cta_change_5d > 0 ? '+' : ''}${ac.cta_change_5d.toFixed(1)}%` : 'N/A'}
                  </div>
                </div>
                <div className="border-l border-terminal-border pl-2.5">
                  <div className="text-[10px] text-slate-500">{t('CFTC 净名义', 'CFTC Net $B')}</div>
                  <div className="text-sm font-bold text-slate-900 dark:text-slate-100">
                    {ac.cftc_total_notional_b !== null
                      ? `${ac.cftc_total_notional_b > 0 ? '+' : ''}$${ac.cftc_total_notional_b.toFixed(1)}B`
                      : 'N/A'}
                  </div>
                  <div className="text-[10px] text-slate-500">
                    {t('3Y分位:', '3Y:')}{' '}
                    {ac.cftc_avg_percentile !== null ? `${ac.cftc_avg_percentile.toFixed(0)}%` : 'N/A'}
                    {ac.cftc_crowded_count !== null && ac.cftc_crowded_count > 0 && (
                      <span className="ml-1 text-amber-600 dark:text-amber-400">
                        · {ac.cftc_crowded_count} {t('拥挤', 'ext')}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
};
