'use client';

import React from 'react';
import { AlertTriangle, CheckCircle2, Compass, Layers } from 'lucide-react';
import {
  LiquidityExecutiveDiagnosis,
  LiquidityPillarSummary,
} from '../../types/liquidity';
import { RadialGauge } from '../RadialGauge';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { getRegimeVisual } from './regimeStyles';

interface LiquidityHeroSummaryProps {
  diagnosis: LiquidityExecutiveDiagnosis;
  pillars: LiquidityPillarSummary[];
  activePillar: string;
  onSelectPillar: (pillar: string) => void;
}

export const LiquidityHeroSummary: React.FC<LiquidityHeroSummaryProps> = ({
  diagnosis,
  pillars,
  activePillar,
  onSelectPillar,
}) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';
  const mainVisual = getRegimeVisual(diagnosis.regime, isDark);

  const watchpoints = isZh
    ? diagnosis.watchpoints_zh
    : diagnosis.watchpoints_en ?? diagnosis.watchpoints_zh;
  const keySignals = isZh
    ? diagnosis.key_signals_zh
    : diagnosis.key_signals_en ?? diagnosis.key_signals_zh;

  return (
    <section className="mb-6 space-y-4">
      {/* Top Executive Panel: Neon Stress Gauge + Dynamic Narrative */}
      <div className="terminal-panel rounded-2xl p-5 md:p-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
          {/* Left: Composite Stress Neon Radial Dial */}
          <div className="lg:col-span-3 flex flex-col items-center justify-center border-b lg:border-b-0 lg:border-r border-terminal-border pb-4 lg:pb-0 lg:pr-4">
            <RadialGauge
              idPrefix="liq-composite"
              symbol={t('压力分', 'STRESS')}
              label={
                diagnosis.regime === 'unavailable'
                  ? t('暂无数据', 'NO DATA')
                  : t('0=宽松 · 100=压力', '0=LOOSE · 100=STRESS')
              }
              value={diagnosis.composite_stress_score}
              isUnavailable={diagnosis.composite_stress_score === null}
              color={mainVisual.strokeHex}
              glowColor={mainVisual.glowHex}
              isDark={isDark}
              valueFontClass="text-2xl font-bold"
            />
            <div className="mt-1 flex items-center gap-2">
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold border ${mainVisual.badgeClass}`}
              >
                {isZh
                  ? diagnosis.regime_label_zh
                  : diagnosis.regime_label_en || diagnosis.regime_label_zh}
              </span>
            </div>
            <div className="mt-2 text-[11px] font-mono text-slate-500 dark:text-slate-400 text-center">
              {isZh
                ? `核心指标 ${diagnosis.core_available_count}/${diagnosis.core_total_count} · 全部 ${diagnosis.total_available_count}/${diagnosis.total_indicator_count} 有效`
                : `Core ${diagnosis.core_available_count}/${diagnosis.core_total_count} · Total ${diagnosis.total_available_count}/${diagnosis.total_indicator_count} valid`}
            </div>
          </div>

          {/* Right: Dynamic Diagnosis Narrative + Signals & Watchpoints */}
          <div className="lg:col-span-9 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Compass className={`w-5 h-5 ${mainVisual.textClass}`} />
                <h2 className="text-base md:text-lg font-bold text-slate-900 dark:text-slate-100">
                  {isZh
                    ? diagnosis.headline_zh || '宏观流动性综合诊断'
                    : diagnosis.headline_en || diagnosis.headline_zh || 'Macro Liquidity Executive Diagnosis'}
                </h2>
              </div>
              <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400">
                {t(
                  '五维加权：货币市场25% · 净流动性20% · 信用利差20% · 美债深度20% · 系统压力15%',
                  '5-Pillar Weights: Money Market 25% · Net Liquidity 20% · Credit 20% · Treasury Depth 20% · Systemic 15%'
                )}
              </span>
            </div>

            <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300 bg-slate-50/90 dark:bg-[#081020]/90 border border-slate-200 dark:border-slate-800/90 rounded-xl px-4 py-3">
              {isZh ? diagnosis.narrative_zh : diagnosis.narrative_en || diagnosis.narrative_zh}
            </p>

            {/* Key Signals & Watchpoints Strip */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {/* Watchpoints (Tight / Stress) */}
              <div className="rounded-xl p-3.5 bg-amber-50/50 dark:bg-amber-950/15 border border-amber-200/80 dark:border-amber-900/40">
                <div className="flex items-center gap-1.5 text-xs font-mono font-bold text-amber-800 dark:text-amber-300 mb-2">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  {t('重点关注与边际偏紧信号', 'Watchpoints & Tightening Signals')} ({watchpoints.length})
                </div>
                {watchpoints.length > 0 ? (
                  <ul className="space-y-1.5 text-xs text-slate-700 dark:text-slate-300">
                    {watchpoints.map((w, idx) => (
                      <li key={idx} className="leading-snug flex items-start gap-1.5">
                        <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-amber-500 shrink-0" />
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t(
                      '当前暂无显著偏紧或压力级警报，各维度流动性运行平稳。',
                      'No significant tightening or stress alerts currently; liquidity conditions remain orderly across pillars.'
                    )}
                  </p>
                )}
              </div>

              {/* Benign / Loose Signals */}
              <div className="rounded-xl p-3.5 bg-emerald-50/50 dark:bg-emerald-950/15 border border-emerald-200/80 dark:border-emerald-900/40">
                <div className="flex items-center gap-1.5 text-xs font-mono font-bold text-emerald-800 dark:text-emerald-300 mb-2">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {t('宽松 / 充裕支撑维度', 'Ample / Benign Support Signals')} ({keySignals.length})
                </div>
                {keySignals.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {keySignals.map((sig, idx) => (
                      <span
                        key={idx}
                        className="px-2 py-1 rounded text-[11px] font-mono bg-white/90 dark:bg-[#091521] border border-emerald-200 dark:border-emerald-800/60 text-emerald-800 dark:text-emerald-300"
                      >
                        {sig}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t(
                      '暂无处于极端宽松区间的核心指标。',
                      'No core indicators are currently in the deeply ample/loose zone.'
                    )}
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 5-Pillar Interactive Filter Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {pillars.map((p) => {
          const vis = getRegimeVisual(p.status, isDark);
          const isSelected = activePillar === p.pillar;
          const pctWidth = p.stress_score !== null ? Math.max(4, Math.min(100, p.stress_score)) : 0;

          return (
            <button
              key={p.pillar}
              type="button"
              onClick={() => onSelectPillar(isSelected ? 'all' : p.pillar)}
              className={`text-left rounded-xl p-3.5 transition-all border ${
                isSelected
                  ? 'bg-sky-50/90 dark:bg-sky-950/40 border-sky-500 ring-1 ring-sky-500/40 shadow-md'
                  : 'terminal-card hover:border-sky-500/60'
              }`}
            >
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <div className="flex items-center gap-1.5 min-w-0">
                  <Layers className={`w-3.5 h-3.5 shrink-0 ${vis.textClass}`} />
                  <span className="text-xs font-bold text-slate-900 dark:text-slate-100 truncate">
                    {isZh ? p.name_zh : p.name_en}
                  </span>
                </div>
                <span className={`text-sm font-mono font-bold shrink-0 ${vis.textClass}`}>
                  {p.stress_score !== null ? Math.round(p.stress_score) : 'N/A'}
                </span>
              </div>

              {/* Mini Stress Bar */}
              <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden mb-2">
                <div
                  className={`h-full rounded-full transition-all duration-300 ${vis.barClass}`}
                  style={{ width: `${pctWidth}%` }}
                />
              </div>

              <div className="flex items-center justify-between text-[11px] font-mono mb-1">
                <span className={vis.textClass}>
                  {isZh ? p.status_label_zh : p.status_label_en || p.status_label_zh}
                </span>
                <span className="text-slate-500">
                  {isZh ? `${p.valid_count}/${p.total_count} 项` : `${p.valid_count}/${p.total_count}`}
                </span>
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-400 line-clamp-1">
                {isZh ? p.summary_zh : p.summary_en || p.summary_zh}
              </p>
            </button>
          );
        })}
      </div>
    </section>
  );
};
