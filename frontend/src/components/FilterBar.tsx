'use client';

import React, { useState } from 'react';
import {
  Search,
  ArrowUpDown,
  Star,
  Filter,
  Plus,
  Trash2,
  RotateCcw,
} from 'lucide-react';
import { ScreenerFilters } from '../types/analytics';
import { useLanguage } from './LanguageProvider';

export interface SectorOption {
  id: string;
  label: string;
  count: number;
}

export interface WatchlistGroup {
  id: string;
  name: string;
  symbols: string[];
}

export const EMPTY_SCREENER: ScreenerFilters = {
  preset: 'none',
  skewMin: '',
  skewMax: '',
  ivMin: '',
  ivMax: '',
  vrpMin: '',
  vrpMax: '',
  termMin: '',
  termMax: '',
  excludeEarningsDays: '',
  regimeShiftOnly: false,
  cdsOnly: false,
};

const SCREENER_PRESETS: {
  id: string;
  labelZh: string;
  labelEn: string;
  descZh: string;
  descEn: string;
  patch: Partial<ScreenerFilters>;
}[] = [
  {
    id: 'silent_hedge',
    labelZh: '尾部对冲黄金窗口',
    labelEn: 'Silent Tail Hedge',
    descZh: 'IV Rank < 30 且 偏度分位 ≥ 80',
    descEn: 'IV Rank < 30 & Skew Rank ≥ 80',
    patch: { ivMax: '30', skewMin: '80' },
  },
  {
    id: 'sell_vol',
    labelZh: '高胜率卖波',
    labelEn: 'Rich VRP Vol Sell',
    descZh: 'IV Rank ≥ 70 且 VRP ≥ +5v 且 期限斜率 ≤ 0',
    descEn: 'IV Rank ≥ 70 & VRP ≥ +5v & Term ≤ 0',
    patch: { ivMin: '70', vrpMin: '5', termMax: '0' },
  },
  {
    id: 'event_bwd',
    labelZh: '事件倒挂',
    labelEn: 'Event Backwardation',
    descZh: '期限斜率 (30D-90D) ≥ +4v',
    descEn: 'Term Slope (30D-90D) ≥ +4v',
    patch: { termMin: '4' },
  },
  {
    id: 'regime_shift',
    labelZh: '象限跃迁 (1D)',
    labelEn: 'Regime Shift (1D)',
    descZh: '3×3 象限较昨日发生切换',
    descEn: '3×3 Quadrant shifted vs yesterday',
    patch: { regimeShiftOnly: true },
  },
  {
    id: 'gamma_squeeze',
    labelZh: '狂热轧空',
    labelEn: 'Gamma Squeeze',
    descZh: 'IV Rank ≥ 60 且 偏度分位 ≤ 25',
    descEn: 'IV Rank ≥ 60 & Skew Rank ≤ 25',
    patch: { ivMin: '60', skewMax: '25' },
  },
  {
    id: 'cds_overlap',
    labelZh: '股债联动标的',
    labelEn: 'Active 5Y CDS Overlap',
    descZh: '同时存在活跃 5Y CDS 市场报价',
    descEn: 'Has active 5Y CDS overlap',
    patch: { cdsOnly: true },
  },
];

interface FilterBarProps {
  search: string;
  onSearchChange: (value: string) => void;
  activeFilter: string;
  onFilterChange: (filter: string) => void;
  sortBy: string;
  onSortChange: (sort: string) => void;
  counts: {
    all: number;
    high: number;
    balanced: number;
    low: number;
    unavailable: number;
  };
  viewMode?: 'skew' | 'iv_rank' | 'matrix';
  sectors?: SectorOption[];
  activeSector?: string;
  onSectorChange?: (sector: string) => void;
  watchlistCount?: number;
  watchlistGroups?: WatchlistGroup[];
  activeWatchlistGroupId?: string;
  onSelectWatchlistGroup?: (id: string) => void;
  onCreateWatchlistGroup?: (name: string) => void;
  onDeleteWatchlistGroup?: (id: string) => void;
  screener?: ScreenerFilters;
  onScreenerChange?: (next: ScreenerFilters) => void;
}

