'use client';

import React, { useMemo } from 'react';
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  YAxis,
} from 'recharts';
import {
  AlertCircle,
  ArrowUpRight,
  ChevronRight,
  Filter,
  Info,
  Search,
  Star,
} from 'lucide-react';
import { LiquidityIndicatorCard } from '../../types/liquidity';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { formatFrequency, getRegimeVisual } from './regimeStyles';

interface LiquidityIndicatorGridProps {
  indicators: LiquidityIndicatorCard[];
  scopeFilter: 'all' | 'core';
  onScopeFilterChange: (scope: 'all' | 'core') => void;
  pillarFilter: string;
  onPillarFilterChange: (pillar: string) => void;
  statusFilter: string;
  onStatusFilterChange: (status: string) => void;
  search: string;
  onSearchChange: (q: string) => void;
  onInspectIndicator: (ind: LiquidityIndicatorCard) => void;
}

const PILLAR_TABS = [
  { id: 'all', zh: '全部维度', en: 'All Pillars' },
  { id: 'money_market', zh: '货币市场与准备金', en: 'Money Market & Reserves' },
  { id: 'balance_sheet', zh: '美联储净流动性', en: 'Fed Net Liquidity' },
  { id: 'credit_funding', zh: '信用与商票利差', en: 'Credit & CP Spreads' },
  { id: 'treasury_depth', zh: '美债深度与波动', en: 'Treasury Depth & Vol' },
  { id: 'systemic_stress', zh: '系统性压力指数', en: 'Systemic Stress' },
];

