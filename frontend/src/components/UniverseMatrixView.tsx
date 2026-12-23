'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Compass, Info, Route } from 'lucide-react';
import { TickerSkewRecord } from '../types/dashboard';
import { TrajectoryPoint } from '../types/analytics';
import { fetchMatrixTrajectories } from '../lib/analyticsApi';
import { useTheme } from './ThemeProvider';
import { useLanguage } from './LanguageProvider';

interface UniverseMatrixViewProps {
  records: TickerSkewRecord[];
  onSelectTicker: (record: TickerSkewRecord) => void;
  skewLowMax?: number;
  skewHighMin?: number;
  ivLowMax?: number;
  ivHighMin?: number;
  watchlist?: Set<string>;
  valuationDate?: string | null;
  forceMock?: boolean;
}

interface RegimeDef {
  key: string;
  row: 'high' | 'neutral' | 'low';
  col: 'low' | 'balanced' | 'high';
  title: string;
  zhTitle: string;
  accent: string;
  bg: string;
  border: string;
}

const REGIMES: RegimeDef[] = [
  {
    key: 'high_low',
    row: 'high',
    col: 'low',
    title: 'Gamma Squeeze',
    zhTitle: '狂热投机 / 轧空',
    accent: 'text-purple-700 dark:text-purple-400',
    bg: 'bg-purple-50/70 dark:bg-purple-950/20',
    border: 'border-purple-200 dark:border-purple-900/60',
  },
  {
    key: 'high_balanced',
    row: 'high',
    col: 'balanced',
    title: 'Binary Event Shock',
    zhTitle: '事件驱动 / 双向高波',
    accent: 'text-amber-700 dark:text-amber-400',
    bg: 'bg-amber-50/70 dark:bg-amber-950/20',
    border: 'border-amber-200 dark:border-amber-900/60',
  },
  {
    key: 'high_high',
    row: 'high',
    col: 'high',
    title: 'Panic Tail Hedging',
    zhTitle: '恐慌挤兑 / 暴跌防御',
    accent: 'text-rose-700 dark:text-rose-400',
    bg: 'bg-rose-50/70 dark:bg-rose-950/20',
    border: 'border-rose-200 dark:border-rose-900/60',
  },
  {
    key: 'neutral_low',
    row: 'neutral',
    col: 'low',
    title: 'Mild Bullish Tilt',
    zhTitle: '温和乐观 / 偏多',
    accent: 'text-teal-700 dark:text-teal-400',
    bg: 'bg-teal-50/70 dark:bg-teal-950/20',
    border: 'border-teal-200 dark:border-teal-900/60',
  },
  {
    key: 'neutral_balanced',
    row: 'neutral',
    col: 'balanced',
    title: 'Equilibrium Baseline',
    zhTitle: '稳健均衡 / 常态',
    accent: 'text-sky-700 dark:text-sky-400',
    bg: 'bg-sky-50/70 dark:bg-sky-950/20',
    border: 'border-sky-200 dark:border-sky-900/60',
  },
  {
    key: 'neutral_high',
    row: 'neutral',
    col: 'high',
    title: 'Downside Bias',
    zhTitle: '结构性防守 / 警惕',
    accent: 'text-orange-700 dark:text-orange-400',
    bg: 'bg-orange-50/70 dark:bg-orange-950/20',
    border: 'border-orange-200 dark:border-orange-900/60',
  },
  {
    key: 'low_low',
    row: 'low',
    col: 'low',
    title: 'Compressed Vol',
    zhTitle: '极度自满 / 洼地',
    accent: 'text-emerald-700 dark:text-emerald-400',
    bg: 'bg-emerald-50/70 dark:bg-emerald-950/20',
    border: 'border-emerald-200 dark:border-emerald-900/60',
  },
  {
    key: 'low_balanced',
    row: 'low',
    col: 'balanced',
    title: 'Quiet Consolidation',
    zhTitle: '良性低噪 / 蓄势',
    accent: 'text-blue-700 dark:text-blue-400',
    bg: 'bg-blue-50/70 dark:bg-blue-950/20',
    border: 'border-blue-200 dark:border-blue-900/60',
  },
  {
    key: 'low_high',
    row: 'low',
    col: 'high',
    title: 'Silent Tail Hedging',
    zhTitle: '潜伏防守 / 对冲窗口',
    accent: 'text-cyan-700 dark:text-cyan-400',
    bg: 'bg-cyan-50/70 dark:bg-cyan-950/20',
    border: 'border-cyan-200 dark:border-cyan-900/60',
  },
];

