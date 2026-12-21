'use client';

import React from 'react';
import { ArrowDownRight, ArrowUpRight, Layers } from 'lucide-react';
import {
  IndexValuationSummaryCard,
  MetricSummaryStats,
  ValuationIndexId,
  ValuationRegime,
} from '../../types/valuation';
import { useLanguage } from '../LanguageProvider';

export type ActiveMetricTab = 'pe' | 'ps' | 'pb' | 'pcf' | 'fcf' | 'overview';

interface IndexSummaryCardsProps {
  indices: IndexValuationSummaryCard[];
  years: number;
  activeMetric: ActiveMetricTab;
  onSelectMetric: (metric: ActiveMetricTab) => void;
  onInspectIndex: (indexId: ValuationIndexId) => void;
}

const INDEX_ACCENT: Record<
  ValuationIndexId,
  { border: string; badge: string; dot: string; title: string }
> = {
  NDX: {
    border: 'border-t-2 border-t-sky-500',
    badge: 'bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/70',
    dot: 'bg-sky-400',
    title: 'text-sky-700 dark:text-sky-300',
  },
  SPX: {
    border: 'border-t-2 border-t-emerald-500',
    badge: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/70',
    dot: 'bg-emerald-400',
    title: 'text-emerald-700 dark:text-emerald-300',
  },
  DJI: {
    border: 'border-t-2 border-t-amber-500',
    badge: 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/70',
    dot: 'bg-amber-400',
    title: 'text-amber-700 dark:text-amber-300',
  },
};

function regimeStyle(regime: ValuationRegime): {
  pill: string;
  bar: string;
  zh: string;
  en: string;
} {
  switch (regime) {
    case 'low':
      return {
        pill: 'bg-emerald-100 dark:bg-emerald-950/70 text-emerald-800 dark:text-emerald-300 border-emerald-300 dark:border-emerald-800',
        bar: 'bg-emerald-500',
        zh: '偏低',
        en: 'LOW',
      };
    case 'fair':
      return {
        pill: 'bg-sky-100 dark:bg-sky-950/70 text-sky-800 dark:text-sky-300 border-sky-300 dark:border-sky-800',
        bar: 'bg-sky-500',
        zh: '合理',
        en: 'FAIR',
      };
    case 'elevated':
      return {
        pill: 'bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800',
        bar: 'bg-amber-500',
        zh: '偏高',
        en: 'HIGH',
      };
    case 'extreme':
      return {
        pill: 'bg-rose-100 dark:bg-rose-950/70 text-rose-800 dark:text-rose-300 border-rose-300 dark:border-rose-800',
        bar: 'bg-rose-500',
        zh: '极高',
        en: 'EXTREME',
      };
    default:
      return {
        pill: 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border-slate-300 dark:border-slate-700',
        bar: 'bg-slate-500',
        zh: 'N/A',
        en: 'N/A',
      };
  }
}

function fmtMultiple(val: number | null | undefined, suffix: string = 'x'): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  return `${val.toFixed(2)}${suffix}`;
}

function fmtSigned(val: number | null | undefined, suffix: string = ''): string {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  const sign = val > 0 ? '+' : '';
  return `${sign}${val.toFixed(2)}${suffix}`;
}

