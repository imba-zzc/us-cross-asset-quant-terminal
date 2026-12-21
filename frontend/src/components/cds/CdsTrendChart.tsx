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
import { Layers, Info, Flag, Plus, Trash2 } from 'lucide-react';
import { CdsEntityOverview, CdsSeriesPoint } from '../../types/cds';
import { EventAnnotation } from '../../types/analytics';
import { createAnnotation, deleteAnnotation, fetchAnnotations } from '../../lib/analyticsApi';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';
import { resolveChartColor } from '../../lib/theme';

export type ScaleMode = 'dual' | 'linear' | 'log' | 'indexed' | 'basis';

interface CdsTrendChartProps {
  entities: CdsEntityOverview[];
  series: CdsSeriesPoint[];
  basisSeries?: CdsSeriesPoint[];
  selectedSymbols: string[];
  onToggleSymbol: (symbol: string) => void;
  onApplyPreset: (symbols: string[]) => void;
  scaleMode: ScaleMode;
  onScaleModeChange: (mode: ScaleMode) => void;
  lookbackDays: number;
  onLookbackChange: (days: number) => void;
  onSelectEntityForAudit: (entity: CdsEntityOverview) => void;
}

const PRESETS: { id: string; labelZh: string; labelEn: string; symbols: string[] }[] = [
  {
    id: 'spotlight',
    labelZh: 'AI 信用焦点组合',
    labelEn: 'AI Credit Spotlight',
    symbols: ['CRWV', 'ORCL', 'NVDA', 'META', 'AMZN', 'GOOGL', 'MSFT'],
  },
  {
    id: 'hyperscalers',
    labelZh: '科技巨头云厂商',
    labelEn: 'Big Tech Hyperscalers',
    symbols: ['ORCL', 'META', 'AMZN', 'GOOGL', 'MSFT', 'AAPL', 'CDX_IG'],
  },
  {
    id: 'silicon',
    labelZh: 'AI 芯片与基础设施',
    labelEn: 'AI Silicon & Infra',
    symbols: ['AVGO', 'AMD', 'NVDA', 'INTC', 'DELL', 'IBM'],
  },
  {
    id: 'neocloud',
    labelZh: '新云与数据中心',
    labelEn: 'Neocloud & Data Center',
    symbols: ['CRWV', 'ORCL', 'EQIX', 'IRM', 'DLR', 'CDX_HY'],
  },
];

const LOOKBACK_OPTIONS = [
  { label: '1M', days: 30 },
  { label: '3M', days: 90 },
  { label: '6M', days: 180 },
  { label: '1Y', days: 365 },
  { label: 'ALL', days: 0 },
];