export const UniverseMatrixView: React.FC<UniverseMatrixViewProps> = ({
  records,
  onSelectTicker,
  skewLowMax = 25,
  skewHighMin = 80,
  ivLowMax = 30,
  ivHighMin = 60,
  watchlist,
  valuationDate,
  forceMock = false,
}) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';
  const scoreMethod = records[0]?.skew_score_method;
  const [hovered, setHovered] = useState<TickerSkewRecord | null>(null);
  const [selectedRegime, setSelectedRegime] = useState<string | null>(null);
  const [trailDays, setTrailDays] = useState<0 | 5 | 20>(5);
  const [trajectories, setTrajectories] = useState<Record<string, TrajectoryPoint[]>>({});

  useEffect(() => {
    setTrajectories({});
    if (forceMock || trailDays === 0) {
      return;
    }
    const controller = new AbortController();
    fetchMatrixTrajectories(valuationDate || undefined, trailDays, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted && res.skew_score_method === scoreMethod) {
          setTrajectories(res.trajectories || {});
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, [valuationDate, trailDays, forceMock, scoreMethod]);

  const validPoints = useMemo(() => {
    return records.filter(
      (r) => r.status === 'valid' && r.skew_score != null && r.iv_rank != null
    );
  }, [records]);

  const classifyPoint = useCallback((r: TickerSkewRecord): string => {
    const iv = r.iv_rank ?? 50;
    const sk = r.skew_score ?? 50;
    const yKey = iv >= ivHighMin ? 'high' : iv >= ivLowMax ? 'neutral' : 'low';
    const xKey = sk >= skewHighMin ? 'high' : sk > skewLowMax ? 'balanced' : 'low';
    return `${yKey}_${xKey}`;
  }, [ivHighMin, ivLowMax, skewHighMin, skewLowMax]);

  const buckets = useMemo(() => {
    const map: Record<string, TickerSkewRecord[]> = {};
    REGIMES.forEach((reg) => {
      map[reg.key] = [];
    });
    validPoints.forEach((pt) => {
      const k = classifyPoint(pt);
      if (map[k]) map[k].push(pt);
    });
    return map;
  }, [validPoints, classifyPoint]);

  const pointColor = (r: TickerSkewRecord): string => {
    const k = classifyPoint(r);
    if (k === 'high_high') return isDark ? '#fb7185' : '#e11d48';
    if (k === 'high_low') return isDark ? '#c084fc' : '#9333ea';
    if (k === 'low_high') return isDark ? '#22d3ee' : '#0891b2';
    if (k === 'low_low') return isDark ? '#34d399' : '#059669';
    if (k.startsWith('high_')) return isDark ? '#fbbf24' : '#d97706';
    return isDark ? '#38bdf8' : '#0284c7';
  };

  if (validPoints.length === 0) {
    return (
      <div className="py-20 text-center text-slate-500 font-mono text-sm bg-terminal-surface rounded-lg border border-terminal-border">
        <Info className="w-5 h-5 mx-auto mb-2 opacity-60" />
        {t(
          '当前筛选条件下暂无同时具备有效偏度分位与 IV Rank 的标的。',
          'No valid tickers with both Skew Rank and IV Rank match the current filters.'
        )}
      </div>
    );
  }

  const yHighLine = 100 - ivHighMin;
  const yLowLine = 100 - ivLowMax;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 my-4">
      {/* Left: 2D Continuous Scatter Map (6 cols) */}
      <div className="xl:col-span-6 rounded-xl terminal-panel p-5 flex flex-col">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-terminal-border">
          <div className="flex items-center gap-2">
            <Compass className="w-4 h-4 text-sky-600 dark:text-sky-400" />
            <h2 className="text-sm font-mono font-bold uppercase tracking-wider text-slate-900 dark:text-slate-100">
              {t(
                `全池二维状态雷达图 (${validPoints.length} 只标的)`,
                `Universe 2D Regime Radar (${validPoints.length} Tickers)`
              )}
            </h2>
          </div>
          <div className="flex items-center gap-2">
            {!forceMock && (
              <div className="flex items-center p-0.5 rounded bg-slate-100 dark:bg-slate-900 border border-terminal-border font-mono text-[11px]">
                <span className="px-1.5 text-slate-500 flex items-center gap-1">
                  <Route className="w-3 h-3" />
                  {t('轨迹:', 'TRAILS:')}
                </span>
                {([0, 5, 20] as const).map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => setTrailDays(d)}
                    className={`px-2 py-0.5 rounded transition-colors ${
                      trailDays === d
                        ? 'bg-cyan-600 text-white font-bold'
                        : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                    }`}
                  >
                    {d === 0 ? t('关', 'OFF') : `${d}D`}
                  </button>
                ))}
              </div>
            )}
            {selectedRegime && (
              <button
                type="button"
                onClick={() => setSelectedRegime(null)}
                className="text-xs font-mono px-2 py-0.5 rounded bg-sky-100 dark:bg-sky-950 text-sky-700 dark:text-sky-300 border border-sky-300 dark:border-sky-800"
              >
                {t('清除筛选', 'Clear Filter')}
              </button>
            )}
          </div>
        </div>

        <div className="relative w-full aspect-[4/3] bg-slate-50 dark:bg-[#050912] rounded-lg border border-terminal-border overflow-hidden">
          <svg viewBox="-10 -6 118 116" className="w-full h-full select-none">
            {/* Corner Regime Shading */}
            <rect x="0" y="0" width={skewLowMax} height={yHighLine} fill={isDark ? 'rgba(168,85,247,0.09)' : 'rgba(168,85,247,0.10)'} />
            <rect x={skewHighMin} y="0" width={100 - skewHighMin} height={yHighLine} fill={isDark ? 'rgba(244,63,94,0.11)' : 'rgba(244,63,94,0.12)'} />
            <rect x={skewHighMin} y={yLowLine} width={100 - skewHighMin} height={100 - yLowLine} fill={isDark ? 'rgba(6,182,212,0.11)' : 'rgba(6,182,212,0.12)'} />
            <rect x="0" y={yLowLine} width={skewLowMax} height={100 - yLowLine} fill={isDark ? 'rgba(16,185,129,0.09)' : 'rgba(16,185,129,0.10)'} />

            {/* Outer plot frame */}
            <rect x="0" y="0" width="100" height="100" fill="none" stroke={isDark ? '#1e293b' : '#cbd5e1'} strokeWidth="0.6" />

            {/* Threshold Grid Lines */}
            <line x1={skewLowMax} y1="0" x2={skewLowMax} y2="100" stroke={isDark ? '#334155' : '#94a3b8'} strokeDasharray="2 2" strokeWidth="0.5" />
            <line x1={skewHighMin} y1="0" x2={skewHighMin} y2="100" stroke={isDark ? '#334155' : '#94a3b8'} strokeDasharray="2 2" strokeWidth="0.5" />
            <line x1="0" y1={yHighLine} x2="100" y2={yHighLine} stroke={isDark ? '#334155' : '#94a3b8'} strokeDasharray="2 2" strokeWidth="0.5" />
            <line x1="0" y1={yLowLine} x2="100" y2={yLowLine} stroke={isDark ? '#334155' : '#94a3b8'} strokeDasharray="2 2" strokeWidth="0.5" />

            {/* Axis Labels */}
            <text x="50" y="108" textAnchor="middle" fontSize="3.2" fontFamily="monospace" fill={isDark ? '#94a3b8' : '#475569'}>
              {scoreMethod === 'cross_sectional_percentile'
                ? t('全池截面百分位 (0 → 100)', 'Universe Skew Percentile (0 → 100)')
                : t('52周看跌偏度排名 (0 → 100)', '52W Put Skew Rank (0 → 100)')}
            </text>
            <text
              x="-6"
              y="50"
              textAnchor="middle"
              fontSize="3.2"
              fontFamily="monospace"
              fill={isDark ? '#94a3b8' : '#475569'}
              transform="rotate(-90 -6 50)"
            >
              {t('52周 IV Rank (0 → 100)', '52W IV Rank (0 → 100)')}
            </text>

            {/* Axis Tick Values */}
            {[0, skewLowMax, skewHighMin, 100].map((v) => (
              <text key={`x-${v}`} x={v} y="103.8" textAnchor="middle" fontSize="2.7" fontFamily="monospace" fill="#64748b">
                {v}
              </text>
            ))}
            {[0, ivLowMax, ivHighMin, 100].map((v) => (
              <text key={`y-${v}`} x="-1.8" y={100 - v + 1} textAnchor="end" fontSize="2.7" fontFamily="monospace" fill="#64748b">
                {v}
              </text>
            ))}

            {/* Corner Zone Watermarks */}
            <text x="2" y="4.5" fontSize="2.6" fontFamily="monospace" fill={isDark ? '#c084fc' : '#7e22ce'} opacity="0.85">
              {t('狂热轧空', 'GAMMA SQUEEZE')}
            </text>
            <text x="98" y="4.5" textAnchor="end" fontSize="2.6" fontFamily="monospace" fill={isDark ? '#fb7185' : '#be123c'} opacity="0.85">
              {t('恐慌对冲', 'PANIC HEDGE')}
            </text>
            <text x="98" y="98" textAnchor="end" fontSize="2.6" fontFamily="monospace" fill={isDark ? '#22d3ee' : '#0e7490'} opacity="0.85">
              {t('潜伏防守', 'SILENT HEDGE')}
            </text>
            <text x="2" y="98" fontSize="2.6" fontFamily="monospace" fill={isDark ? '#34d399' : '#047857'} opacity="0.85">
              {t('波动压缩', 'COMPRESSED VOL')}
            </text>

            {/* RRG-Style Rotational Trajectory Comet Tails */}
            {trailDays > 0 &&
              validPoints.map((pt) => {
                const trail = trajectories[pt.symbol];
                if (!trail || trail.length < 2) return null;
                const regKey = classifyPoint(pt);
                const isHover = hovered?.symbol === pt.symbol;
                const isStar = watchlist?.has(pt.symbol);
                const showTrail =
                  isHover ||
                  isStar ||
                  pt.regime_shifted ||
                  (selectedRegime !== null && selectedRegime === regKey);
                if (!showTrail) return null;

                const c = pointColor(pt);
                const coords = trail.map((t) => ({
                  x: Math.max(1.5, Math.min(98.5, t.skew_score)),
                  y: 100 - Math.max(1.5, Math.min(98.5, t.iv_rank)),
                }));
                const poly = coords.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
                const startPt = coords[0];
                return (
                  <g key={`trail-${pt.symbol}`} className="pointer-events-none">
                    <polyline
                      fill="none"
                      stroke={c}
                      strokeWidth={isHover ? 1.05 : 0.6}
                      strokeOpacity={isHover ? 0.95 : 0.45}
                      strokeDasharray={isHover ? undefined : '1.4 1'}
                      points={poly}
                    />
                    <circle
                      cx={startPt.x}
                      cy={startPt.y}
                      r={isHover ? 1.15 : 0.75}
                      fill="none"
                      stroke={c}
                      strokeWidth="0.45"
                      strokeOpacity={isHover ? 0.9 : 0.55}
                    />
                  </g>
                );
              })}

            {/* Ticker Points */}
            {validPoints.map((pt) => {
              const x = Math.max(1.5, Math.min(98.5, pt.skew_score!));
              const y = 100 - Math.max(1.5, Math.min(98.5, pt.iv_rank!));
              const regKey = classifyPoint(pt);
              const isDimmed = selectedRegime !== null && selectedRegime !== regKey;
              const isHover = hovered?.symbol === pt.symbol;
              const isStar = watchlist?.has(pt.symbol);
              const c = pointColor(pt);

              return (
                <g
                  key={pt.symbol}
                  className="cursor-pointer"
                  opacity={isDimmed ? 0.18 : 1}
                  onMouseEnter={() => setHovered(pt)}
                  onMouseLeave={() => setHovered(null)}
                  onClick={() => onSelectTicker(pt)}
                >
                  {isStar && (
                    <circle cx={x} cy={y} r="3.2" fill="none" stroke="#f59e0b" strokeWidth="0.6" />
                  )}
                  <circle
                    cx={x}
                    cy={y}
                    r={isHover ? 2.8 : 1.9}
                    fill={c}
                    stroke={isDark ? '#060910' : '#ffffff'}
                    strokeWidth="0.5"
                  />
                  <text
                    x={x > 84 ? x - 2.6 : x + 2.4}
                    y={y < 8 ? y + 3.2 : y + 0.9}
                    textAnchor={x > 84 ? 'end' : 'start'}
                    fontSize={isHover ? '3.4' : '2.6'}
                    fontWeight={isHover || isStar ? 'bold' : 'normal'}
                    fontFamily="monospace"
                    fill={isHover ? (isDark ? '#ffffff' : '#0f172a') : (isDark ? '#cbd5e1' : '#334155')}
                  >
                    {pt.symbol}
                  </text>
                </g>
              );
            })}
          </svg>

          {/* Floating Hovered Ticker Card */}
          {hovered && (
            <div className="absolute top-3 right-3 p-3 rounded-lg bg-white/95 dark:bg-[#070d1a]/95 border border-sky-400 dark:border-sky-600 shadow-lg font-mono text-xs pointer-events-none min-w-[200px]">
              <div className="font-bold text-slate-900 dark:text-white flex justify-between border-b border-slate-200 dark:border-slate-800 pb-1 mb-1.5">
                <span>{hovered.symbol}</span>
                <span className="text-sky-600 dark:text-sky-400">
                  {hovered.underlying_price != null ? `$${hovered.underlying_price.toFixed(2)}` : 'N/A'}
                </span>
              </div>
              <div className="space-y-0.5 text-[12px] text-slate-700 dark:text-slate-300">
                <div className="flex justify-between">
                  <span className="text-slate-500">{scoreMethod === 'cross_sectional_percentile' ? t('截面百分位', 'Universe percentile') : t('偏度排名', 'Skew rank')}</span>
                  <span className="font-bold">{Math.round(hovered.skew_score!)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">{t('原始偏度:', 'Raw Skew:')}</span>
                  <span>
                    {hovered.raw_put_skew_vol_points != null
                      ? `${hovered.raw_put_skew_vol_points >= 0 ? '+' : ''}${hovered.raw_put_skew_vol_points.toFixed(1)} vol`
                      : 'N/A'}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">IV Rank:</span>
                  <span className="font-bold text-amber-600 dark:text-amber-400">
                    {Math.round(hovered.iv_rank!)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">30D ATM IV:</span>
                  <span>{hovered.atm_iv != null ? `${(hovered.atm_iv * 100).toFixed(1)}%` : 'N/A'}</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Right: 3x3 Interactive Regime Buckets (6 cols) */}
      <div className="xl:col-span-6 rounded-xl terminal-panel p-5 flex flex-col">
        <div className="flex items-center justify-between pb-3 mb-3 border-b border-terminal-border">
          <h3 className="text-sm font-mono font-bold uppercase tracking-wider text-slate-900 dark:text-slate-100">
            {t(
              '3×3 状态聚类（点击象限联动筛选 / 点击标的查看审计）',
              '3×3 Regime Clusters (Click Zone to Filter Map / Click Ticker for Audit)'
            )}
          </h3>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 flex-1">
          {REGIMES.map((reg) => {
            const items = buckets[reg.key] || [];
            const isSelected = selectedRegime === reg.key;
            return (
              <div
                key={reg.key}
                onClick={() => setSelectedRegime(isSelected ? null : reg.key)}
                className={`p-3 rounded-lg border cursor-pointer transition-all flex flex-col justify-between min-h-[130px] ${
                  reg.bg
                } ${
                  isSelected
                    ? 'border-sky-500 ring-1 ring-sky-400 shadow-md'
                    : `${reg.border} hover:border-sky-400/70`
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-1">
                    <span className={`font-mono text-xs font-bold leading-tight ${reg.accent}`}>
                      {isZh ? reg.zhTitle : reg.title}
                    </span>
                    <span className="px-1.5 py-0.5 text-[11px] font-mono font-bold rounded bg-white/80 dark:bg-slate-900/80 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-700">
                      {items.length}
                    </span>
                  </div>
                  <div className="text-[11px] font-mono text-slate-500 mt-0.5">
                    {isZh ? reg.title : `${reg.row.toUpperCase()} IV · ${reg.col.toUpperCase()} SKEW`}
                  </div>
                </div>

                <div className="flex flex-wrap gap-1 mt-2.5">
                  {items.length === 0 ? (
                    <span className="text-[11px] font-mono text-slate-400 dark:text-slate-600">—</span>
                  ) : (
                    items.slice(0, 14).map((item) => (
                      <button
                        key={item.symbol}
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectTicker(item);
                        }}
                        className="px-1.5 py-0.5 text-[11px] font-mono font-semibold rounded bg-white/90 dark:bg-[#091122] text-slate-800 dark:text-slate-200 border border-slate-200 dark:border-slate-700 hover:border-sky-500 hover:text-sky-600 dark:hover:text-sky-300 transition-colors"
                      >
                        {item.symbol}
                      </button>
                    ))
                  )}
                  {items.length > 14 && (
                    <span className="text-[11px] font-mono text-slate-500 px-1">
                      +{items.length - 14}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
