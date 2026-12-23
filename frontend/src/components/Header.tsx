import React from 'react';
import Link from 'next/link';
import {
  RefreshCw,
  BookOpen,
  AlertTriangle,
  ShieldCheck,
  Database,
  Download,
  Calendar,
  Compass,
  FlaskConical,
  PlusCircle,
  Sliders,
  Droplets,
  TrendingUp,
  Crosshair,
} from 'lucide-react';
import { ProviderMetadata, PublicConfig, RefreshStatus } from '../types/dashboard';
import { getDashboardExportUrl } from '../lib/api';
import { ThemeToggle } from './ThemeToggle';
import { LanguageToggle } from './LanguageToggle';
import { useLanguage } from './LanguageProvider';
import { APP_BRAND, formatDelayBadge, NAV_LABELS } from '../lib/i18n';

export type DashboardViewMode = 'skew' | 'iv_rank' | 'matrix';

interface HeaderProps {
  provider: ProviderMetadata;
  valuationDate?: string | null;
  latestDate?: string | null;
  availableDates?: string[];
  selectedDate?: string;
  onSelectDate?: (date: string) => void;
  isStale: boolean;
  onRefresh: () => void;
  onOpenMethodology: () => void;
  onOpenAdHoc?: () => void;
  onOpenSettings?: () => void;
  refreshStatus?: RefreshStatus;
  forceMock: boolean;
  onToggleMock: () => void;
  viewMode: DashboardViewMode;
  onViewModeChange: (mode: DashboardViewMode) => void;
  config?: PublicConfig | null;
}

