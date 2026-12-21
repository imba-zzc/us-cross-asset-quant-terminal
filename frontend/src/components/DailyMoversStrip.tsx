'use client';

import React, { useMemo, useState } from 'react';
import { ArrowRight, Flame, TrendingUp, ChevronDown, ChevronUp, ShieldAlert } from 'lucide-react';
import { TickerSkewRecord } from '../types/dashboard';
import { useLanguage } from './LanguageProvider';
import { localizeRegimeShort } from '../lib/i18n';

interface DailyMoversStripProps {
  records: TickerSkewRecord[];
  onSelectTicker: (record: TickerSkewRecord) => void;
}

export const DailyMoversStrip: React.FC<DailyMoversStripProps> = ({
  records,
  onSelectTicker,
}) => {
  const { locale, t } = useLanguage();
  const [expanded, setExpanded] = useState(true);

  const shifts = useMemo(
    () =>
      records
        .filter((r) => r.status === 'valid' && r.regime_shifted)
        .sort(
          (a, b) =>
            Math.abs(b.skew_score_chg_1d ?? 0) +
            Math.abs(b.iv_rank_chg_1d ?? 0) -
            (Math.abs(a.skew_score_chg_1d ?? 0) + Math.abs(a.iv_rank_chg_1d ?? 0))
        ),
    [records]
  );

  const topSkewMovers = useMemo(
    () =>
      records
        .filter((r) => r.status === 'valid' && r.skew_score_chg_1d != null && Math.abs(r.skew_score_chg_1d) >= 4)
        .sort((a, b) => Math.abs(b.skew_score_chg_1d ?? 0) - Math.abs(a.skew_score_chg_1d ?? 0))
        .slice(0, 6),
    [records]
  );

  const topVrp = useMemo(
    () =>
      records
        .filter((r) => r.status === 'valid' && r.vrp_vol_points != null)
        .sort((a, b) => (b.vrp_vol_points ?? -999) - (a.vrp_vol_points ?? -999))
        .slice(0, 5),
    [records]
  );

  const cdsStress = useMemo(
    () =>
      records
        .filter(
          (r) =>
            r.status === 'valid' &&
            r.cds_5y_bps != null &&
            r.cds_change_5d_bps != null &&
            r.cds_change_5d_bps >= 10
        )
        .sort((a, b) => (b.cds_change_5d_bps ?? 0) - (a.cds_change_5d_bps ?? 0)),
    [records]
  );

  if (shifts.length === 0 && topSkewMovers.length === 0 && topVrp.length === 0) {
    return null;
  }

  return (
    <div className="mb-4 rounded-lg bg-terminal-surface border border-terminal-border overflow-hidden font-mono text-xs">
      <button
        type="button"
        onClick={() => setExpanded((p) => !p)}
        className="w-full px-4 py-2 flex items-center justify-between bg-slate-100/70 dark:bg-[#080d1a] hover:bg-slate-100 dark:hover:bg-[#0d1526] transition-colors"
      >
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-bold text-sky-700 dark:text-sky-400 uppercase tracking-wider flex items-center gap-1.5">
            <Flame className="w-3.5 h-3.5 text-amber-500" />
            {t('动态雷达：象限跃迁与单日异动', 'DYNAMIC RADAR: REGIME SHIFTS & 1D MOVERS')}
          </span>
          <span className="px-2 py-0.5 rounded bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-300/70 dark:border-amber-800/60 text-[11px]">
            {t(`${shifts.length} 个象限跃迁`, `${shifts.length} Quadrant Shifts`)}
          </span>
          {topSkewMovers.length > 0 && (
            <span className="px-2 py-0.5 rounded bg-sky-100 dark:bg-sky-950/60 text-sky-800 dark:text-sky-300 border border-sky-300/70 dark:border-sky-800/60 text-[11px]">
              {t(`${topSkewMovers.length} 个偏度异动 (≥4pt)`, `${topSkewMovers.length} Skew Movers (≥4pt)`)}
            </span>
          )}
          {cdsStress.length > 0 && (
            <span className="px-2 py-0.5 rounded bg-rose-100 dark:bg-rose-950/60 text-rose-800 dark:text-rose-300 border border-rose-300/70 dark:border-rose-800/60 text-[11px] flex items-center gap-1">
              <ShieldAlert className="w-3 h-3" />
              {t(`${cdsStress.length} 个 CDS 走阔联动`, `${cdsStress.length} CDS Widening Overlap`)}
            </span>
          )}
        </div>
        <span className="text-slate-500 flex items-center gap-1 text-[11px]">
          {expanded ? t('收起', 'HIDE') : t('展开', 'SHOW')}
          {expanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </span>
      </button>

      {expanded && (
        <div className="p-3.5 grid grid-cols-1 lg:grid-cols-3 gap-3 border-t border-terminal-border">
          {/* Col 1: Quadrant Regime Shifts */}
          <div className="space-y-1.5">
            <div className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">
              {t('3×3 象限状态跃迁 (1D)', '3×3 Regime Transitions (1D)')}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {shifts.length === 0 ? (
                <span className="text-slate-400 dark:text-slate-600 text-[11px]">
                  {t('今日暂无象限跃迁标的。', 'No quadrant shifts today.')}
                </span>
              ) : (
                shifts.slice(0, 6).map((r) => (
                  <button
                    key={r.symbol}
                    type="button"
                    onClick={() => onSelectTicker(r)}
                    className="px-2 py-1 rounded bg-slate-50 dark:bg-[#0a1222] border border-amber-300/70 dark:border-amber-800/60 hover:border-amber-500 text-[11px] flex items-center gap-1 transition-colors"
                  >
                    <strong className="text-slate-900 dark:text-white">{r.symbol}</strong>
                    <span className="text-slate-500">{localizeRegimeShort(r.prev_regime_key, locale)}</span>
                    <ArrowRight className="w-3 h-3 text-amber-500" />
                    <span className="text-amber-700 dark:text-amber-300 font-semibold">
                      {localizeRegimeShort(r.regime_key, locale)}
                    </span>
                  </button>
                ))
              )}
            </div>
          </div>

          {/* Col 2: Top 1D Skew Movers */}
          <div className="space-y-1.5">
            <div className="text-[11px] uppercase tracking-wider text-slate-500 font-bold flex items-center gap-1">
              <TrendingUp className="w-3 h-3 text-sky-500" />
              {t('单日偏度分位最大异动', 'Largest 1D Skew Rank Movers')}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {topSkewMovers.length === 0 ? (
                <span className="text-slate-400 dark:text-slate-600 text-[11px]">
                  {t('今日偏度波动平缓。', 'Quiet 1D skew moves.')}
                </span>
              ) : (
                topSkewMovers.map((r) => {
                  const d = r.skew_score_chg_1d ?? 0;
                  const isUp = d > 0;
                  return (
                    <button
                      key={r.symbol}
                      type="button"
                      onClick={() => onSelectTicker(r)}
                      className="px-2 py-1 rounded bg-slate-50 dark:bg-[#0a1222] border border-terminal-border hover:border-sky-500 text-[11px] flex items-center gap-1.5 transition-colors"
                    >
                      <strong className="text-slate-900 dark:text-white">{r.symbol}</strong>
                      <span
                        className={`font-bold ${
                          isUp ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'
                        }`}
                      >
                        {isUp ? '+' : ''}
                        {d.toFixed(0)}
                      </span>
                      {r.iv_rank_chg_1d != null && Math.abs(r.iv_rank_chg_1d) >= 2 && (
                        <span className="text-slate-500">
                          IVR {r.iv_rank_chg_1d > 0 ? '+' : ''}
                          {r.iv_rank_chg_1d.toFixed(0)}
                        </span>
                      )}
                    </button>
                  );
                })
              )}
            </div>
          </div>

          {/* Col 3: Top Positive VRP (IV30 - HV20) */}
          <div className="space-y-1.5">
            <div className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">
              {t('最高波动率溢价 VRP (IV30−HV20) 与 CDS 压力', 'Richest VRP (IV30 − HV20) & CDS Stress')}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {topVrp.map((r) => (
                <button
                  key={`vrp-${r.symbol}`}
                  type="button"
                  onClick={() => onSelectTicker(r)}
                  className="px-2 py-1 rounded bg-slate-50 dark:bg-[#0a1222] border border-emerald-300/60 dark:border-emerald-900/60 hover:border-emerald-500 text-[11px] flex items-center gap-1 transition-colors"
                >
                  <strong className="text-slate-900 dark:text-white">{r.symbol}</strong>
                  <span className="text-emerald-700 dark:text-emerald-400 font-bold">
                    VRP {(r.vrp_vol_points ?? 0) >= 0 ? '+' : ''}
                    {(r.vrp_vol_points ?? 0).toFixed(1)}v
                  </span>
                </button>
              ))}
              {cdsStress.slice(0, 2).map((r) => (
                <button
                  key={`cds-${r.symbol}`}
                  type="button"
                  onClick={() => onSelectTicker(r)}
                  className="px-2 py-1 rounded bg-rose-50 dark:bg-rose-950/40 border border-rose-300 dark:border-rose-800/60 text-[11px] flex items-center gap-1"
                >
                  <strong className="text-rose-700 dark:text-rose-300">{r.symbol}</strong>
                  <span className="text-rose-600 dark:text-rose-400">
                    CDS +{r.cds_change_5d_bps?.toFixed(0)}bp
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
