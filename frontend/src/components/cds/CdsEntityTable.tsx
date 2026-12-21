'use client';

import React, { useMemo } from 'react';
import { Search, ArrowUpDown, Eye, AlertCircle, CheckCircle2 } from 'lucide-react';
import { CdsEntityOverview } from '../../types/cds';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { localizeCdsCategory } from '../../lib/i18n';
import { resolveChartColor } from '../../lib/theme';

interface CdsEntityTableProps {
  entities: CdsEntityOverview[];
  selectedChartSymbols: string[];
  onToggleChartSymbol: (symbol: string) => void;
  onInspectEntity: (entity: CdsEntityOverview) => void;
  categoryFilter: string;
  onCategoryFilterChange: (cat: string) => void;
  search: string;
  onSearchChange: (val: string) => void;
  sortBy: string;
  onSortChange: (val: string) => void;
}

const MiniSparkline: React.FC<{ points: { par_spread_bps: number }[]; color: string }> = ({
  points,
  color,
}) => {
  if (!points || points.length < 2) {
    return <span className="text-[12px] text-slate-400 dark:text-slate-600 font-mono">—</span>;
  }
  const vals = points.map((p) => p.par_spread_bps);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const range = max - min || 1;
  const w = 84;
  const h = 24;
  const coords = vals
    .map((v, i) => {
      const x = (i / (vals.length - 1)) * w;
      const y = h - 2 - ((v - min) / range) * (h - 4);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');

  return (
    <svg width={w} height={h} className="overflow-visible">
      <polyline
        fill="none"
        stroke={color}
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={coords}
      />
    </svg>
  );
};

function spreadColorClass(bps?: number | null): string {
  if (bps == null) return 'text-slate-500';
  if (bps >= 500) return 'text-rose-600 dark:text-rose-400';
  if (bps >= 150) return 'text-orange-600 dark:text-orange-400';
  if (bps >= 80) return 'text-sky-700 dark:text-sky-300';
  return 'text-emerald-600 dark:text-emerald-400';
}

function deltaBadge(val?: number | null) {
  if (val == null) return <span className="text-slate-400 dark:text-slate-600">N/A</span>;
  const sign = val > 0 ? '+' : '';
  // Wider CDS spread = deteriorating credit risk (rose/amber); Tighter = improving (emerald)
  const cls =
    val > 1.0
      ? 'text-rose-600 dark:text-rose-400'
      : val < -1.0
      ? 'text-emerald-600 dark:text-emerald-400'
      : 'text-slate-500 dark:text-slate-400';
  return (
    <span className={`font-semibold ${cls}`}>
      {sign}
      {val.toFixed(1)}
    </span>
  );
}

export const CdsEntityTable: React.FC<CdsEntityTableProps> = ({
  entities,
  selectedChartSymbols,
  onToggleChartSymbol,
  onInspectEntity,
  categoryFilter,
  onCategoryFilterChange,
  search,
  onSearchChange,
  sortBy,
  onSortChange,
}) => {
  const { theme } = useTheme();
  const { locale, t } = useLanguage();
  const isDark = theme === 'dark';

  const counts = useMemo(() => {
    return {
      all: entities.length,
      big_tech: entities.filter((e) => e.category === 'big_tech').length,
      neocloud: entities.filter((e) => e.category === 'neocloud').length,
      benchmark: entities.filter((e) => e.category === 'benchmark').length,
    };
  }, [entities]);

  const filtered = useMemo(() => {
    return entities
      .filter((e) => {
        if (categoryFilter !== 'all' && e.category !== categoryFilter) return false;
        if (search.trim()) {
          const q = search.trim().toLowerCase();
          if (
            !e.symbol.toLowerCase().includes(q) &&
            !e.name.toLowerCase().includes(q) &&
            !e.subsector.toLowerCase().includes(q)
          ) {
            return false;
          }
        }
        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'spread_desc') {
          return (b.par_spread_bps ?? -1) - (a.par_spread_bps ?? -1);
        }
        if (sortBy === 'spread_asc') {
          return (a.par_spread_bps ?? 999999) - (b.par_spread_bps ?? 999999);
        }
        if (sortBy === 'change30_desc') {
          return (b.change_30d_bps ?? -99999) - (a.change_30d_bps ?? -99999);
        }
        if (sortBy === 'change5_desc') {
          return (b.change_5d_bps ?? -99999) - (a.change_5d_bps ?? -99999);
        }
        if (sortBy === 'basis_desc') {
          return (b.spread_vs_ig_bps ?? -99999) - (a.spread_vs_ig_bps ?? -99999);
        }
        if (sortBy === 'trades_desc') {
          return b.total_trades_count - a.total_trades_count;
        }
        return a.symbol.localeCompare(b.symbol);
      });
  }, [entities, categoryFilter, search, sortBy]);

  return (
    <section className="rounded-xl terminal-panel overflow-hidden">
      {/* Controls Bar */}
      <div className="p-4 border-b border-terminal-border flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-3">
        {/* Category Tabs */}
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs">
          {[
            { id: 'all', label: `${t('全部', 'ALL')} (${counts.all})` },
            { id: 'big_tech', label: `${t('科技巨头', 'BIG TECH')} (${counts.big_tech})` },
            { id: 'neocloud', label: `${t('新云与 AI 算力', 'NEOCLOUD & AI INFRA')} (${counts.neocloud})` },
            { id: 'benchmark', label: `${t('指数基准', 'BENCHMARKS')} (${counts.benchmark})` },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => onCategoryFilterChange(tab.id)}
              className={`px-3 py-1.5 rounded-lg border transition-colors ${
                categoryFilter === tab.id
                  ? 'bg-sky-100 dark:bg-sky-600/20 border-sky-500/70 text-sky-800 dark:text-sky-200 font-bold'
                  : 'bg-slate-50 dark:bg-[#091020] border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {/* Search & Sort */}
        <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
          <div className="relative flex-1 sm:w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 dark:text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={t('搜索代码、发行人名称...', 'Search ticker, issuer...')}
              className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border text-slate-900 dark:text-slate-200 placeholder:text-slate-400 dark:placeholder:text-slate-600 focus:outline-none focus:border-sky-500"
            />
          </div>

          <div className="flex items-center gap-1.5 bg-slate-50 dark:bg-[#070c17] border border-terminal-border rounded-lg px-2.5 py-1.5">
            <ArrowUpDown className="w-3.5 h-3.5 text-slate-500" />
            <select
              value={sortBy}
              onChange={(e) => onSortChange(e.target.value)}
              className="bg-transparent text-slate-800 dark:text-slate-300 focus:outline-none text-xs"
            >
              <option value="spread_desc" className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">{t('利差：由高到低', 'Spread: High to Low')}</option>
              <option value="spread_asc" className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">{t('利差：由低到高', 'Spread: Low to High')}</option>
              <option value="change30_desc" className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">{t('30日走阔幅度', '30D Widening')}</option>
              <option value="change5_desc" className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">{t('5日走阔幅度', '5D Widening')}</option>
              <option value="basis_desc" className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">{t('相对 CDX.IG 基差', 'vs CDX.IG Basis')}</option>
              <option value="trades_desc" className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">{t('DTCC 成交活跃度', 'DTCC Liquidity')}</option>
              <option value="symbol_asc" className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">{t('代码 A-Z', 'Ticker A-Z')}</option>
            </select>
          </div>
        </div>
      </div>

      {/* Responsive Table */}
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse font-mono text-xs">
          <thead>
            <tr className="border-b border-terminal-border bg-slate-100 dark:bg-[#080d19] text-[12px] uppercase tracking-wider text-slate-600 dark:text-slate-500">
              <th className="py-3 px-4">{t('曲线', 'Chart')}</th>
              <th className="py-3 px-3">{t('发行人 / 细分行业', 'Entity / Subsector')}</th>
              <th className="py-3 px-3">{t('分组', 'Group')}</th>
              <th className="py-3 px-3 text-right">{t('5Y 平价利差', '5Y Par Spread')}</th>
              <th className="py-3 px-3 text-right">{t('相对 CDX.IG', 'vs CDX.IG')}</th>
              <th className="py-3 px-3 text-right">5D Δ (bp)</th>
              <th className="py-3 px-3 text-right">30D Δ (bp)</th>
              <th className="py-3 px-3 text-right">{t('隐含5年违约率', 'Implied 5Y PD')}</th>
              <th className="py-3 px-3 text-right">{t('期限曲线 / 期权', 'Curve / Options')}</th>
              <th className="py-3 px-3 text-center">{t('走势', 'Trend')}</th>
              <th className="py-3 px-3 text-right">{t('DTCC 成交 / 日期', 'DTCC Prints / As Of')}</th>
              <th className="py-3 px-4 text-right">{t('审计', 'Audit')}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
            {filtered.map((ent) => {
              const isPlotted = selectedChartSymbols.includes(ent.symbol);
              const isUnavailable = ent.status === 'unavailable';
              const entColor = resolveChartColor(ent.color, isDark);
              const catBadge =
                ent.category === 'big_tech'
                  ? 'bg-sky-50 dark:bg-sky-950/80 text-sky-700 dark:text-sky-300 border-sky-200 dark:border-sky-800/60'
                  : ent.category === 'neocloud'
                  ? 'bg-rose-50 dark:bg-rose-950/80 text-rose-700 dark:text-rose-300 border-rose-200 dark:border-rose-800/60'
                  : 'bg-slate-100 dark:bg-slate-800/80 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700';

              return (
                <tr
                  key={ent.symbol}
                  onClick={() => onInspectEntity(ent)}
                  className="hover:bg-sky-50/60 dark:hover:bg-[#0f182c] transition-colors cursor-pointer group"
                >
                  {/* Chart Checkbox */}
                  <td
                    className="py-3 px-4"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      disabled={isUnavailable}
                      aria-label={
                        isPlotted
                          ? `Remove ${ent.symbol} from trend chart`
                          : `Add ${ent.symbol} to trend chart`
                      }
                      aria-pressed={isPlotted && !isUnavailable}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (!isUnavailable) onToggleChartSymbol(ent.symbol);
                      }}
                      className={`w-4 h-4 rounded border flex items-center justify-center transition-colors focus:outline-none focus:ring-2 focus:ring-sky-500 ${
                        isUnavailable
                          ? 'border-slate-300 dark:border-slate-800 bg-slate-100 dark:bg-slate-900/50 cursor-not-allowed'
                          : isPlotted
                          ? 'border-transparent text-white'
                          : 'border-slate-400 dark:border-slate-600 hover:border-sky-500 dark:hover:border-sky-400'
                      }`}
                      style={
                        isPlotted && !isUnavailable
                          ? { backgroundColor: entColor }
                          : undefined
                      }
                      title={
                        isUnavailable
                          ? t('无活跃 DTCC 5Y CDS 市场可绘制', 'No active DTCC 5Y CDS market to plot')
                          : isPlotted
                          ? t('从趋势图移除', 'Remove from trend chart')
                          : t('加入趋势图对比', 'Add to trend chart')
                      }
                    >
                      {isPlotted && !isUnavailable && (
                        <CheckCircle2 className="w-3 h-3 text-white dark:text-[#060910]" />
                      )}
                    </button>
                  </td>

                  {/* Entity Name */}
                  <td className="py-3 px-3">
                    <div className="flex items-center gap-2">
                      <span
                        className="w-2.5 h-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: entColor }}
                      />
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900 dark:text-slate-100 text-sm">
                            {ent.symbol}
                          </span>
                          {ent.red_code && (
                            <span className="text-[12px] text-slate-500">
                              RED:{ent.red_code}
                            </span>
                          )}
                        </div>
                        <div className="text-[13px] text-slate-600 dark:text-slate-400 truncate max-w-[260px]">
                          {ent.name}
                        </div>
                        <div className="text-[12px] text-slate-500">{ent.subsector}</div>
                      </div>
                    </div>
                  </td>

                  {/* Category */}
                  <td className="py-3 px-3">
                    <span
                      className={`px-2 py-0.5 text-[12px] rounded border uppercase font-semibold ${catBadge}`}
                    >
                      {localizeCdsCategory(ent.category, locale)}
                    </span>
                  </td>

                  {/* 5Y Par Spread */}
                  <td className="py-3 px-3 text-right">
                    {ent.par_spread_bps != null ? (
                      <div>
                        <span
                          className={`text-sm font-bold ${spreadColorClass(
                            ent.par_spread_bps
                          )}`}
                        >
                          {ent.par_spread_bps.toFixed(1)}
                        </span>
                        <span className="text-[12px] text-slate-500 ml-1">bps</span>
                        <div className="text-[12px] text-slate-500">
                          {ent.tenor_label} · {ent.maturity_date?.slice(0, 7) || ''}
                        </div>
                      </div>
                    ) : (
                      <div>
                        <span className="text-slate-500 font-semibold">N/A</span>
                        <div className="text-[12px] text-amber-600 dark:text-amber-500/80 flex items-center justify-end gap-1">
                          <AlertCircle className="w-3 h-3" />
                          {t('无 5Y CDS', 'No 5Y CDS')}
                        </div>
                      </div>
                    )}
                  </td>

                  {/* Excess Spread vs CDX.NA.IG */}
                  <td className="py-3 px-3 text-right">
                    {ent.spread_vs_ig_bps != null ? (
                      <span
                        className={`font-semibold ${
                          ent.spread_vs_ig_bps >= 100
                            ? 'text-rose-600 dark:text-rose-400'
                            : ent.spread_vs_ig_bps >= 20
                            ? 'text-amber-700 dark:text-amber-300'
                            : 'text-emerald-600 dark:text-emerald-400'
                        }`}
                      >
                        {ent.spread_vs_ig_bps >= 0 ? '+' : ''}
                        {ent.spread_vs_ig_bps.toFixed(0)}
                        <span className="text-[11px] font-normal text-slate-500 ml-0.5">bp</span>
                      </span>
                    ) : (
                      <span className="text-slate-400 dark:text-slate-600">—</span>
                    )}
                  </td>

                  {/* 5D Change */}
                  <td className="py-3 px-3 text-right">{deltaBadge(ent.change_5d_bps)}</td>

                  {/* 30D Change */}
                  <td className="py-3 px-3 text-right">{deltaBadge(ent.change_30d_bps)}</td>

                  {/* Implied 5Y PD */}
                  <td className="py-3 px-3 text-right">
                    {ent.implied_pd_5y_pct != null ? (
                      <span
                        className={
                          ent.implied_pd_5y_pct >= 30
                            ? 'text-rose-600 dark:text-rose-400 font-bold'
                            : ent.implied_pd_5y_pct >= 12
                            ? 'text-amber-700 dark:text-amber-300 font-semibold'
                            : 'text-slate-700 dark:text-slate-300'
                        }
                      >
                        {ent.implied_pd_5y_pct.toFixed(1)}%
                      </span>
                    ) : (
                      <span className="text-slate-400 dark:text-slate-600">N/A</span>
                    )}
                  </td>

                  {/* Multi-Tenor Curve & Options Linkage */}
                  <td className="py-3 px-3 text-right">
                    <div className="space-y-0.5">
                      {ent.is_curve_inverted ? (
                        <span className="inline-block px-1.5 py-0.5 rounded text-[10px] font-bold bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-800">
                          {t('曲线倒挂', 'CURVE INVERTED')} ({ent.slope_1s5s_bps != null ? `${ent.slope_1s5s_bps.toFixed(0)}bp` : '3s5s'})
                        </span>
                      ) : ent.slope_1s5s_bps != null || ent.slope_5s10s_bps != null ? (
                        <div className="text-[11px] text-slate-600 dark:text-slate-300">
                          {ent.slope_1s5s_bps != null ? `1s5s ${ent.slope_1s5s_bps >= 0 ? '+' : ''}${ent.slope_1s5s_bps.toFixed(0)}` : ''}
                          {ent.slope_1s5s_bps != null && ent.slope_5s10s_bps != null ? ' · ' : ''}
                          {ent.slope_5s10s_bps != null ? `5s10s ${ent.slope_5s10s_bps >= 0 ? '+' : ''}${ent.slope_5s10s_bps.toFixed(0)}` : ''}
                        </div>
                      ) : (
                        <div className="text-[11px] text-slate-500">
                          {ent.upfront_pct != null ? `UF ${ent.upfront_pct >= 0 ? '+' : ''}${ent.upfront_pct.toFixed(1)}%` : 'N/A'}
                        </div>
                      )}
                      {ent.options_symbol && ent.options_iv_rank != null && (
                        <div className="text-[11px] text-sky-700 dark:text-sky-400">
                          Opt IVR {Math.round(ent.options_iv_rank)}
                          {ent.options_skew_score != null ? ` / Sk ${Math.round(ent.options_skew_score)}` : ''}
                        </div>
                      )}
                    </div>
                  </td>

                  {/* Sparkline */}
                  <td className="py-3 px-3">
                    <div className="flex justify-center">
                      <MiniSparkline points={ent.sparkline} color={entColor} />
                    </div>
                  </td>

                  {/* Liquidity & Date */}
                  <td className="py-3 px-3 text-right">
                    {ent.total_trades_count > 0 ? (
                      <div>
                        <span className="text-slate-800 dark:text-slate-200 font-medium">
                          {ent.total_trades_count.toLocaleString()}
                        </span>
                        <span className="text-[12px] text-slate-500 ml-1">
                          ({ent.active_days_count}d)
                        </span>
                        <div className="text-[12px] text-slate-500 flex items-center justify-end gap-1">
                          <span>{ent.latest_date || 'N/A'}</span>
                          {ent.is_stale && ent.stale_days != null && (
                            <span
                              className="px-1 rounded text-[10px] bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800/70"
                              title={t(
                                `最近一笔有效 DTCC 成交距截至日已过去 ${ent.stale_days} 个自然日`,
                                `Last qualifying DTCC print was ${ent.stale_days} calendar days before as-of date`
                              )}
                            >
                              {t(`陈旧 ${ent.stale_days}天`, `STALE ${ent.stale_days}d`)}
                            </span>
                          )}
                        </div>
                      </div>
                    ) : (
                      <span className="text-[12px] text-slate-400 dark:text-slate-600">{t('0 笔成交', '0 prints')}</span>
                    )}
                  </td>

                  {/* Inspect Button */}
                  <td className="py-3 px-4 text-right">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onInspectEntity(ent);
                      }}
                      className="px-2 py-1 rounded bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 group-hover:border-sky-500 group-hover:text-sky-700 dark:group-hover:text-sky-300 transition-colors inline-flex items-center gap-1 text-[12px]"
                    >
                      <Eye className="w-3 h-3" />
                      {t('详情', 'DETAIL')}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
};