export const FilterBar: React.FC<FilterBarProps> = ({
  search,
  onSearchChange,
  activeFilter,
  onFilterChange,
  sortBy,
  onSortChange,
  counts,
  viewMode = 'skew',
  sectors = [],
  activeSector = 'all',
  onSectorChange,
  watchlistCount = 0,
  watchlistGroups = [],
  activeWatchlistGroupId = 'default',
  onSelectWatchlistGroup,
  onCreateWatchlistGroup,
  onDeleteWatchlistGroup,
  screener = EMPTY_SCREENER,
  onScreenerChange,
}) => {
  const { t } = useLanguage();
  const isIvRank = viewMode === 'iv_rank';
  const [showScreener, setShowScreener] = useState(false);
  const [addingGroup, setAddingGroup] = useState(false);
  const [newGroupName, setNewGroupName] = useState('');

  const hasActiveScreener = Boolean(
    screener.preset !== 'none' ||
      screener.skewMin ||
      screener.skewMax ||
      screener.ivMin ||
      screener.ivMax ||
      screener.vrpMin ||
      screener.vrpMax ||
      screener.termMin ||
      screener.termMax ||
      screener.excludeEarningsDays ||
      screener.regimeShiftOnly ||
      screener.cdsOnly
  );

  const applyPreset = (presetId: string, patch: Partial<ScreenerFilters>) => {
    if (!onScreenerChange) return;
    if (screener.preset === presetId) {
      onScreenerChange({ ...EMPTY_SCREENER });
    } else {
      onScreenerChange({ ...EMPTY_SCREENER, ...patch, preset: presetId });
    }
  };

  return (
    <div className="flex flex-col gap-3 mb-6 bg-terminal-surface p-3 rounded-lg border border-terminal-border shadow-sm dark:shadow-none">
      {/* Row 1: Search, Classification Filters, Screener Toggle, Sort */}
      <div className="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-3">
        <div className="relative w-full lg:w-60">
          <Search className="w-4 h-4 text-slate-400 dark:text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={t('搜索股票代码 (如 NVDA, ORCL)...', 'Search ticker (e.g. NVDA, ORCL)...')}
            className="w-full bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded pl-9 pr-3 py-1.5 text-xs font-mono text-slate-900 dark:text-slate-200 placeholder-slate-400 dark:placeholder-slate-600 focus:outline-none focus:border-sky-500"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1.5 w-full lg:w-auto">
          <button
            type="button"
            onClick={() => onFilterChange('all')}
            className={`px-3 py-1 text-xs font-mono rounded transition-colors ${
              activeFilter === 'all'
                ? (isIvRank ? 'bg-amber-600' : 'bg-sky-600') + ' text-white font-semibold shadow'
                : 'bg-slate-50 dark:bg-[#070b14] text-slate-600 dark:text-slate-400 border border-terminal-border hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            {t('全部', 'ALL')} ({counts.all})
          </button>

          <button
            type="button"
            onClick={() => onFilterChange('high')}
            className={`px-3 py-1 text-xs font-mono rounded transition-colors ${
              activeFilter === 'high'
                ? 'bg-rose-600 text-white font-semibold shadow'
                : 'bg-slate-50 dark:bg-[#070b14] text-rose-700 dark:text-rose-400 border border-terminal-border hover:bg-rose-50 dark:hover:bg-rose-950/40'
            }`}
          >
            {isIvRank ? t('高波动', 'HIGH VOL') : t('高偏度', 'HIGH')} ({counts.high})
          </button>

          <button
            type="button"
            onClick={() => onFilterChange(isIvRank ? 'neutral' : 'balanced')}
            className={`px-3 py-1 text-xs font-mono rounded transition-colors ${
              activeFilter === (isIvRank ? 'neutral' : 'balanced')
                ? (isIvRank ? 'bg-amber-500' : 'bg-sky-500') + ' text-white font-semibold shadow'
                : (isIvRank
                    ? 'text-amber-700 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-950/40'
                    : 'text-sky-700 dark:text-sky-400 hover:bg-sky-50 dark:hover:bg-sky-950/40') +
                  ' bg-slate-50 dark:bg-[#070b14] border border-terminal-border'
            }`}
          >
            {isIvRank ? t('中性', 'NEUTRAL') : t('平衡', 'BALANCED')} ({counts.balanced})
          </button>

          <button
            type="button"
            onClick={() => onFilterChange('low')}
            className={`px-3 py-1 text-xs font-mono rounded transition-colors ${
              activeFilter === 'low'
                ? (isIvRank ? 'bg-cyan-600' : 'bg-emerald-600') + ' text-white font-semibold shadow'
                : (isIvRank
                    ? 'text-cyan-700 dark:text-cyan-400 hover:bg-cyan-50 dark:hover:bg-cyan-950/40'
                    : 'text-emerald-700 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-950/40') +
                  ' bg-slate-50 dark:bg-[#070b14] border border-terminal-border'
            }`}
          >
            {isIvRank ? t('低波动', 'LOW VOL') : t('低偏度', 'LOW')} ({counts.low})
          </button>

          <button
            type="button"
            onClick={() => onFilterChange('unavailable')}
            className={`px-3 py-1 text-xs font-mono rounded transition-colors ${
              activeFilter === 'unavailable'
                ? 'bg-slate-600 text-white font-semibold shadow'
                : 'bg-slate-50 dark:bg-[#070b14] text-slate-600 dark:text-slate-400 border border-terminal-border hover:bg-slate-100 dark:hover:bg-slate-800/40'
            }`}
          >
            N/A ({counts.unavailable})
          </button>

          {onScreenerChange && (
            <button
              type="button"
              onClick={() => setShowScreener((p) => !p)}
              className={`px-2.5 py-1 text-xs font-mono rounded border transition-colors flex items-center gap-1 ${
                showScreener || hasActiveScreener
                  ? 'bg-purple-600 text-white border-purple-500 font-semibold shadow'
                  : 'bg-slate-50 dark:bg-[#070b14] text-purple-700 dark:text-purple-400 border-terminal-border hover:border-purple-500/60'
              }`}
            >
              <Filter className="w-3 h-3" />
              {t('条件筛选器', 'SCREENER')}{hasActiveScreener ? ' ●' : ''}
            </button>
          )}
        </div>

        <div className="flex items-center gap-2 w-full lg:w-auto justify-end">
          <ArrowUpDown className="w-3.5 h-3.5 text-slate-500" />
          <span className="text-xs text-slate-500 font-mono">{t('排序:', 'SORT:')}</span>
          <select
            value={sortBy}
            onChange={(e) => onSortChange(e.target.value)}
            className="bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded px-2.5 py-1 text-xs font-mono text-slate-900 dark:text-slate-200 focus:outline-none focus:border-sky-500 cursor-pointer"
          >
            {isIvRank ? (
              <>
                <option value="iv_rank_desc">{t('IV Rank ↓ (高波动优先)', 'IV Rank ↓ (High Vol First)')}</option>
                <option value="iv_rank_asc">{t('IV Rank ↑ (低波动优先)', 'IV Rank ↑ (Low Vol First)')}</option>
                <option value="iv_chg1d_desc">{t('单日 IV Rank 变动 ↓', '1D IV Rank Δ ↓')}</option>
                <option value="vrp_desc">{t('波动率溢价 VRP (IV30−HV20) ↓', 'VRP (IV30−HV20) ↓')}</option>
                <option value="atm_iv_desc">ATM IV % ↓</option>
                <option value="atm_iv_asc">ATM IV % ↑</option>
                <option value="term_desc">{t('期限斜率 (30D-90D) ↓', 'Term Slope (30D-90D) ↓')}</option>
                <option value="implied_move_desc">{t('30D 隐含波动幅度 ↓', '30D Implied Move ↓')}</option>
                <option value="ticker_asc">{t('代码 A-Z', 'Ticker A-Z')}</option>
              </>
            ) : (
              <>
                <option value="score_desc">{t('偏度分位 ↓ (默认)', 'Skew Rank ↓ (Default)')}</option>
                <option value="score_asc">{t('偏度分位 ↑', 'Skew Rank ↑')}</option>
                <option value="skew_chg1d_desc">{t('1日偏度变动 ↓', '1D Skew Δ ↓')}</option>
                <option value="skew_chg5d_desc">{t('5日偏度变动 ↓', '5D Skew Δ ↓')}</option>
                <option value="raw_desc">{t('原始偏度 (vol) ↓', 'Raw Skew (vol) ↓')}</option>
                <option value="raw_asc">{t('原始偏度 (vol) ↑', 'Raw Skew (vol) ↑')}</option>
                <option value="norm_skew_desc">{t('标准化偏度 ↓', 'Normalized Skew ↓')}</option>
                <option value="butterfly_desc">{t('25Δ 蝶式曲率 ↓', '25Δ Butterfly (Curvature) ↓')}</option>
                <option value="vrp_desc">{t('波动率溢价 VRP (IV30−HV20) ↓', 'VRP (IV30−HV20) ↓')}</option>
                <option value="term_desc">{t('期限斜率 (30D-90D) ↓', 'Term Slope (30D-90D) ↓')}</option>
                <option value="ticker_asc">{t('代码 A-Z', 'Ticker A-Z')}</option>
              </>
            )}
          </select>
        </div>
      </div>

      {/* Row 2: Sector / Theme & Multi-Group Watchlist Pills */}
      {onSectorChange && (
        <div className="flex flex-wrap items-center gap-1.5 pt-2.5 border-t border-slate-200/80 dark:border-slate-800/70">
          <span className="text-[11px] font-mono uppercase tracking-wider text-slate-500 mr-1">
            {t('板块:', 'SECTORS:')}
          </span>
          <button
            type="button"
            onClick={() => onSectorChange('all')}
            className={`px-2.5 py-0.5 rounded-full text-[12px] font-mono border transition-colors ${
              activeSector === 'all'
                ? 'bg-sky-100 dark:bg-sky-500/20 border-sky-500 text-sky-800 dark:text-sky-200 font-semibold'
                : 'bg-slate-50 dark:bg-[#070b14] border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            {t('全部板块', 'All Sectors')}
          </button>

          {/* Watchlist Pill + Group Selector */}
          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              onClick={() => onSectorChange('watchlist')}
              className={`px-2.5 py-0.5 rounded-full text-[12px] font-mono border transition-colors flex items-center gap-1 ${
                activeSector === 'watchlist'
                  ? 'bg-amber-100 dark:bg-amber-500/20 border-amber-500 text-amber-800 dark:text-amber-200 font-semibold'
                  : 'bg-slate-50 dark:bg-[#070b14] border-terminal-border text-amber-700 dark:text-amber-400 hover:border-amber-400'
              }`}
            >
              <Star className="w-3 h-3 fill-current" />
              {t('自选股', 'Watchlist')} ({watchlistCount})
            </button>

            {watchlistGroups.length > 0 && onSelectWatchlistGroup && (
              <select
                aria-label={t('选择自选分组', 'Select watchlist group')}
                value={activeWatchlistGroupId}
                onChange={(e) => {
                  onSelectWatchlistGroup(e.target.value);
                  onSectorChange('watchlist');
                }}
                className="bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded-full px-2 py-0.5 text-[11px] font-mono text-amber-700 dark:text-amber-300 focus:outline-none focus:border-amber-500"
              >
                {watchlistGroups.map((g) => (
                  <option key={g.id} value={g.id} className="bg-white dark:bg-[#090e1a]">
                    {g.id === 'default' && g.name === 'Default' ? t('默认分组', 'Default') : g.name} ({g.symbols.length})
                  </option>
                ))}
              </select>
            )}

            {onCreateWatchlistGroup &&
              (addingGroup ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (newGroupName.trim()) {
                      onCreateWatchlistGroup(newGroupName.trim());
                      setNewGroupName('');
                      setAddingGroup(false);
                    }
                  }}
                  className="inline-flex items-center gap-1"
                >
                  <input
                    type="text"
                    value={newGroupName}
                    onChange={(e) => setNewGroupName(e.target.value)}
                    placeholder={t('分组名称...', 'Group name...')}
                    autoFocus
                    className="w-24 px-2 py-0.5 rounded bg-white dark:bg-[#070b14] border border-amber-500 text-[11px] font-mono text-slate-900 dark:text-white"
                  />
                  <button
                    type="submit"
                    className="px-1.5 py-0.5 rounded bg-amber-600 text-white text-[10px] font-mono"
                  >
                    {t('确定', 'OK')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setAddingGroup(false)}
                    className="px-1 py-0.5 text-[10px] text-slate-500"
                  >
                    ×
                  </button>
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => setAddingGroup(true)}
                  title={t('新建自选分组', 'Create a new Watchlist group')}
                  className="p-0.5 rounded-full border border-terminal-border text-slate-500 hover:text-amber-600 dark:hover:text-amber-300 hover:border-amber-500"
                >
                  <Plus className="w-3 h-3" />
                </button>
              ))}

            {onDeleteWatchlistGroup && activeWatchlistGroupId !== 'default' && (
              <button
                type="button"
                onClick={() => onDeleteWatchlistGroup(activeWatchlistGroupId)}
                title={t('删除当前自定义分组', 'Delete current custom watchlist group')}
                className="p-0.5 rounded-full border border-terminal-border text-slate-400 hover:text-rose-500 hover:border-rose-500"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            )}
          </div>

          {sectors.map((sec) => (
            <button
              key={sec.id}
              type="button"
              onClick={() => onSectorChange(sec.id)}
              className={`px-2.5 py-0.5 rounded-full text-[12px] font-mono border transition-colors ${
                activeSector === sec.id
                  ? 'bg-sky-100 dark:bg-sky-500/20 border-sky-500 text-sky-800 dark:text-sky-200 font-semibold'
                  : 'bg-slate-50 dark:bg-[#070b14] border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
              }`}
            >
              {sec.label} ({sec.count})
            </button>
          ))}
        </div>
      )}

      {/* Row 3: Multi-Factor Quantitative Screener & Strategy Presets */}
      {onScreenerChange && (showScreener || hasActiveScreener) && (
        <div className="pt-2.5 border-t border-slate-200/80 dark:border-slate-800/70 space-y-2.5 font-mono text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] uppercase tracking-wider text-purple-600 dark:text-purple-400 font-bold mr-1">
              {t('策略扫描:', 'STRATEGY SCANS:')}
            </span>
            {SCREENER_PRESETS.map((p) => {
              const active = screener.preset === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  title={t(p.descZh, p.descEn)}
                  onClick={() => applyPreset(p.id, p.patch)}
                  className={`px-2.5 py-1 rounded text-[11px] border transition-colors ${
                    active
                      ? 'bg-purple-600 text-white border-purple-500 font-semibold shadow-sm'
                      : 'bg-slate-50 dark:bg-[#070b14] border-terminal-border text-slate-700 dark:text-slate-300 hover:border-purple-500/60'
                  }`}
                >
                  {t(p.labelZh, p.labelEn)}
                </button>
              );
            })}
            {hasActiveScreener && (
              <button
                type="button"
                onClick={() => onScreenerChange({ ...EMPTY_SCREENER })}
                className="ml-auto px-2 py-1 rounded text-[11px] bg-rose-50 dark:bg-rose-950/40 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-800 flex items-center gap-1"
              >
                <RotateCcw className="w-3 h-3" />
                {t('重置筛选', 'Reset Scan')}
              </button>
            )}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2 text-[11px]">
            <div className="flex items-center gap-1 bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded px-2 py-1">
              <span className="text-slate-500 shrink-0">{t('偏度:', 'Skew:')}</span>
              <input
                type="number"
                placeholder={t('最小', 'Min')}
                value={screener.skewMin}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', skewMin: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
              <span className="text-slate-400">-</span>
              <input
                type="number"
                placeholder={t('最大', 'Max')}
                value={screener.skewMax}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', skewMax: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-1 bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded px-2 py-1">
              <span className="text-slate-500 shrink-0">IVR:</span>
              <input
                type="number"
                placeholder={t('最小', 'Min')}
                value={screener.ivMin}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', ivMin: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
              <span className="text-slate-400">-</span>
              <input
                type="number"
                placeholder={t('最大', 'Max')}
                value={screener.ivMax}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', ivMax: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-1 bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded px-2 py-1">
              <span className="text-slate-500 shrink-0">VRP:</span>
              <input
                type="number"
                placeholder={t('最小', 'Min')}
                value={screener.vrpMin}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', vrpMin: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
              <span className="text-slate-400">-</span>
              <input
                type="number"
                placeholder={t('最大', 'Max')}
                value={screener.vrpMax}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', vrpMax: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-1 bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded px-2 py-1">
              <span className="text-slate-500 shrink-0">{t('期限:', 'Term:')}</span>
              <input
                type="number"
                placeholder={t('最小', 'Min')}
                value={screener.termMin}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', termMin: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
              <span className="text-slate-400">-</span>
              <input
                type="number"
                placeholder={t('最大', 'Max')}
                value={screener.termMax}
                onChange={(e) => onScreenerChange({ ...screener, preset: 'custom', termMax: e.target.value })}
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
            </div>

            <label className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border cursor-pointer text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={screener.regimeShiftOnly}
                onChange={(e) =>
                  onScreenerChange({ ...screener, preset: 'custom', regimeShiftOnly: e.target.checked })
                }
              />
              <span>{t('仅看象限跃迁', 'Regime Shift')}</span>
            </label>

            <label className="flex items-center gap-1.5 px-2 py-1 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border cursor-pointer text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={screener.cdsOnly}
                onChange={(e) =>
                  onScreenerChange({ ...screener, preset: 'custom', cdsOnly: e.target.checked })
                }
              />
              <span>{t('含 5Y CDS 标的', 'Has 5Y CDS')}</span>
            </label>

            <div className="flex items-center gap-1 bg-slate-50 dark:bg-[#070b14] border border-terminal-border rounded px-2 py-1 sm:col-span-2">
              <span className="text-slate-500 shrink-0">{t('排除近 N 日财报:', 'Exclude Earnings ≤')}</span>
              <input
                type="number"
                min={0}
                max={90}
                placeholder={t('天 (如 14)', 'days (e.g. 14)')}
                value={screener.excludeEarningsDays || ''}
                onChange={(e) =>
                  onScreenerChange({ ...screener, preset: 'custom', excludeEarningsDays: e.target.value })
                }
                className="w-full bg-transparent text-slate-900 dark:text-white focus:outline-none"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