export const Header: React.FC<HeaderProps> = ({
  provider,
  valuationDate,
  latestDate,
  availableDates = [],
  selectedDate = '',
  onSelectDate,
  isStale,
  onRefresh,
  onOpenMethodology,
  onOpenAdHoc,
  onOpenSettings,
  refreshStatus,
  forceMock,
  onToggleMock,
  viewMode,
  onViewModeChange,
  config,
}) => {
  const { locale, t } = useLanguage();
  const nav = NAV_LABELS[locale];
  const brand = APP_BRAND[locale];
  const isRefreshing = refreshStatus?.status === 'running';
  const targetDte = config?.target_dte ?? 30;
  const targetDelta = Math.round(Math.abs(config?.target_put_delta ?? -0.25) * 100);
  const isHistoricalView = Boolean(selectedDate && latestDate && selectedDate !== latestDate && !forceMock);

  const titleText =
    viewMode === 'skew'
      ? t('期权 Put/Call IV 偏度雷达', 'Options Put/Call I.V. Skew Radar')
      : viewMode === 'iv_rank'
      ? t('隐含波动率 IV Rank 雷达', 'IV Rank Radar')
      : t('二维 IV × Skew 矩阵雷达', '2D IV × Skew Matrix Radar');

  const exportUrl = getDashboardExportUrl(
    selectedDate || valuationDate || undefined,
    forceMock
  );

  return (
    <header className="border-b border-terminal-border bg-terminal-bg/90 backdrop-blur sticky top-0 z-30 px-6 py-4 transition-colors duration-200">
      <div className="max-w-[1600px] mx-auto flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        {/* Title and Badges */}
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="inline-flex items-center gap-1.5 text-[10px] font-mono font-bold uppercase tracking-[0.16em] text-sky-700 dark:text-sky-400">
              <span className="w-1.5 h-1.5 rounded-full bg-sky-500 dark:bg-cyan-400" />
              {brand.name}
            </span>
            <span className="text-[10px] font-mono text-slate-400 dark:text-slate-600 hidden sm:inline">/</span>
            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400 hidden sm:inline">
              {brand.tagline}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <h1
              className={`text-xl md:text-2xl font-bold tracking-wider uppercase ${
                viewMode === 'iv_rank'
                  ? 'text-amber-600 dark:text-amber-300 dark:drop-shadow-[0_0_12px_rgba(251,191,36,0.3)]'
                  : viewMode === 'matrix'
                  ? 'text-cyan-700 dark:text-cyan-300'
                  : 'text-slate-900 dark:text-slate-100'
              }`}
            >
              {titleText}
            </h1>
            <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-rose-50 dark:bg-rose-950/80 text-rose-700 dark:text-rose-300 border border-rose-300 dark:border-rose-800/80 flex items-center gap-1.5">
              <AlertTriangle className="w-3 h-3 text-rose-600 dark:text-rose-400" />
              {forceMock ? t('演示数据 · DEMO DATA', 'DEMO DATA') : 'THETADATA FREE EOD · 1-DAY DELAYED'}
            </span>

            {/* Mode Switcher Buttons */}
            <div className="flex flex-wrap items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 ml-0 sm:ml-2">
              <button
                type="button"
                onClick={() => onViewModeChange('skew')}
                className={`px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all ${
                  viewMode === 'skew'
                    ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30 dark:shadow-sky-600/40'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                {nav.skewRadar}
              </button>
              <button
                type="button"
                onClick={() => onViewModeChange('iv_rank')}
                className={`px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all ${
                  viewMode === 'iv_rank'
                    ? 'bg-amber-600 text-white shadow-md shadow-amber-600/30 dark:shadow-amber-600/40'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                {nav.ivRankRadar}
              </button>
              <button
                type="button"
                onClick={() => onViewModeChange('matrix')}
                className={`px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all flex items-center gap-1 ${
                  viewMode === 'matrix'
                    ? 'bg-cyan-600 text-white shadow-md shadow-cyan-600/30 dark:shadow-cyan-600/40'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                <Compass className="w-3.5 h-3.5" />
                {nav.matrix2d}
              </button>
              <Link
                href="/cds"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-rose-700 dark:hover:text-rose-300 hover:bg-rose-100/80 dark:hover:bg-rose-950/40 flex items-center gap-1"
              >
                <ShieldCheck className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />
                {nav.cdsMonitor}
              </Link>
              <Link
                href="/liquidity"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-emerald-700 dark:hover:text-emerald-300 hover:bg-emerald-100/80 dark:hover:bg-emerald-950/40 flex items-center gap-1"
              >
                <Droplets className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                {nav.liquidity}
              </Link>
              <Link
                href="/valuation"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-indigo-700 dark:hover:text-indigo-300 hover:bg-indigo-100/80 dark:hover:bg-indigo-950/40 flex items-center gap-1"
              >
                <TrendingUp className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />
                {nav.valuation}
              </Link>
              <Link
                href="/positioning"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-amber-700 dark:hover:text-amber-300 hover:bg-amber-100/80 dark:hover:bg-amber-950/40 flex items-center gap-1"
              >
                <Crosshair className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
                {nav.positioning}
              </Link>
              <Link
                href="/analytics"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-purple-700 dark:hover:text-purple-300 hover:bg-purple-100/80 dark:hover:bg-purple-950/40 flex items-center gap-1"
              >
                <FlaskConical className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />
                {nav.quantLab}
              </Link>
            </div>
          </div>

          {/* Quantitative Specs Sub-bar */}
          <div className="flex flex-wrap items-center gap-2 md:gap-3 mt-2 text-xs font-mono text-slate-600 dark:text-slate-400">
            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('数据源:', 'DATA:')}</span>
              <span className="text-sky-700 dark:text-sky-400 font-medium">
                {forceMock
                  ? t('模拟报价', 'SYNTHETIC QUOTES')
                  : `${provider.name.toUpperCase()} ${provider.plan.toUpperCase()} ${provider.feed}`}
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{forceMock ? t('计算基准:', 'MODE:') : t('延迟:', 'DELAY:')}</span>
              <span className="text-amber-700 dark:text-amber-400 font-medium">
                {forceMock ? t('内存演示', 'IN MEMORY') : formatDelayBadge(provider.delay, forceMock, locale)}
              </span>
            </div>

            {/* Time-Travel Valuation Date Picker */}
            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <Calendar className="w-3.5 h-3.5 text-slate-500" />
              <span className="text-slate-500">{t('估值日:', 'VALUATION:')}</span>
              {!forceMock && availableDates.length > 1 && onSelectDate ? (
                <select
                  aria-label={t('选择历史估值日', 'Select historical valuation date')}
                  value={selectedDate || valuationDate || ''}
                  onChange={(e) => onSelectDate(e.target.value)}
                  className="bg-transparent text-slate-900 dark:text-slate-200 font-medium focus:outline-none cursor-pointer"
                >
                  {availableDates.map((d) => (
                    <option key={d} value={d} className="bg-white dark:bg-[#090e1a] text-slate-900 dark:text-slate-200">
                      {d}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="text-slate-900 dark:text-slate-200 font-medium">
                  {valuationDate || 'N/A'}
                </span>
              )}
              {isHistoricalView && onSelectDate && latestDate && (
                <button
                  type="button"
                  onClick={() => onSelectDate('')}
                  className="text-[11px] px-1.5 py-0.5 rounded bg-sky-100 dark:bg-sky-900/50 text-sky-700 dark:text-sky-300 border border-sky-300 dark:border-sky-700 hover:bg-sky-200 dark:hover:bg-sky-800"
                  title={t(`返回最新日期 (${latestDate})`, `Return to latest date (${latestDate})`)}
                >
                  {t('历史回溯 · 返回最新', 'HISTORICAL · LATEST')}
                </button>
              )}
              {isStale && !isHistoricalView && (
                <span className="text-[11px] px-1 bg-amber-100 dark:bg-amber-500/20 text-amber-800 dark:text-amber-300 rounded border border-amber-300 dark:border-amber-500/40">
                  {t('陈旧', 'STALE')}
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('目标期限:', 'TARGET:')}</span>
              <span className="text-emerald-700 dark:text-emerald-400 font-medium">
                {targetDte} DTE / {targetDelta}Δ
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('定价模型:', 'PRICING:')}</span>
              <span className="text-sky-700 dark:text-sky-300 font-medium">
                {t('本地 BSM 推算 IV / Δ', 'LOCAL BSM IV / Δ')}
              </span>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2 w-full md:w-auto md:max-w-[520px] justify-end">
          <LanguageToggle />
          <ThemeToggle />

          {onOpenAdHoc && (
            <button
              type="button"
              onClick={onOpenAdHoc}
              className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-sky-500/60 text-slate-700 dark:text-slate-300 hover:text-sky-700 dark:hover:text-sky-300 transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
              title={t('即时分析任意美股或 ETF 标的', 'Analyze any US equity or ETF ticker on-demand')}
            >
              <PlusCircle className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
              {t('自定义标的', 'TICKER')}
            </button>
          )}

          {onOpenSettings && (
            <button
              type="button"
              onClick={onOpenSettings}
              className="p-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-amber-500/60 text-slate-700 dark:text-slate-300 hover:text-amber-700 dark:hover:text-amber-300 transition-colors flex items-center shadow-sm dark:shadow-none"
              title={t('终端阈值、推送通知与每日简报设置', 'Terminal Thresholds, Notifications & Daily Brief')}
              aria-label={t('打开设置', 'Open Settings')}
            >
              <Sliders className="w-3.5 h-3.5" />
            </button>
          )}

          <a
            href={exportUrl}
            download
            className="px-3 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-emerald-500/60 text-slate-700 dark:text-slate-300 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
            title={t('导出当前估值快照为 CSV', 'Export current valuation snapshot to CSV')}
          >
            <Download className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
            CSV
          </a>

          <button
            type="button"
            data-uqt-demo
            onClick={onToggleMock}
            disabled={config?.provider?.plan === 'Demo'}
            className={`px-3 py-1.5 text-xs font-mono rounded border transition-colors flex items-center gap-1.5 ${
              forceMock
                ? 'bg-amber-100 dark:bg-amber-500/20 border-amber-400 dark:border-amber-500/50 text-amber-800 dark:text-amber-300'
                : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 shadow-sm dark:shadow-none'
            }`}
            title={t('在真实 ThetaData 数据库与内存演示数据间切换', 'Switch between saved EOD quotes and in-memory demo data')}
          >
            <Database className="w-3.5 h-3.5" />
            {forceMock ? t('演示: 开', 'MOCK: ON') : t('演示: 关', 'MOCK: OFF')}
          </button>

          <button
            type="button"
            onClick={onOpenMethodology}
            className="px-3 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-sky-500/60 text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
          >
            <BookOpen className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
            {t('方法论', 'METHODOLOGY')}
          </button>

          <button
            type="button"
            onClick={onRefresh}
            disabled={isRefreshing}
            className={`px-4 py-1.5 text-xs font-mono rounded font-medium transition-all flex items-center gap-2 ${
              isRefreshing
                ? 'bg-sky-100 dark:bg-sky-950 text-sky-700 dark:text-sky-400 border border-sky-300 dark:border-sky-800 cursor-not-allowed'
                : 'bg-sky-600 hover:bg-sky-500 text-white shadow-md shadow-sky-600/20 dark:shadow-lg dark:shadow-sky-900/30'
            }`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
            {isRefreshing ? t('刷新中...', 'REFRESHING...') : forceMock ? t('刷新演示', 'REFRESH DEMO') : t('刷新 EOD', 'REFRESH EOD')}
          </button>
        </div>
      </div>
    </header>
  );
};
