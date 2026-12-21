'use client';

import React from 'react';
import Link from 'next/link';
import {
  RefreshCw,
  BookOpen,
  BarChart3,
  ShieldCheck,
  FlaskConical,
  Droplets,
  Download,
  TrendingUp,
  Crosshair,
  Radio,
  Zap,
  AlertTriangle,
} from 'lucide-react';
import {
  CftcReportMode,
  PositioningMetadata,
  PositioningRefreshStatus,
} from '../../types/positioning';
import { getPositioningExportUrl } from '../../lib/positioningApi';
import { ThemeToggle } from '../ThemeToggle';
import { LanguageToggle } from '../LanguageToggle';
import { useLanguage } from '../LanguageProvider';
import { APP_BRAND, NAV_LABELS, formatSyncTimestamp } from '../../lib/i18n';

interface PositioningHeaderProps {
  metadata?: PositioningMetadata;
  lastSyncedAt?: string | null;
  lookbackDays: number;
  onLookbackChange: (days: number) => void;
  reportMode: CftcReportMode;
  onReportModeChange: (mode: CftcReportMode) => void;
  onQuickCtaSync: () => void;
  onFullSync: () => void;
  onOpenMethodology: () => void;
  refreshStatus: PositioningRefreshStatus;
}

export const PositioningHeader: React.FC<PositioningHeaderProps> = ({
  metadata,
  lastSyncedAt,
  lookbackDays,
  onLookbackChange,
  reportMode,
  onReportModeChange,
  onQuickCtaSync,
  onFullSync,
  onOpenMethodology,
  refreshStatus,
}) => {
  const { locale, t } = useLanguage();
  const nav = NAV_LABELS[locale];
  const brand = APP_BRAND[locale];
  const isSyncing = refreshStatus.status === 'running';
  const exportUrl = getPositioningExportUrl('all', reportMode, lookbackDays);

  return (
    <header className="border-b border-terminal-border bg-terminal-bg/90 backdrop-blur sticky top-0 z-30 px-6 py-4 transition-colors duration-200">
      <div className="max-w-[1600px] mx-auto flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
        {/* Title & Navigation */}
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="inline-flex items-center gap-1.5 text-[10px] font-mono font-bold uppercase tracking-[0.16em] text-sky-700 dark:text-sky-400">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500 dark:bg-amber-400" />
              {brand.name}
            </span>
            <span className="text-[10px] font-mono text-slate-400 dark:text-slate-600 hidden sm:inline">/</span>
            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400 hidden sm:inline">
              {brand.tagline}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl md:text-2xl font-bold tracking-wider uppercase text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Crosshair className="w-6 h-6 text-amber-600 dark:text-amber-400" />
              {t('CTA 实时仓位与 CFTC 杠杆基金监控', 'CTA Live & Leveraged Funds Positioning')}
            </h1>

            <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-amber-50 dark:bg-amber-950/80 text-amber-700 dark:text-amber-300 border border-amber-300 dark:border-amber-800/80 flex items-center gap-1.5">
              <Radio className="w-3 h-3 text-amber-600 dark:text-amber-400" />
              {t('CFTC 官方周报 · 期货实时 CTA 模型', 'CFTC OFFICIAL · LIVE FUTURES CTA MODEL')}
            </span>

            {/* Navigation Switcher */}
            <div className="flex flex-wrap items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 ml-0 sm:ml-2">
              <Link
                href="/"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-sky-700 dark:hover:text-sky-300 hover:bg-sky-100/80 dark:hover:bg-sky-950/40 flex items-center gap-1.5"
              >
                <BarChart3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                {nav.optionsSkew}
              </Link>
              <Link
                href="/cds"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-rose-700 dark:hover:text-rose-300 hover:bg-rose-100/80 dark:hover:bg-rose-950/40 flex items-center gap-1.5"
              >
                <ShieldCheck className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />
                {nav.cdsMonitor}
              </Link>
              <Link
                href="/liquidity"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-emerald-700 dark:hover:text-emerald-300 hover:bg-emerald-100/80 dark:hover:bg-emerald-950/40 flex items-center gap-1.5"
              >
                <Droplets className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                {nav.liquidity}
              </Link>
              <Link
                href="/valuation"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-indigo-700 dark:hover:text-indigo-300 hover:bg-indigo-100/80 dark:hover:bg-indigo-950/40 flex items-center gap-1.5"
              >
                <TrendingUp className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />
                {nav.valuation}
              </Link>
              <span className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider bg-amber-600 text-white shadow-md shadow-amber-600/30 dark:shadow-amber-600/40 flex items-center gap-1.5">
                <Crosshair className="w-3.5 h-3.5" />
                {nav.positioning}
              </span>
              <Link
                href="/analytics"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-purple-700 dark:hover:text-purple-300 hover:bg-purple-100/80 dark:hover:bg-purple-950/40 flex items-center gap-1.5"
              >
                <FlaskConical className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />
                {nav.quantLab}
              </Link>
            </div>
          </div>

          {/* Provenance Sub-Bar */}
          <div className="flex flex-wrap items-center gap-2 md:gap-3 mt-2 text-xs font-mono text-slate-600 dark:text-slate-400">
            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('数据来源:', 'SOURCES:')}</span>
              <span className="text-sky-700 dark:text-sky-400 font-medium">
                U.S. CFTC TFF/Disagg · Yahoo Live Futures · Simplify CTA Book
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('CTA 期货日:', 'CTA DATE:')}</span>
              <span className="text-amber-700 dark:text-amber-400 font-medium">
                {metadata?.cta_as_of_date || 'N/A'}
              </span>
              {metadata?.is_cta_stale && (
                <span className="inline-flex items-center gap-0.5 px-1 py-0.5 rounded bg-amber-100 dark:bg-amber-500/20 text-amber-800 dark:text-amber-300 text-[10px]">
                  <AlertTriangle className="w-2.5 h-2.5" />
                  {t('陈旧', 'STALE')}
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('CFTC 周报日:', 'CFTC TUE:')}</span>
              <span className="text-slate-900 dark:text-slate-200 font-medium">
                {metadata?.cftc_as_of_date || 'N/A'}
              </span>
              {metadata?.is_cftc_stale && (
                <span className="inline-flex items-center gap-0.5 px-1 py-0.5 rounded bg-amber-100 dark:bg-amber-500/20 text-amber-800 dark:text-amber-300 text-[10px]">
                  <AlertTriangle className="w-2.5 h-2.5" />
                  {t('陈旧', 'STALE')}
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('同步时间:', 'SYNCED:')}</span>
              <span className="text-emerald-700 dark:text-emerald-400 font-medium">
                {formatSyncTimestamp(lastSyncedAt, locale)}
              </span>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2 w-full lg:w-auto justify-end">
          <LanguageToggle />
          <ThemeToggle />

          {/* CFTC Futures Only vs Futures + Options Combined Toggle */}
          <div
            className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80"
            title={t(
              '切换 CFTC 官方持仓统计口径：仅期货 (gpe5-46if/72hh-3qpy) 或 期货+期权合并 (yw9f-hn96/kh3c-gbw2)',
              'Toggle CFTC COT reporting scope: Futures Only vs Futures & Options Combined'
            )}
          >
            <button
              type="button"
              onClick={() => onReportModeChange('futures_only')}
              className={`px-2.5 py-1 rounded text-[11px] font-mono font-semibold transition-all ${
                reportMode === 'futures_only'
                  ? 'bg-sky-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {t('CFTC 仅期货', 'Futures Only')}
            </button>
            <button
              type="button"
              onClick={() => onReportModeChange('combined')}
              className={`px-2.5 py-1 rounded text-[11px] font-mono font-semibold transition-all ${
                reportMode === 'combined'
                  ? 'bg-sky-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {t('期货+期权', 'Fut + Opt')}
            </button>
          </div>

          <select
            aria-label={t('图表历史窗口', 'Chart Lookback Window')}
            value={lookbackDays}
            onChange={(e) => onLookbackChange(Number(e.target.value))}
            className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border text-slate-800 dark:text-slate-200 focus:outline-none focus:border-amber-500 shadow-sm dark:shadow-none"
          >
            <option value={90}>{t('窗口: 90天', 'Window: 90D')}</option>
            <option value={180}>{t('窗口: 180天', 'Window: 180D')}</option>
            <option value={365}>{t('窗口: 1年', 'Window: 1Y')}</option>
            <option value={730}>{t('窗口: 2年', 'Window: 2Y')}</option>
            <option value={1095}>{t('窗口: 3年', 'Window: 3Y')}</option>
            <option value={1825}>{t('窗口: 5年', 'Window: 5Y')}</option>
            <option value={0}>{t('窗口: 全部', 'Window: ALL')}</option>
          </select>

          <a
            href={exportUrl}
            download
            className="px-3 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-emerald-500/60 text-slate-700 dark:text-slate-300 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
            title={t('导出 CTA 实时仓位与 CFTC 官方杠杆基金持仓明细为 CSV', 'Export CTA & CFTC Leveraged Funds positioning summary as CSV')}
          >
            <Download className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
            CSV
          </a>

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
            onClick={onQuickCtaSync}
            disabled={isSyncing}
            title={t('仅刷新实时期货报价并重算 CTA 仓位（约 3 秒）', 'Refresh live futures quotes and recompute CTA positioning (~3s)')}
            className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-amber-500/60 text-slate-700 dark:text-slate-300 hover:text-amber-700 dark:hover:text-amber-300 transition-colors disabled:opacity-50 flex items-center gap-1"
          >
            <Zap className="w-3.5 h-3.5 text-amber-500" />
            {t('快刷 CTA', 'LIVE CTA')}
          </button>

          <button
            type="button"
            onClick={onFullSync}
            disabled={isSyncing}
            className={`px-4 py-1.5 text-xs font-mono rounded font-medium transition-all flex items-center gap-2 ${
              isSyncing
                ? 'bg-amber-100 dark:bg-amber-950 text-amber-700 dark:text-amber-400 border border-amber-300 dark:border-amber-800 cursor-not-allowed'
                : 'bg-amber-600 hover:bg-amber-500 text-white shadow-md shadow-amber-600/20 dark:shadow-lg dark:shadow-amber-900/30'
            }`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
            {isSyncing ? t('同步中...', 'SYNCING...') : t('全量同步数据', 'SYNC ALL DATA')}
          </button>
        </div>
      </div>
    </header>
  );
};
