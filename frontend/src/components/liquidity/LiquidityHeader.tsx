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
  Radio,
  TrendingUp,
  Crosshair,
} from 'lucide-react';
import { LiquidityMetadata, LiquidityRefreshStatus } from '../../types/liquidity';
import { getLiquidityExportUrl } from '../../lib/liquidityApi';
import { ThemeToggle } from '../ThemeToggle';
import { LanguageToggle } from '../LanguageToggle';
import { useLanguage } from '../LanguageProvider';
import { APP_BRAND, NAV_LABELS, formatSyncTimestamp } from '../../lib/i18n';

interface LiquidityHeaderProps {
  metadata?: LiquidityMetadata;
  asOfDate?: string | null;
  lastSyncedAt?: string | null;
  lookbackDays: number;
  onLookbackChange: (days: number) => void;
  onSync: () => void;
  onOpenMethodology: () => void;
  refreshStatus: LiquidityRefreshStatus;
}

export const LiquidityHeader: React.FC<LiquidityHeaderProps> = ({
  metadata,
  asOfDate,
  lastSyncedAt,
  lookbackDays,
  onLookbackChange,
  onSync,
  onOpenMethodology,
  refreshStatus,
}) => {
  const { locale, isZh, t } = useLanguage();
  const nav = NAV_LABELS[locale];
  const brand = APP_BRAND[locale];
  const isSyncing = refreshStatus.status === 'running';
  const exportUrl = getLiquidityExportUrl(lookbackDays);

  return (
    <header className="border-b border-terminal-border bg-terminal-bg/90 backdrop-blur sticky top-0 z-30 px-6 py-4 transition-colors duration-200">
      <div className="max-w-[1600px] mx-auto flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
        {/* Title & Navigation */}
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="inline-flex items-center gap-1.5 text-[10px] font-mono font-bold uppercase tracking-[0.16em] text-sky-700 dark:text-sky-400">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400" />
              {brand.name}
            </span>
            <span className="text-[10px] font-mono text-slate-400 dark:text-slate-600 hidden sm:inline">/</span>
            <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400 hidden sm:inline">
              {brand.tagline}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl md:text-2xl font-bold tracking-wider uppercase text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Droplets className="w-6 h-6 text-emerald-600 dark:text-emerald-400" />
              {t('美元市场流动性监控中心', 'US Market Liquidity Monitor')}
            </h1>

            <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-emerald-50 dark:bg-emerald-950/80 text-emerald-700 dark:text-emerald-300 border border-emerald-300 dark:border-emerald-800/80 flex items-center gap-1.5">
              <Radio className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
              {t('100% 官方真实数据源', '100% REAL OFFICIAL FEEDS')}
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
              <span className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider bg-emerald-600 text-white shadow-md shadow-emerald-600/30 dark:shadow-emerald-600/40 flex items-center gap-1.5">
                <Droplets className="w-3.5 h-3.5" />
                {nav.liquidity}
              </span>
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

          {/* Provenance Sub-Bar */}
          <div className="flex flex-wrap items-center gap-2 md:gap-3 mt-2 text-xs font-mono text-slate-600 dark:text-slate-400">
            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('数据源:', 'SOURCES:')}</span>
              <span className="text-sky-700 dark:text-sky-400 font-medium">
                FRED · NY FED · FED BOARD · U.S. OFR · ICE ^MOVE
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('最新观测日:', 'LATEST OBS:')}</span>
              <span className="text-slate-900 dark:text-slate-200 font-medium">{asOfDate || 'N/A'}</span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('同步时间:', 'SYNCED:')}</span>
              <span className="text-emerald-700 dark:text-emerald-400 font-medium">
                {formatSyncTimestamp(lastSyncedAt, locale)}
              </span>
            </div>

            <div className="hidden xl:flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('更新频率:', 'CADENCE:')}</span>
              <span className="text-amber-700 dark:text-amber-400 font-medium">
                {isZh
                  ? 'T-1 日频 / 周频 H.4.1 / 月频 RDE'
                  : metadata?.delay_label || 'T-1 DAILY / WEEKLY H.4.1 / MONTHLY RDE'}
              </span>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2 w-full lg:w-auto justify-end">
          <LanguageToggle />
          <ThemeToggle />

          <select
            aria-label={t('图表回看窗口', 'Chart Lookback Window')}
            value={lookbackDays}
            onChange={(e) => onLookbackChange(Number(e.target.value))}
            className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border text-slate-800 dark:text-slate-200 focus:outline-none focus:border-sky-500 shadow-sm dark:shadow-none"
          >
            <option value={90}>{t('窗口: 90天', 'Window: 90D')}</option>
            <option value={180}>{t('窗口: 180天', 'Window: 180D')}</option>
            <option value={365}>{t('窗口: 1年', 'Window: 1Y')}</option>
            <option value={730}>{t('窗口: 2年', 'Window: 2Y')}</option>
            <option value={1825}>{t('窗口: 5年', 'Window: 5Y')}</option>
            <option value={0}>{t('窗口: 全部', 'Window: ALL')}</option>
          </select>

          <a
            href={exportUrl}
            download
            className="px-3 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-emerald-500/60 text-slate-700 dark:text-slate-300 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
            title={t('导出全部流动性指标读数与解读为 CSV', 'Export all liquidity indicator readings and interpretations as CSV')}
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
            onClick={onSync}
            disabled={isSyncing}
            className={`px-4 py-1.5 text-xs font-mono rounded font-medium transition-all flex items-center gap-2 ${
              isSyncing
                ? 'bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-800 cursor-not-allowed'
                : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-md shadow-emerald-600/20 dark:shadow-lg dark:shadow-emerald-900/30'
            }`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
            {isSyncing ? t('同步真实数据中...', 'SYNCING LIVE DATA...') : t('同步实时数据', 'SYNC LIVE DATA')}
          </button>
        </div>
      </div>
    </header>
  );
};