export const LiquidityIndicatorGrid: React.FC<LiquidityIndicatorGridProps> = ({
  indicators,
  scopeFilter,
  onScopeFilterChange,
  pillarFilter,
  onPillarFilterChange,
  statusFilter,
  onStatusFilterChange,
  search,
  onSearchChange,
  onInspectIndicator,
}) => {
  const { theme } = useTheme();
  const { locale, isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return indicators.filter((ind) => {
      if (scopeFilter === 'core' && !ind.is_core) return false;
      if (pillarFilter !== 'all' && ind.pillar !== pillarFilter) return false;
      if (statusFilter === 'elevated' && ind.status !== 'caution' && ind.status !== 'stress') return false;
      if (statusFilter === 'loose' && ind.status !== 'loose') return false;
      if (q) {
        const hay = `${ind.name_zh} ${ind.name_en} ${ind.short_label} ${ind.short_label_en || ''} ${ind.source_series} ${ind.pillar_zh} ${ind.pillar_en || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [indicators, scopeFilter, pillarFilter, statusFilter, search]);

  const coreCount = useMemo(() => indicators.filter((i) => i.is_core).length, [indicators]);
  const elevatedCount = useMemo(
    () => indicators.filter((i) => i.status === 'caution' || i.status === 'stress').length,
    [indicators]
  );

  return (
    <section className="mb-8">
      {/* Filter & Search Toolbar */}
      <div className="terminal-panel rounded-xl p-3.5 mb-4 flex flex-col xl:flex-row items-stretch xl:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {/* Core 12 vs All 22 toggle */}
          <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 font-mono text-xs">
            <button
              type="button"
              onClick={() => onScopeFilterChange('all')}
              className={`px-3 py-1 rounded-md font-semibold transition-all ${
                scopeFilter === 'all'
                  ? 'bg-sky-600 text-white shadow'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {isZh ? `全部指标 (${indicators.length})` : `All (${indicators.length})`}
            </button>
            <button
              type="button"
              onClick={() => onScopeFilterChange('core')}
              className={`px-3 py-1 rounded-md font-semibold transition-all flex items-center gap-1 ${
                scopeFilter === 'core'
                  ? 'bg-emerald-600 text-white shadow'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Star className="w-3 h-3" />
              {isZh ? `核心 ${coreCount} 项 (清单必含)` : `Core ${coreCount} (Must-Watch)`}
            </button>
          </div>

          {/* Pillar filter pills */}
          <div className="flex flex-wrap items-center gap-1">
            {PILLAR_TABS.map((tab) => {
              const active = pillarFilter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onPillarFilterChange(tab.id)}
                  className={`px-2.5 py-1 rounded-md text-xs font-mono transition-colors border ${
                    active
                      ? 'bg-sky-100 dark:bg-sky-950/80 text-sky-800 dark:text-sky-300 border-sky-400 dark:border-sky-600 font-semibold'
                      : 'bg-transparent border-transparent text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/70'
                  }`}
                >
                  {isZh ? tab.zh : tab.en}
                </button>
              );
            })}
          </div>
        </div>

        {/* Status Quick Filter & Search */}
        <div className="flex flex-wrap items-center gap-2 justify-end">
          <div className="flex items-center gap-1 font-mono text-xs">
            <Filter className="w-3.5 h-3.5 text-slate-400 mr-0.5" />
            <button
              type="button"
              onClick={() => onStatusFilterChange(statusFilter === 'elevated' ? 'all' : 'elevated')}
              className={`px-2.5 py-1 rounded-md border transition-colors ${
                statusFilter === 'elevated'
                  ? 'bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border-amber-400 dark:border-amber-600 font-semibold'
                  : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:border-amber-500/50'
              }`}
            >
              {isZh ? `仅看偏紧/压力 (${elevatedCount})` : `Tight/Stress (${elevatedCount})`}
            </button>
            <button
              type="button"
              onClick={() => onStatusFilterChange(statusFilter === 'loose' ? 'all' : 'loose')}
              className={`px-2.5 py-1 rounded-md border transition-colors ${
                statusFilter === 'loose'
                  ? 'bg-emerald-100 dark:bg-emerald-950/70 text-emerald-800 dark:text-emerald-300 border-emerald-400 dark:border-emerald-600 font-semibold'
                  : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:border-emerald-500/50'
              }`}
            >
              {t('仅看宽松', 'Loose Only')}
            </button>
          </div>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={t('搜索指标 (如 RDE, SRF, MOVE...)', 'Search indicators (RDE, SRF, MOVE...)')}
              className="pl-8 pr-3 py-1.5 text-xs font-mono rounded-lg bg-terminal-surface border border-terminal-border text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:border-sky-500 w-56"
            />
          </div>
        </div>
      </div>

      {/* Indicator Cards Grid */}
      {filtered.length === 0 ? (
        <div className="terminal-panel rounded-xl py-12 text-center font-mono text-xs text-slate-500">
          {t(
            '没有匹配当前筛选条件的流动性指标，请清空搜索或切换维度。',
            'No liquidity indicators match the current filters. Clear search or switch pillars.'
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {filtered.map((ind) => {
            const vis = getRegimeVisual(ind.status, isDark);
            const gradId = `liq-spark-${ind.id}`;
            const hasSpark = ind.sparkline.length >= 2;
            const warningsList = isZh
              ? ind.warnings
              : ind.warnings_en && ind.warnings_en.length > 0
              ? ind.warnings_en
              : ind.warnings;

            return (
              <article
                key={ind.id}
                onClick={() => onInspectIndicator(ind)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onInspectIndicator(ind);
                  }
                }}
                className={`terminal-card rounded-xl p-4 flex flex-col justify-between cursor-pointer group ${vis.borderClass}`}
              >
                <div>
                  {/* Card Top Header */}
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 group-hover:text-sky-600 dark:group-hover:text-sky-300 transition-colors">
                          {isZh ? ind.name_zh : ind.name_en}
                        </h3>
                        {ind.is_core && (
                          <span className="px-1.5 py-0.5 text-[10px] font-mono font-bold rounded bg-sky-100 dark:bg-sky-950/90 text-sky-700 dark:text-sky-300 border border-sky-300 dark:border-sky-800">
                            {t('核心', 'CORE')}
                          </span>
                        )}
                        <span className="px-1.5 py-0.5 text-[10px] font-mono rounded bg-slate-100 dark:bg-slate-900 text-slate-500 dark:text-slate-400 border border-slate-200 dark:border-slate-800">
                          {formatFrequency(ind.frequency, locale)}
                        </span>
                      </div>
                      <p className="text-[11px] font-mono text-slate-500 dark:text-slate-400 truncate mt-0.5">
                        {isZh ? ind.name_en : ind.pillar_en || ind.source_series}
                      </p>
                    </div>

                    <div className="flex flex-col items-end gap-1 shrink-0">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[11px] font-mono font-semibold border flex items-center gap-1 ${vis.badgeClass}`}
                      >
                        <span className={`w-1.5 h-1.5 rounded-full ${vis.dotClass}`} />
                        {isZh ? ind.status_label_zh : ind.status_label_en || ind.status_label_zh}
                      </span>
                      {ind.is_stale && (
                        <span
                          className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-amber-100 dark:bg-amber-950/80 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-700"
                          title={warningsList.join('; ')}
                        >
                          {isZh ? `滞后 (${ind.stale_days}天)` : `STALE (${ind.stale_days}d)`}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Hero Value + Deltas + Mini Sparkline */}
                  <div className="grid grid-cols-12 gap-2 items-center my-2.5">
                    <div className="col-span-7">
                      <div className={`text-2xl font-mono font-bold tracking-tight ${vis.textClass}`}>
                        {ind.display_value}
                      </div>
                      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 mt-1 text-[11px] font-mono text-slate-500 dark:text-slate-400">
                        <span>{t('日期:', 'Date:')} {ind.latest_date || 'N/A'}</span>
                        {ind.change_1p_text && (
                          <span>
                            {t('1期:', '1P:')}{' '}
                            <strong className="text-slate-700 dark:text-slate-200">
                              {ind.change_1p_text}
                            </strong>
                          </span>
                        )}
                        {ind.change_1m_text && (
                          <span>
                            {t('1月:', '1M:')}{' '}
                            <strong className="text-slate-700 dark:text-slate-200">
                              {ind.change_1m_text}
                            </strong>
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Sparkline */}
                    <div className="col-span-5 h-[56px]">
                      {hasSpark ? (
                        <ResponsiveContainer width="100%" height="100%">
                          <AreaChart data={ind.sparkline} margin={{ top: 4, right: 2, bottom: 2, left: 2 }}>
                            <defs>
                              <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                                <stop offset="0%" stopColor={vis.strokeHex} stopOpacity={0.35} />
                                <stop offset="100%" stopColor={vis.strokeHex} stopOpacity={0.02} />
                              </linearGradient>
                            </defs>
                            <YAxis domain={['auto', 'auto']} hide />
                            <Tooltip
                              contentStyle={{
                                backgroundColor: isDark ? '#091122' : '#ffffff',
                                borderColor: isDark ? '#1e293b' : '#cbd5e1',
                                borderRadius: '6px',
                                fontSize: '11px',
                                padding: '4px 8px',
                              }}
                              labelStyle={{ color: isDark ? '#94a3b8' : '#475569', fontFamily: 'monospace' }}
                              formatter={(val: any) => [
                                typeof val === 'number' ? val.toFixed(ind.decimals) : val,
                                isZh ? ind.short_label : ind.short_label_en || ind.short_label,
                              ]}
                            />
                            <Area
                              type="monotone"
                              dataKey="value"
                              stroke={vis.strokeHex}
                              strokeWidth={1.8}
                              fill={`url(#${gradId})`}
                              isAnimationActive={false}
                              dot={false}
                            />
                          </AreaChart>
                        </ResponsiveContainer>
                      ) : (
                        <div className="h-full flex items-center justify-center rounded border border-dashed border-slate-300 dark:border-slate-800 text-[11px] font-mono text-slate-400">
                          {t('暂无序列', 'NO SERIES')}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* 1-Year Empirical Percentile Bar */}
                  {ind.percentile_1y !== null && (
                    <div className="mb-3">
                      <div className="flex items-center justify-between text-[10px] font-mono text-slate-500 dark:text-slate-400 mb-1">
                        <span>{t('近1年分位:', '1Y Pct:')} {ind.percentile_1y.toFixed(0)}%</span>
                        {ind.min_1y !== null && ind.max_1y !== null && (
                          <span>
                            {t('1Y区间:', '1Y Range:')} {ind.min_1y.toFixed(ind.decimals)} ~ {ind.max_1y.toFixed(ind.decimals)}
                          </span>
                        )}
                      </div>
                      <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-800/90 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${vis.barClass}`}
                          style={{ width: `${Math.max(3, Math.min(100, ind.percentile_1y))}%` }}
                        />
                      </div>
                    </div>
                  )}

                  {/* Inline Dynamic Reading Explanation (Always visible!) */}
                  <div className="rounded-lg p-2.5 bg-slate-50 dark:bg-[#081020] border border-slate-200/90 dark:border-slate-800/90 mb-3">
                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-sky-700 dark:text-sky-400 mb-1">
                      <Info className="w-3.5 h-3.5 shrink-0" />
                      <span>
                        {t('读数解读', 'Reading')} ·{' '}
                        {isZh ? ind.reading_headline_zh : ind.reading_headline_en || ind.reading_headline_zh}
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                      {isZh
                        ? ind.reading_interpretation_zh
                        : ind.reading_interpretation_en || ind.reading_interpretation_zh}
                    </p>
                  </div>

                  {/* Quick Audit Component Chips (up to 3 key components) */}
                  {ind.components.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mb-2.5">
                      {ind.components.slice(0, 3).map((comp, idx) => {
                        const rawLabel = isZh ? comp.label : comp.label_en || comp.label;
                        const cleanLabel = isZh
                          ? rawLabel.replace(/^联动：/, '')
                          : rawLabel.replace(/^Linked:\s*/i, '');
                        return (
                          <span
                            key={idx}
                            className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-100/90 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300"
                          >
                            {cleanLabel}: <strong>{comp.value_text}</strong>
                          </span>
                        );
                      })}
                    </div>
                  )}

                  {warningsList.length > 0 && ind.latest_value === null && (
                    <div className="flex items-center gap-1.5 text-[11px] font-mono text-amber-700 dark:text-amber-400 mb-2">
                      <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                      <span>{warningsList[0]}</span>
                    </div>
                  )}
                </div>

                {/* Footer: Provenance + Inspect CTA */}
                <div className="pt-2.5 border-t border-slate-200/80 dark:border-slate-800/80 flex items-center justify-between text-[11px] font-mono">
                  <span className="text-slate-500 dark:text-slate-400 truncate max-w-[65%]" title={ind.source_series}>
                    {ind.source_name}
                  </span>
                  <span className="text-sky-700 dark:text-sky-400 group-hover:translate-x-0.5 transition-transform flex items-center gap-0.5 font-semibold">
                    {t('深度解读与曲线', 'Deep Dive & Chart')}
                    <ChevronRight className="w-3.5 h-3.5" />
                  </span>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Subtle footer note on indicator directionality */}
      <div className="mt-3 flex flex-wrap items-center justify-between text-[11px] font-mono text-slate-500 dark:text-slate-400 px-1 gap-2">
        <span>
          {t(
            '点击任意指标卡片可展开完整历史曲线、原始构成审计明细、阈值判读表与官方数据链接。',
            'Click any indicator card to view full historical charts, raw audit breakdowns, threshold bands, and official source links.'
          )}
        </span>
        <span className="flex items-center gap-1">
          <ArrowUpRight className="w-3.5 h-3.5 text-emerald-500" />
          {t(
            '所有读数 100% 源自官方公开数据接口，缺失项严格标注 N/A',
            'All readings 100% sourced from official public feeds; missing values strictly labeled N/A'
          )}
        </span>
      </div>
    </section>
  );
};