export const CdsTrendChart: React.FC<CdsTrendChartProps> = ({
  entities,
  series,
  basisSeries = [],
  selectedSymbols,
  onToggleSymbol,
  onApplyPreset,
  scaleMode,
  onScaleModeChange,
  lookbackDays,
  onLookbackChange,
  onSelectEntityForAudit,
}) => {
  const { theme } = useTheme();
  const { t } = useLanguage();
  const isDark = theme === 'dark';

  const [annotations, setAnnotations] = useState<EventAnnotation[]>([]);
  const [showAddAnn, setShowAddAnn] = useState(false);
  const [annDate, setAnnDate] = useState('');
  const [annLabel, setAnnLabel] = useState('');
  const [annCategory, setAnnCategory] = useState('debt');

  useEffect(() => {
    const controller = new AbortController();
    fetchAnnotations('cds', true, controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) setAnnotations(items);
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const handleAddAnnotation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!annDate || !annLabel.trim()) return;
    try {
      const colorMap: Record<string, string> = {
        debt: '#f43f5e',
        earnings: '#f59e0b',
        macro: '#38bdf8',
        policy: '#a855f7',
        custom: '#10b981',
      };
      const created = await createAnnotation({
        event_date: annDate,
        scope: 'cds',
        label: annLabel.trim(),
        category: annCategory,
        color: colorMap[annCategory] || '#f43f5e',
      });
      setAnnotations((prev) => [...prev, created]);
      setAnnLabel('');
      setShowAddAnn(false);
    } catch (err) {
      console.error('Failed to add CDS annotation:', err);
    }
  };

  const handleDeleteAnnotation = async (id: number) => {
    try {
      await deleteAnnotation(id);
      setAnnotations((prev) => prev.filter((a) => a.id !== id));
    } catch (err) {
      console.error('Failed to delete CDS annotation:', err);
    }
  };

  const entityMap = useMemo(() => {
    const map: Record<string, CdsEntityOverview> = {};
    entities.forEach((e) => {
      map[e.symbol] = e;
    });
    return map;
  }, [entities]);

  const activeEntities = useMemo(
    () => entities.filter((e) => e.status !== 'unavailable'),
    [entities]
  );

  // Determine which selected symbols actually have data in the series
  const activeSelectedSymbols = useMemo(
    () => selectedSymbols.filter((sym) => entityMap[sym] && entityMap[sym].status !== 'unavailable'),
    [selectedSymbols, entityMap]
  );

  // Classify high-spread (>= 500 bps max or CRWV) onto right axis in Dual Axis mode
  const rightAxisSymbols = useMemo(() => {
    const set = new Set<string>();
    if (scaleMode !== 'dual') return set;

    const spreads = activeSelectedSymbols
      .map((s) => ({ sym: s, val: entityMap[s]?.period_high_bps ?? entityMap[s]?.par_spread_bps ?? 0 }))
      .filter((x) => x.val > 0);

    const hasLow = spreads.some((x) => x.val < 500);
    const hasHigh = spreads.some((x) => x.val >= 500);

    if (hasLow && hasHigh) {
      spreads.forEach((x) => {
        if (x.val >= 500) set.add(x.sym);
      });
    }
    return set;
  }, [activeSelectedSymbols, entityMap, scaleMode]);

  const hasRightAxis = rightAxisSymbols.size > 0;

  // Build transformed data for chart (indexed mode rebases to 100; basis mode uses spread - CDX.NA.IG)
  const chartData = useMemo(() => {
    if (scaleMode === 'basis') {
      return basisSeries || [];
    }
    if (!series || series.length === 0) return [];
    if (scaleMode !== 'indexed') return series;

    const baseValues: Record<string, number> = {};
    for (const sym of activeSelectedSymbols) {
      for (const row of series) {
        const v = row[sym];
        if (typeof v === 'number' && v > 0) {
          baseValues[sym] = v;
          break;
        }
      }
    }

    return series.map((row) => {
      const next: CdsSeriesPoint = { date: row.date };
      for (const sym of activeSelectedSymbols) {
        const v = row[sym];
        const base = baseValues[sym];
        if (typeof v === 'number' && base && base > 0) {
          next[sym] = Number(((v / base) * 100).toFixed(2));
        } else {
          next[sym] = null;
        }
      }
      return next;
    });
  }, [series, basisSeries, scaleMode, activeSelectedSymbols]);

  const chartDateSet = useMemo(() => new Set(chartData.map((r) => r.date)), [chartData]);

  return (
    <section className="rounded-xl terminal-panel p-5 mb-6">
      {/* Top Toolbar: Presets, Lookback, Scale Mode */}
      <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4 pb-4 border-b border-terminal-border">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Layers className="w-4 h-4 text-sky-600 dark:text-sky-400" />
            <h2 className="text-sm font-mono font-bold uppercase tracking-wider text-slate-900 dark:text-slate-100">
              {t('5年期企业 CDS 利差走势 (bps)', '5Y Corporate CDS Spread Trends (bps)')}
            </h2>
            {hasRightAxis && (
              <span className="px-2 py-0.5 text-[12px] font-mono rounded bg-rose-50 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-800/70">
                {t(
                  `双轴模式已启用：${Array.from(rightAxisSymbols).join(', ')} 位于右轴`,
                  `DUAL SCALE ACTIVE: ${Array.from(rightAxisSymbols).join(', ')} ON RIGHT AXIS`
                )}
              </span>
            )}
          </div>
          <p className="text-[13px] font-mono text-slate-500 mt-1">
            {t(
              '源自 DTCC SEC SBSDR 与 CFTC 公开成交记录的每日中位数 5Y 美元高级无担保平价利差；基点越高代表市场定价违约风险越大。',
              'Daily median 5Y senior USD par spreads from DTCC SEC SBSDR & CFTC public trade tapes. Higher bps = higher perceived default risk.'
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Lookback Selector */}
          <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-950 border border-slate-300 dark:border-terminal-border font-mono text-[13px]">
            {LOOKBACK_OPTIONS.map((opt) => (
              <button
                key={opt.label}
                onClick={() => onLookbackChange(opt.days)}
                className={`px-2.5 py-1 rounded transition-colors ${
                  lookbackDays === opt.days
                    ? 'bg-sky-600 text-white font-bold shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                {opt.label === 'ALL' ? t('全部', 'ALL') : opt.label}
              </button>
            ))}
          </div>

          {/* Scale Mode Selector */}
          <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-950 border border-slate-300 dark:border-terminal-border font-mono text-[13px]">
            {(
              [
                { id: 'dual', label: t('双轴', 'DUAL AXIS') },
                { id: 'linear', label: t('线性', 'LINEAR') },
                { id: 'log', label: t('对数', 'LOG') },
                { id: 'indexed', label: t('基期100', 'INDEX 100') },
                { id: 'basis', label: t('相对CDX.IG', 'VS CDX.IG') },
              ] as { id: ScaleMode; label: string }[]
            ).map((m) => (
              <button
                key={m.id}
                onClick={() => onScaleModeChange(m.id)}
                className={`px-2.5 py-1 rounded transition-colors ${
                  scaleMode === m.id
                    ? 'bg-amber-600 text-white font-bold shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setShowAddAnn((p) => !p)}
            className="px-2.5 py-1.5 rounded-lg border border-terminal-border bg-slate-50 dark:bg-[#091020] text-amber-700 dark:text-amber-300 hover:border-amber-500 font-mono text-xs flex items-center gap-1"
            title={t('在图表上标注发债、财报或 FOMC 等关键事件', 'Pin bond issuance, earnings, or FOMC event markers onto chart')}
          >
            <Flag className="w-3.5 h-3.5" />
            {t('标记事件', 'Event')}
          </button>
        </div>
      </div>

      {showAddAnn && (
        <form
          onSubmit={handleAddAnnotation}
          className="mt-3 p-3 rounded-lg bg-slate-50 dark:bg-[#091020] border border-amber-400/50 flex flex-wrap items-center gap-2 font-mono text-xs"
        >
          <input
            type="date"
            value={annDate}
            onChange={(e) => setAnnDate(e.target.value)}
            className="px-2 py-1 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white"
            required
          />
          <input
            type="text"
            value={annLabel}
            onChange={(e) => setAnnLabel(e.target.value)}
            placeholder={t('事件标签（如 ORCL 发债 $18B、FOMC 决议、资本开支指引）...', 'Event label (e.g. ORCL $18B Bond Issue, FOMC, CapEx Guide)...')}
            className="flex-1 min-w-[200px] px-2.5 py-1 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white"
            required
          />
          <select
            value={annCategory}
            onChange={(e) => setAnnCategory(e.target.value)}
            className="px-2 py-1 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-800 dark:text-slate-200"
          >
            <option value="debt">{t('发债 / 资本开支', 'Debt / CapEx')}</option>
            <option value="earnings">{t('财报', 'Earnings')}</option>
            <option value="macro">{t('宏观 / FOMC', 'Macro / FOMC')}</option>
            <option value="policy">{t('政策监管', 'Policy')}</option>
            <option value="custom">{t('自定义', 'Custom')}</option>
          </select>
          <button
            type="submit"
            className="px-3 py-1 rounded bg-amber-600 hover:bg-amber-500 text-white font-semibold flex items-center gap-1"
          >
            <Plus className="w-3.5 h-3.5" />
            {t('添加标注', 'Pin Event')}
          </button>
        </form>
      )}

      {/* Group Preset Chips */}
      <div className="flex flex-wrap items-center gap-2 py-3 border-b border-slate-200 dark:border-slate-800/70">
        <span className="text-[12px] font-mono uppercase tracking-wider text-slate-500 mr-1">
          {t('预设组合:', 'PRESETS:')}
        </span>
        {PRESETS.map((preset) => {
          const isExactMatch =
            preset.symbols.length === selectedSymbols.length &&
            preset.symbols.every((s) => selectedSymbols.includes(s));
          return (
            <button
              key={preset.id}
              type="button"
              onClick={() => onApplyPreset(preset.symbols)}
              className={`px-2.5 py-1 rounded text-[13px] font-mono border transition-colors ${
                isExactMatch
                  ? 'bg-sky-100 dark:bg-sky-500/20 border-sky-500/70 dark:border-sky-400/70 text-sky-800 dark:text-sky-200 font-semibold'
                  : 'bg-slate-50 dark:bg-[#091020] border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 hover:border-slate-400 dark:hover:border-slate-600'
              }`}
            >
              {t(preset.labelZh, preset.labelEn)}
            </button>
          );
        })}
        <div className="ml-auto flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onApplyPreset(activeEntities.map((e) => e.symbol))}
            className="px-2 py-1 rounded text-[12px] font-mono border border-terminal-border bg-slate-50 dark:bg-[#091020] text-slate-600 dark:text-slate-400 hover:text-sky-700 dark:hover:text-sky-300"
          >
            {t('全选', 'Select All')}
          </button>
          <button
            type="button"
            onClick={() => onApplyPreset([])}
            className="px-2 py-1 rounded text-[12px] font-mono border border-terminal-border bg-slate-50 dark:bg-[#091020] text-slate-600 dark:text-slate-400 hover:text-rose-700 dark:hover:text-rose-300"
          >
            {t('清空', 'Clear')}
          </button>
        </div>
      </div>

      {/* Entity Toggle Pills */}
      <div className="flex flex-wrap items-center gap-1.5 py-3">
        {activeEntities.map((ent) => {
          const isSelected = selectedSymbols.includes(ent.symbol);
          const onRight = rightAxisSymbols.has(ent.symbol);
          const lineColor = resolveChartColor(ent.color, isDark);
          return (
            <button
              key={ent.symbol}
              onClick={() => onToggleSymbol(ent.symbol)}
              onDoubleClick={() => onSelectEntityForAudit(ent)}
              title={`${ent.name} (${ent.subsector}) — Click to toggle line, double-click to inspect DTCC audit`}
              className={`px-2.5 py-1 rounded-full text-[13px] font-mono border transition-all flex items-center gap-1.5 ${
                isSelected
                  ? 'bg-white dark:bg-slate-900/90 text-slate-900 dark:text-white shadow-sm'
                  : 'bg-slate-50 dark:bg-[#070c17] border-slate-300 dark:border-slate-800/80 text-slate-500 hover:text-slate-800 dark:hover:text-slate-300 hover:border-slate-400 dark:hover:border-slate-700'
              }`}
              style={
                isSelected
                  ? {
                      borderColor: lineColor,
                      boxShadow: `0 0 10px ${lineColor}${isDark ? '26' : '22'}`,
                    }
                  : undefined
              }
            >
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{
                  backgroundColor: isSelected ? lineColor : isDark ? '#475569' : '#94a3b8',
                }}
              />
              <span className="font-bold">{ent.symbol}</span>
              <span className="text-[12px] opacity-80">
                {ent.par_spread_bps != null ? `${Math.round(ent.par_spread_bps)}` : 'N/A'}
              </span>
              {onRight && (
                <span className="text-[11px] px-1 rounded bg-rose-100 dark:bg-rose-950 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-800/70">
                  R
                </span>
              )}
              {ent.category === 'benchmark' && (
                <span className="text-[11px] text-slate-500 dark:text-slate-400">IDX</span>
              )}
            </button>
          );
        })}
      </div>

      {/* Main Chart Canvas */}
      <div className="w-full h-[420px] mt-2 bg-white dark:bg-[#070c17] rounded-lg border border-terminal-border p-3">
        {chartData.length > 1 && activeSelectedSymbols.length > 0 ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={chartData}
              margin={{ top: 14, right: hasRightAxis ? 18 : 16, left: 4, bottom: 6 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} vertical={false} />
              <XAxis
                dataKey="date"
                stroke={isDark ? '#475569' : '#94a3b8'}
                tick={{ fontSize: 12, fill: isDark ? '#64748b' : '#475569', fontFamily: 'monospace' }}
                tickLine={false}
                axisLine={{ stroke: isDark ? '#1e293b' : '#cbd5e1' }}
                minTickGap={40}
              />
              <YAxis
                yAxisId="left"
                scale={scaleMode === 'log' ? 'log' : 'auto'}
                domain={scaleMode === 'log' ? ['dataMin', 'dataMax'] : ['auto', 'auto']}
                allowDataOverflow={false}
                stroke={isDark ? '#475569' : '#94a3b8'}
                tick={{ fontSize: 12, fill: isDark ? '#94a3b8' : '#475569', fontFamily: 'monospace' }}
                tickLine={false}
                axisLine={{ stroke: isDark ? '#1e293b' : '#cbd5e1' }}
                tickFormatter={(v) =>
                  scaleMode === 'indexed' ? `${Math.round(v)}` : `${Math.round(v)} bp`
                }
                width={74}
              />
              {hasRightAxis && (
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  domain={['auto', 'auto']}
                  stroke={isDark ? '#fb7185' : '#e11d48'}
                  tick={{ fontSize: 12, fill: isDark ? '#fda4af' : '#be123c', fontFamily: 'monospace' }}
                  tickLine={false}
                  axisLine={{ stroke: isDark ? '#881337' : '#fda4af' }}
                  tickFormatter={(v) => `${Math.round(v)} bp`}
                  width={78}
                />
              )}

              {scaleMode === 'indexed' && (
                <ReferenceLine
                  yAxisId="left"
                  y={100}
                  stroke={isDark ? '#475569' : '#94a3b8'}
                  strokeDasharray="4 4"
                />
              )}

              {scaleMode === 'basis' && (
                <ReferenceLine
                  yAxisId="left"
                  y={0}
                  stroke={isDark ? '#475569' : '#94a3b8'}
                  strokeDasharray="4 4"
                />
              )}

              {annotations
                .filter((a) => chartDateSet.has(a.event_date))
                .map((a) => (
                  <ReferenceLine
                    key={a.id}
                    yAxisId="left"
                    x={a.event_date}
                    stroke={a.color || '#f59e0b'}
                    strokeDasharray="3 3"
                    label={{
                      value: a.label,
                      position: 'insideTopRight',
                      fill: a.color || '#f59e0b',
                      fontSize: 10,
                    }}
                  />
                ))}

              <Tooltip
                cursor={{ stroke: isDark ? '#38bdf8' : '#0284c7', strokeWidth: 1, strokeDasharray: '3 3' }}
                content={({ active, payload, label }) => {
                  if (!active || !payload || payload.length === 0) return null;
                  const sorted = [...payload]
                    .filter((p) => p.value != null)
                    .sort((a, b) => Number(b.value) - Number(a.value));
                  return (
                    <div className="rounded-lg bg-white/95 dark:bg-[#070d1a]/95 border border-sky-400 dark:border-sky-700/70 shadow-xl dark:shadow-2xl p-3 font-mono text-xs min-w-[235px]">
                      <div className="text-[13px] text-slate-600 dark:text-slate-400 pb-1.5 mb-1.5 border-b border-slate-200 dark:border-slate-800 flex justify-between">
                        <span>{label}</span>
                        <span className="text-[12px] text-slate-500">
                          {scaleMode === 'indexed'
                            ? t('指数化 (基期=100)', 'INDEX (BASE=100)')
                            : scaleMode === 'basis'
                            ? t('相对 CDX.NA.IG 基差', 'SPREAD VS CDX.NA.IG')
                            : t('5Y 平价利差', '5Y PAR SPREAD')}
                        </span>
                      </div>
                      <div className="space-y-1">
                        {sorted.map((entry) => {
                          const sym = String(entry.dataKey);
                          const ent = entityMap[sym];
                          const val = Number(entry.value);
                          const isRight = rightAxisSymbols.has(sym);
                          return (
                            <div
                              key={sym}
                              className="flex items-center justify-between gap-4"
                            >
                              <div className="flex items-center gap-1.5">
                                <span
                                  className="w-2 h-2 rounded-full"
                                  style={{ backgroundColor: entry.color }}
                                />
                                <span className="font-bold text-slate-900 dark:text-slate-100">{sym}</span>
                                {isRight && (
                                  <span className="text-[11px] text-rose-600 dark:text-rose-400">(R)</span>
                                )}
                                {ent?.category === 'neocloud' && (
                                  <span className="text-[11px] text-amber-600 dark:text-amber-400/90">NC</span>
                                )}
                              </div>
                              <span className="font-semibold text-slate-900 dark:text-white">
                                {scaleMode === 'indexed'
                                  ? `${val.toFixed(1)}`
                                  : scaleMode === 'basis'
                                  ? `${val >= 0 ? '+' : ''}${val.toFixed(1)} bps`
                                  : `${val.toFixed(1)} bps`}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                }}
              />

              {activeSelectedSymbols.map((sym) => {
                const ent = entityMap[sym];
                if (!ent) return null;
                const isBenchmark = ent.category === 'benchmark';
                const onRight = rightAxisSymbols.has(sym);
                const lineColor = resolveChartColor(ent.color, isDark);
                return (
                  <Line
                    key={sym}
                    yAxisId={onRight ? 'right' : 'left'}
                    type="monotone"
                    dataKey={sym}
                    name={sym}
                    stroke={lineColor}
                    strokeWidth={sym === 'CRWV' || sym === 'ORCL' ? 2.5 : isBenchmark ? 1.5 : 2}
                    strokeDasharray={isBenchmark ? '5 4' : onRight ? '0' : undefined}
                    dot={chartData.length <= 25 ? { r: 2, fill: lineColor, strokeWidth: 0 } : false}
                    activeDot={{ r: 4.5, stroke: isDark ? '#060910' : '#ffffff', strokeWidth: 2, fill: lineColor }}
                    connectNulls={true}
                    isAnimationActive={false}
                  />
                );
              })}
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="w-full h-full flex flex-col items-center justify-center text-center font-mono text-slate-500 gap-2">
            <Info className="w-6 h-6 text-slate-400 dark:text-slate-600" />
            <p className="text-xs">
              {series.length === 0
                ? t(
                    '尚未加载 DTCC CDS 成交数据。请点击上方「同步 DTCC 数据」拉取 SEC SBSDR 与 CFTC 真实公开成交记录。',
                    'No DTCC CDS trade data loaded yet. Click "SYNC DTCC TAPE" above to fetch real SEC SBSDR & CFTC trade prints.'
                  )
                : t(
                    '请在上方至少选择一个活跃发行人标签以绘制其 5Y CDS 利差曲线。',
                    'Select at least one active issuer pill above to plot its 5Y CDS spread trend.'
                  )}
            </p>
          </div>
        )}
      </div>

      {annotations.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
          <span className="text-slate-500">{t('已标注事件:', 'Pinned Events:')}</span>
          {annotations.map((a) => (
            <span
              key={a.id}
              className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-900 border border-terminal-border text-slate-700 dark:text-slate-300"
            >
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: a.color }} />
              <span>{a.event_date}</span>
              <strong>{a.label}</strong>
              <button
                type="button"
                onClick={() => handleDeleteAnnotation(a.id)}
                className="text-slate-400 hover:text-rose-500"
                title={t('删除事件标注', 'Remove event annotation')}
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </span>
          ))}
        </div>
      )}
    </section>
  );
};