export const IndexSummaryCards: React.FC<IndexSummaryCardsProps> = ({
  indices,
  years,
  activeMetric,
  onSelectMetric,
  onInspectIndex,
}) => {
  const { isZh, t } = useLanguage();
  const winLabel = years === 0 ? t('全部', 'ALL') : `${years}Y`;

  return (
    <section className="grid grid-cols-1 xl:grid-cols-3 gap-4 mb-6">
      {indices.map((card) => {
        const accent = INDEX_ACCENT[card.index_id];
        const priceChg = card.price_change_1y_pct;

        const metricTiles: {
          key: ActiveMetricTab;
          label: string;
          sub: string;
          stats: MetricSummaryStats;
          suffix: string;
        }[] = [
          {
            key: 'pe',
            label: 'P/E (TTM)',
            sub: t('市盈率', 'Earnings'),
            stats: card.pe,
            suffix: 'x',
          },
          {
            key: 'ps',
            label: 'P/S (TTM)',
            sub: t('市销率', 'Sales'),
            stats: card.ps,
            suffix: 'x',
          },
          {
            key: 'pb',
            label: 'P/B (MRQ)',
            sub: t('市净率', 'Book'),
            stats: card.pb,
            suffix: 'x',
          },
          {
            key: 'pcf',
            label: 'P/CF (TTM)',
            sub: t('市现率', 'Op. CF'),
            stats: card.pcf,
            suffix: 'x',
          },
          {
            key: 'fcf',
            label: 'P/FCF',
            sub: t('市自由现金流', 'Price/FCF'),
            stats: card.p_fcf,
            suffix: 'x',
          },
          {
            key: 'fcf',
            label: 'FCF Yield',
            sub:
              card.ttm_fcf_b !== null
                ? `TTM $${card.ttm_fcf_b.toFixed(0)}B`
                : t('自由现金流收益率', 'FCF Yield'),
            stats: card.fcf_yield_pct,
            suffix: '%',
          },
        ];

        return (
          <div
            key={card.index_id}
            className={`terminal-panel rounded-2xl p-4 md:p-5 flex flex-col justify-between ${accent.border}`}
          >
            {/* Card Header */}
            <div className="flex items-start justify-between gap-3 pb-3 border-b border-terminal-border mb-3.5">
              <div>
                <div className="flex items-center gap-2">
                  <span className={`w-2.5 h-2.5 rounded-full ${accent.dot}`} />
                  <h2 className={`text-base font-bold tracking-wide ${accent.title}`}>
                    {isZh ? card.name_zh : card.name_en}
                  </h2>
                  <span className={`px-1.5 py-0.5 text-[10px] font-mono font-bold rounded border ${accent.badge}`}>
                    {card.index_id}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px] font-mono text-slate-500 dark:text-slate-400">
                  <span>{isZh ? card.weighting_label_zh : card.weighting_label_en}</span>
                  <span>·</span>
                  <span>
                    {t('成分覆盖', 'Cov')} {card.covered_pe}/{card.constituent_count}
                  </span>
                </div>
              </div>

              <div className="text-right font-mono shrink-0">
                <div className="text-lg font-bold text-slate-900 dark:text-slate-100">
                  {card.index_price !== null ? card.index_price.toLocaleString('en-US', { maximumFractionDigits: 1 }) : 'N/A'}
                </div>
                {priceChg !== null ? (
                  <div
                    className={`inline-flex items-center gap-0.5 text-[11px] font-semibold ${
                      priceChg >= 0
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : 'text-rose-600 dark:text-rose-400'
                    }`}
                  >
                    {priceChg >= 0 ? (
                      <ArrowUpRight className="w-3 h-3" />
                    ) : (
                      <ArrowDownRight className="w-3 h-3" />
                    )}
                    {priceChg >= 0 ? '+' : ''}
                    {priceChg.toFixed(1)}% (1Y)
                  </div>
                ) : (
                  <div className="text-[11px] text-slate-400">1Y N/A</div>
                )}
              </div>
            </div>

            {/* 6 Valuation Metric Tiles */}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 mb-3.5">
              {metricTiles.map((tile, idx) => {
                const rs = regimeStyle(tile.stats.regime);
                const isSelected = activeMetric === tile.key;
                const pct = tile.stats.percentile;
                return (
                  <button
                    key={`${tile.label}-${idx}`}
                    type="button"
                    onClick={() => onSelectMetric(tile.key)}
                    className={`text-left rounded-xl p-2.5 border transition-all bg-slate-50/85 dark:bg-[#081020]/90 hover:border-sky-500/70 ${
                      isSelected
                        ? 'border-sky-500/80 ring-1 ring-sky-500/30'
                        : 'border-slate-200 dark:border-slate-800/90'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1 mb-1">
                      <span className="text-[11px] font-mono font-bold text-slate-700 dark:text-slate-300">
                        {tile.label}
                      </span>
                      <span className={`px-1.5 py-0.2 rounded text-[10px] font-mono font-semibold border ${rs.pill}`}>
                        {isZh ? rs.zh : rs.en}
                      </span>
                    </div>

                    <div className="text-base font-mono font-bold text-slate-900 dark:text-white leading-tight">
                      {fmtMultiple(tile.stats.latest, tile.suffix)}
                    </div>

                    <div className="mt-0.5 flex items-center justify-between text-[10px] font-mono text-slate-500 dark:text-slate-400">
                      <span className="truncate">{tile.sub}</span>
                      <span>
                        {pct !== null ? `${Math.round(pct)}%` : 'N/A'}
                      </span>
                    </div>

                    {/* Historical Percentile Bar */}
                    <div className="mt-1.5 w-full h-1 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                      <div
                        className={`h-full ${rs.bar}`}
                        style={{ width: `${pct !== null ? Math.max(2, Math.min(100, pct)) : 0}%` }}
                      />
                    </div>

                    <div className="mt-1 flex items-center justify-between text-[10px] font-mono text-slate-500 dark:text-slate-500">
                      <span>
                        {winLabel} μ {tile.stats.mean !== null ? tile.stats.mean.toFixed(1) : 'N/A'}
                      </span>
                      <span
                        className={
                          tile.stats.change_1y === null
                            ? ''
                            : tile.stats.change_1y > 0
                            ? 'text-amber-600 dark:text-amber-400'
                            : 'text-emerald-600 dark:text-emerald-400'
                        }
                      >
                        1Y {fmtSigned(tile.stats.change_1y)}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Aggregate Fundamental Footer Strip */}
            <div className="pt-2.5 border-t border-terminal-border flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-600 dark:text-slate-400">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>
                  {t('总市值', 'MktCap')}:{' '}
                  <strong className="text-slate-900 dark:text-slate-200">
                    {card.total_market_cap_t !== null ? `$${card.total_market_cap_t.toFixed(1)}T` : 'N/A'}
                  </strong>
                </span>
                <span>
                  {t('合计 FCF', 'Agg FCF')}:{' '}
                  <strong className="text-emerald-700 dark:text-emerald-400">
                    {card.ttm_fcf_b !== null ? `$${card.ttm_fcf_b.toFixed(0)}B` : 'N/A'}
                  </strong>
                </span>
                <span>
                  {t('合计 CapEx', 'CapEx')}:{' '}
                  <strong className="text-amber-700 dark:text-amber-400">
                    {card.ttm_capex_b !== null ? `$${card.ttm_capex_b.toFixed(0)}B` : 'N/A'}
                  </strong>
                </span>
              </div>

              <button
                type="button"
                onClick={() => onInspectIndex(card.index_id)}
                className="inline-flex items-center gap-1 text-sky-700 dark:text-sky-400 hover:underline font-semibold"
              >
                <Layers className="w-3 h-3" />
                {t('审计成分股', 'Audit Constituents')}
              </button>
            </div>
          </div>
        );
      })}
    </section>
  );
};
