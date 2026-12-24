'use client';

import React from 'react';
import {
  RefreshCw,
  BookOpen,
  Download,
  TrendingUp,
  Landmark,
  AlertTriangle,
} from 'lucide-react';
import {
  ValuationBasis,
  ValuationMetadata,
  ValuationRefreshStatus,
} from '../../types/valuation';
import { getValuationExportUrl } from '../../lib/valuationApi';
import { useLanguage } from '../LanguageProvider';
import { formatSyncTimestamp } from '../../lib/i18n';

interface ValuationHeaderProps {
  metadata?: ValuationMetadata;
  asOfDate?: string | null;
  lastSyncedAt?: string | null;
  years: number;
  onYearsChange: (years: number) => void;
  basis: ValuationBasis;
  onBasisChange: (basis: ValuationBasis) => void;
  onQuickSync: () => void;
  onFullSecSync: () => void;
  onOpenMethodology: () => void;
  refreshStatus: ValuationRefreshStatus;
}

export const ValuationHeader: React.FC<ValuationHeaderProps> = ({
  metadata,
  asOfDate,
  lastSyncedAt,
  years,
  onYearsChange,
  basis,
  onBasisChange,
  onQuickSync,
  onFullSecSync,
  onOpenMethodology,
  refreshStatus,
}) => {
  const { locale, t } = useLanguage();
  const isSyncing = refreshStatus.status === 'running';
  const exportUrl = getValuationExportUrl(years, basis, 'ALL', metadata?.mode);

  return (
    <header className="border-b border-terminal-border bg-terminal-bg/90 backdrop-blur px-6 py-4 transition-colors duration-200">
      <div className="max-w-[1600px] mx-auto flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
        {/* Title & controls */}
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl md:text-2xl font-bold tracking-wider uppercase text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <TrendingUp className="w-6 h-6 text-indigo-600 dark:text-indigo-400" />
              {t('美股三大指数基本面估值走势', 'US Major Index Valuation Trends')}
            </h1>

            <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-indigo-50 dark:bg-indigo-950/80 text-indigo-700 dark:text-indigo-300 border border-indigo-300 dark:border-indigo-800/80 flex items-center gap-1.5">
              <Landmark className="w-3 h-3 text-indigo-600 dark:text-indigo-400" />
              {t('SEC EDGAR 官方 XBRL 财报聚合', 'SEC EDGAR OFFICIAL XBRL')}
            </span>

          </div>

          {/* Provenance Sub-Bar */}
          <div className="flex flex-wrap items-center gap-2 md:gap-3 mt-2 text-xs font-mono text-slate-600 dark:text-slate-400">
            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('数据来源:', 'SOURCES:')}</span>
              <span className="text-sky-700 dark:text-sky-400 font-medium">
                SEC EDGAR XBRL · SSGA SPY/DIA · BlackRock XQQ · Market Close
              </span>
            </div>

            <div className="flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('最新观测日:', 'AS OF:')}</span>
              <span className="text-slate-900 dark:text-slate-200 font-medium">{asOfDate || 'N/A'}</span>
              {metadata?.is_stale && (
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-500/20 text-amber-800 dark:text-amber-300 text-[10px]">
                  <AlertTriangle className="w-3 h-3" />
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

            <div className="hidden xl:flex items-center gap-1.5 bg-terminal-surface px-2.5 py-1 rounded border border-terminal-border shadow-sm dark:shadow-none">
              <span className="text-slate-500">{t('指数覆盖:', 'INDICES:')}</span>
              <span className="text-indigo-700 dark:text-indigo-300 font-medium">
                NDX (100) · SPX (500) · DJI (30)
              </span>
            </div>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex flex-wrap items-center gap-2 w-full lg:w-auto justify-end">

          {/* Cash-flow basis toggle (Ex-Financials vs All) */}
          <div
            className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80"
            title={t(
              'PCF 与 FCF 现金流口径：剔除银行/券商/保险可消除存贷款及交易盘导致的经营现金流扭曲（PE/PS/PB始终包含全成分）',
              'Cash-flow basis for PCF & FCF: Ex-Financials removes bank/insurer deposit & trading-asset OCF swings (PE/PS/PB always include all constituents)'
            )}
          >
            <button
              type="button"
              onClick={() => onBasisChange('ex_financials')}
              className={`px-2.5 py-1 rounded text-[11px] font-mono font-semibold transition-all ${
                basis === 'ex_financials'
                  ? 'bg-sky-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {t('PCF/FCF 剔除金融', 'Ex-Fin CF')}
            </button>
            <button
              type="button"
              onClick={() => onBasisChange('all')}
              className={`px-2.5 py-1 rounded text-[11px] font-mono font-semibold transition-all ${
                basis === 'all'
                  ? 'bg-sky-600 text-white shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {t('全成分口径', 'All Const.')}
            </button>
          </div>

          <select
            aria-label={t('估值历史窗口', 'Valuation History Window')}
            value={years}
            onChange={(e) => onYearsChange(Number(e.target.value))}
            className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border text-slate-800 dark:text-slate-200 focus:outline-none focus:border-indigo-500 shadow-sm dark:shadow-none"
          >
            <option value={1}>{t('窗口: 近1年', 'Window: 1Y')}</option>
            <option value={3}>{t('窗口: 近3年', 'Window: 3Y')}</option>
            <option value={5}>{t('窗口: 近5年', 'Window: 5Y')}</option>
            <option value={10}>{t('窗口: 近10年', 'Window: 10Y')}</option>
            <option value={0}>{t('窗口: 全部', 'Window: ALL')}</option>
          </select>

          <a
            href={exportUrl}
            download
            className="px-3 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-emerald-500/60 text-slate-700 dark:text-slate-300 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors flex items-center gap-1.5 shadow-sm dark:shadow-none"
            title={t('导出三大指数历史 PE/PS/PB/PCF/FCF 序列为 CSV', 'Export historical NDX/SPX/DJI valuation series as CSV')}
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
            onClick={onFullSecSync}
            disabled={isSyncing}
            title={t('强制重拉 SEC EDGAR 最新 10-K/10-Q 财报、官方 ETF 成分股与行情（约 60–90 秒）', 'Force full refresh of SEC EDGAR XBRL filings, official ETF holdings, and prices (~60-90s)')}
            className="px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-surface border border-terminal-border hover:border-amber-500/60 text-slate-700 dark:text-slate-300 hover:text-amber-700 dark:hover:text-amber-300 transition-colors disabled:opacity-50"
          >
            {t('重拉 SEC 财报', 'FULL SEC SYNC')}
          </button>

          <button
            type="button"
            onClick={onQuickSync}
            disabled={isSyncing}
            className={`px-4 py-1.5 text-xs font-mono rounded font-medium transition-all flex items-center gap-2 ${
              isSyncing
                ? 'bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-400 border border-indigo-300 dark:border-indigo-800 cursor-not-allowed'
                : 'bg-indigo-600 hover:bg-indigo-500 text-white shadow-md shadow-indigo-600/20 dark:shadow-lg dark:shadow-indigo-900/30'
            }`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
            {isSyncing ? t('同步中...', 'SYNCING...') : t('更新行情估值', 'SYNC PRICES')}
          </button>
        </div>
      </div>
    </header>
  );
};
