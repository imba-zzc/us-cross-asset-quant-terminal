'use client';

import React from 'react';
import Link from 'next/link';
import {
  RefreshCw,
  BookOpen,
  ShieldAlert,
  BarChart3,
  ShieldCheck,
  Radio,
  Download,
  FlaskConical,
  Droplets,
  TrendingUp,
  Crosshair,
} from 'lucide-react';
import { CdsMetadata, CdsRefreshStatus } from '../../types/cds';
import { getCdsExportUrl } from '../../lib/cdsApi';
import { ThemeToggle } from '../ThemeToggle';
import { LanguageToggle } from '../LanguageToggle';
import { useLanguage } from '../LanguageProvider';
import { APP_BRAND, NAV_LABELS } from '../../lib/i18n';

interface CdsHeaderProps {
  metadata?: CdsMetadata;
  asOfDate?: string | null;
  onSync: (lookbackDays: number, forceRecompute?: boolean) => void;
  onOpenMethodology: () => void;
  refreshStatus: CdsRefreshStatus;
  syncDays: number;
  onSyncDaysChange: (days: number) => void;
  lookbackDays?: number;
}

export const CdsHeader: React.FC<CdsHeaderProps> = ({
  metadata,
  asOfDate,
  onSync,
  onOpenMethodology,
  refreshStatus,
  syncDays,
  onSyncDaysChange,
  lookbackDays = 365,
}) => {
  const { locale, t } = useLanguage();
  const nav = NAV_LABELS[locale];
  const brand = APP_BRAND[locale];
  const isSyncing = refreshStatus.status === 'running';
  const exportUrl = getCdsExportUrl(lookbackDays);

  return (
    <header className="border-b border-terminal-border bg-terminal-bg/90 backdrop-blur sticky top-0 z-30 px-6 py-4 transition-colors duration-200">
      <div className="max-w-[1600px] mx-auto flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
        {/* Title & Nav */}
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="inline-flex items-center gap-1.5 text-[10px] font-mono font-bold uppercase tracking-[0.16em] text-sky-700 dark:text-sky-400">
              <span className="w-1.5 h-1.5 rounded-full bg-rose-500 dark:bg-rose-400" />
              {brand.name}
            </span>
            <span className="text-[10px] font-mono text-slate-400 dark:text-slate-600 hidden sm:inline">/</span>
            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400 hidden sm:inline">
              {brand.tagline}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl md:text-2xl font-bold tracking-wider uppercase text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <ShieldAlert className="w-6 h-6 text-rose-600 dark:text-rose-400" />
              {t('科技巨头与新云 5Y CDS 监控', 'Big Tech & Neocloud 5Y CDS Monitor')}
            </h1>

            <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-emerald-50 dark:bg-emerald-950/80 text-emerald-700 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-800/80 flex items-center gap-1.5">
              <Radio className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
              {t('DTCC SEC SBSDR 官方成交带', 'DTCC SEC SBSDR TAPE')}
            </span>

            {/* Navigation Switcher matching main dashboard */}
            <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 ml-0 sm:ml-2">
              <Link
                href="/"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-sky-700 dark:hover:text-sky-300 hover:bg-sky-100/80 dark:hover:bg-sky-950/40 flex items-center gap-1.5"
              >
                <BarChart3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                {nav.optionsSkew}
              </Link>
              <span className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider bg-rose-600 text-white shadow-md shadow-rose-600/30 dark:shadow-rose-600/40 flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5" />
                {nav.cdsMonitor}
              </span>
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
              <Link
                href="/positioning"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-amber-700 dark:hover:text-amber-300 hover:bg-amber-100/80 dark:hover:bg-amber-950/40 flex items-center gap-1.5"
              >
                <Crosshair className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
                {nav.positioning}
              </Link>
              <Link
                href="/analytics"
                className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-purple-700 dark:hover:text-purple-300 hover:bg-purple-100/80 dark:hover:bg-purple-950/40 flex items-center gap-1.5"
              >
                <FlaskConical className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" />
                {nav.quantLab}
              </Link>
            </div>
          </div>

          {/* Quantitative Provenance Bar */}
          <div className="flex flex-wrap items-center gap-2 md:gap-3 mt-2 text-xs font-mono text-slate-600 dark:text-slate-400">
            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('数据源:', 'SOURCE:')}</span>
              <span className="text-sky-700 dark:text-sky-400 font-medium">
                DTCC SEC SBSDR &amp; CFTC PPD
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('披露节奏:', 'FEED:')}</span>
              <span className="text-amber-700 dark:text-amber-400 font-medium">
                {metadata?.delay_label || 'T-1 EOD DISSEMINATED'}
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('截至日期:', 'AS OF:')}</span>
              <span className="text-slate-900 dark:text-slate-200 font-medium">{asOfDate || 'N/A'}</span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('定价模型:', 'MODEL:')}</span>
              <span className="text-emerald-700 dark:text-emerald-400 font-medium">
                {t(
                  `ISDA 5Y 平价利差 (回收率 ${Math.round((metadata?.recovery_rate ?? 0.4) * 100)}%)`,
                  `ISDA 5Y PAR SPREAD (REC ${Math.round((metadata?.recovery_rate ?? 0.4) * 100)}%)`
                )}
              </span>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2 w-full lg:w-auto justify-end">
          <LanguageToggle />
          <ThemeToggle />

          <a
            href={exportUrl}
            download
            className="px-3 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-emerald-500/60 text-slate-700 dark:text-slate-300 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
            title={t('导出 5Y CDS 发行人汇总为 CSV', 'Export 5Y CDS entity summary to CSV')}
          >
            <Download className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
            CSV
          </a>

          <select
            value={syncDays}
            onChange={(e) => onSyncDaysChange(Number(e.target.value))}
            disabled={isSyncing}
            className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border text-slate-800 dark:text-slate-300 focus:outline-none focus:border-sky-500 shadow-sm dark:shadow-none"
            title={t('从 DTCC 归档同步的历史回溯窗口', 'Lookback window to sync from DTCC archive')}
          >
            <option value={30}>{t('同步 30天', 'Sync 30D')}</option>
            <option value={90}>{t('同步 90天', 'Sync 90D')}</option>
            <option value={180}>{t('同步 180天', 'Sync 180D')}</option>
            <option value={365}>{t('同步 1年', 'Sync 1Y')}</option>
          </select>

          <button
            onClick={onOpenMethodology}
            className="px-3 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-sky-500/60 text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
          >
            <BookOpen className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
            {t('方法论', 'METHODOLOGY')}
          </button>

          <button
            type="button"
            onClick={() => onSync(syncDays, true)}
            disabled={isSyncing}
            title={t('重新解析已缓存的 DTCC 压缩包，回补 1Y / 3Y / 10Y 信用曲线', 'Re-parse cached DTCC ZIP tapes to backfill 1Y / 3Y / 10Y credit curves')}
            className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-amber-500/60 text-slate-700 dark:text-slate-300 hover:text-amber-700 dark:hover:text-amber-300 transition-colors disabled:opacity-50"
          >
            {t('重算曲线', 'REBUILD CURVES')}
          </button>

          <button
            onClick={() => onSync(syncDays, false)}
            disabled={isSyncing}
            className={`px-4 py-1.5 text-xs font-mono rounded font-medium transition-all flex items-center gap-2 ${
              isSyncing
                ? 'bg-rose-100 dark:bg-rose-950 text-rose-700 dark:text-rose-400 border border-rose-300 dark:border-rose-800 cursor-not-allowed'
                : 'bg-sky-600 hover:bg-sky-500 text-white shadow-md shadow-sky-600/20 dark:shadow-lg dark:shadow-sky-900/30'
            }`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
            {isSyncing ? t('同步 DTCC 中...', 'SYNCING DTCC...') : t('同步 DTCC 数据', 'SYNC DTCC TAPE')}
          </button>
        </div>
      </div>
    </header>
  );
};
