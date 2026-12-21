'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Crosshair, Loader2 } from 'lucide-react';
import {
  CftcReportMode,
  PositioningDashboardResponse,
} from '../../types/positioning';
import {
  fetchPositioningDashboard,
  triggerPositioningRefresh,
} from '../../lib/positioningApi';
import { PositioningHeader } from '../../components/positioning/PositioningHeader';
import { PositioningHeroSummary } from '../../components/positioning/PositioningHeroSummary';
import { CtaPositioningPanel } from '../../components/positioning/CtaPositioningPanel';
import { LeveragedFundsPanel } from '../../components/positioning/LeveragedFundsPanel';
import { PositioningMethodologyModal } from '../../components/positioning/PositioningMethodologyModal';
import { useMarketRefresh } from '../../components/MarketRefreshProvider';
import { useLanguage } from '../../components/LanguageProvider';

export default function PositioningMonitorPage() {
  const { isZh, t } = useLanguage();
  const [data, setData] = useState<PositioningDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [lookbackDays, setLookbackDays] = useState<number>(730);
  const [reportMode, setReportMode] = useState<CftcReportMode>('futures_only');
  const [assetFilter, setAssetFilter] = useState<string>('all');
  const [isMethodologyOpen, setIsMethodologyOpen] = useState(false);

  const { refreshStatus, setRefreshStatus, revision } = useMarketRefresh().positioning;

  useEffect(() => {
    document.title = isZh
      ? 'CTA 实时仓位与 CFTC 杠杆基金监控 · 美股跨资产量化终端'
      : 'CTA Live & CFTC Leveraged Funds Positioning · US Cross-Asset Quant Terminal';
  }, [isZh]);

  const loadDashboard = useCallback(async (days: number, mode: CftcReportMode, signal: AbortSignal) => {
    try {
      setError(null);
      const res = await fetchPositioningDashboard(days, mode, signal);
      if (!signal.aborted) setData(res);
    } catch (err: any) {
      if (signal.aborted) return;
      console.error('Failed to fetch positioning dashboard:', err);
      setError(err?.message || '__API_CONN_ERR__');
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadDashboard(lookbackDays, reportMode, controller.signal);
    return () => controller.abort();
  }, [loadDashboard, lookbackDays, reportMode, revision]);

  const handleSync = async (ctaOnly: boolean) => {
    try {
      const res = await triggerPositioningRefresh({
        years: 5,
        forceRefresh: true,
        ctaOnly,
      });
      setRefreshStatus(res.progress);
    } catch (err: any) {
      setError(
        isZh
          ? `触发仓位数据同步失败：${err.message}`
          : `Failed to trigger positioning sync: ${err.message}`
      );
    }
  };

  const syncStatusText = isZh
    ? refreshStatus.status_message
    : refreshStatus.status_message_en || refreshStatus.status_message;

  const emptyPromptText = isZh
    ? data?.status_message
    : data?.status_message_en || data?.status_message;

  const resolvedError =
    error === '__API_CONN_ERR__'
      ? t('无法连接到后端 CTA 与 CFTC 仓位 API。', 'Unable to connect to the backend Positioning API.')
      : error;

  const progressPct =
    refreshStatus.total_steps > 0
      ? Math.min(100, Math.round((refreshStatus.completed_steps / refreshStatus.total_steps) * 100))
      : 0;

  return (
    <div className="min-h-screen flex flex-col bg-terminal-bg pb-12 transition-colors duration-200">
      <PositioningHeader
        metadata={data?.metadata}
        lastSyncedAt={data?.last_synced_at}
        lookbackDays={lookbackDays}
        onLookbackChange={setLookbackDays}
        reportMode={reportMode}
        onReportModeChange={setReportMode}
        onQuickCtaSync={() => handleSync(true)}
        onFullSync={() => handleSync(false)}
        onOpenMethodology={() => setIsMethodologyOpen(true)}
        refreshStatus={refreshStatus}
      />

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 md:px-6 mt-5">
        {/* Sync Progress Banner */}
        {refreshStatus.status === 'running' && (
          <div className="mb-5 p-4 rounded-xl bg-amber-50 dark:bg-amber-950/35 border border-amber-300 dark:border-amber-700/60 font-mono text-xs">
            <div className="flex items-center justify-between gap-3 mb-2">
              <div className="flex items-center gap-2 text-amber-800 dark:text-amber-300 font-semibold">
                <Loader2 className="w-4 h-4 animate-spin shrink-0" />
                <span>{syncStatusText}</span>
              </div>
              <span className="text-amber-800 dark:text-amber-400 font-bold shrink-0">
                {refreshStatus.completed_steps}/{refreshStatus.total_steps || '?'} ({progressPct}%)
              </span>
            </div>
            <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-900 overflow-hidden">
              <div
                className="h-full bg-amber-500 dark:bg-amber-400 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        )}

        {refreshStatus.status === 'completed' &&
          (refreshStatus.cta_rows_saved > 0 || refreshStatus.cftc_rows_saved > 0) && (
            <div className="mb-5 px-4 py-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-300 dark:border-emerald-800/60 font-mono text-xs text-emerald-800 dark:text-emerald-300 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                <span>{syncStatusText}</span>
              </div>
              <button
                type="button"
                onClick={() =>
                  setRefreshStatus((prev) => ({
                    ...prev,
                    status: 'idle',
                    cta_rows_saved: 0,
                    cftc_rows_saved: 0,
                  }))
                }
                className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white shrink-0"
              >
                {t('关闭', 'Dismiss')}
              </button>
            </div>
          )}

        {refreshStatus.status === 'error' && (
          <div className="mb-5 px-4 py-3 rounded-lg bg-rose-50 dark:bg-rose-950/35 border border-rose-300 dark:border-rose-800/60 font-mono text-xs text-rose-800 dark:text-rose-300 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" />
              <span>{refreshStatus.error || syncStatusText}</span>
            </div>
            <button
              type="button"
              onClick={() => setRefreshStatus((prev) => ({ ...prev, status: 'idle', error: null }))}
              className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white shrink-0"
            >
              {t('关闭', 'Dismiss')}
            </button>
          </div>
        )}

        {/* Empty DB Prompt */}
        {refreshStatus.status !== 'running' && emptyPromptText && (
          <div className="mb-5 p-4 rounded-xl bg-amber-50 dark:bg-amber-950/35 border border-amber-300 dark:border-amber-800/70 font-mono text-xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-amber-900 dark:text-amber-200">
            <div className="flex items-center gap-3">
              <Crosshair className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0" />
              <span>{emptyPromptText}</span>
            </div>
            <button
              type="button"
              onClick={() => handleSync(false)}
              className="px-3.5 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-white font-semibold shrink-0 transition-colors"
            >
              {t('立即同步 CFTC 与 CTA 真实数据', 'Sync Official CFTC & CTA Data Now')}
            </button>
          </div>
        )}

        {/* Error State */}
        {resolvedError && (
          <div className="p-5 rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-300 dark:border-rose-800/60 text-rose-800 dark:text-rose-300 font-mono text-xs mb-6">
            <div className="flex items-center gap-2 font-bold mb-1">
              <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
              {t('仓位监控 API 通信异常', 'Positioning API Communication Error')}
            </div>
            <p>{resolvedError}</p>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="py-24 text-center font-mono text-slate-600 dark:text-slate-400">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-amber-600 dark:border-amber-400 mb-3" />
            <p>{t('正在加载 CTA 实时仓位与 CFTC 杠杆基金监控面板...', 'Loading CTA & CFTC Leveraged Funds Positioning Monitor...')}</p>
          </div>
        )}

        {/* Main Content */}
        {!loading && data && (
          <>
            <PositioningHeroSummary
              diagnosis={data.diagnosis}
              assetClasses={data.asset_classes}
              metadata={data.metadata}
              activeAssetFilter={assetFilter}
              onSelectAssetFilter={setAssetFilter}
            />

            <CtaPositioningPanel
              compositeCard={data.cta_composite_card}
              contracts={data.cta_contracts}
              defaultHistory={data.cta_default_history}
              simplifyBook={data.simplify_cta_book}
              benchmarkEtfs={data.benchmark_etfs}
              lookbackDays={lookbackDays}
              reportMode={reportMode}
              assetFilter={assetFilter}
              onAssetFilterChange={setAssetFilter}
            />

            <LeveragedFundsPanel
              contracts={data.cftc_contracts}
              equityAggregate={data.cftc_equity_aggregate}
              defaultHistory={data.cftc_default_history}
              lookbackDays={lookbackDays}
              reportMode={reportMode}
              assetFilter={assetFilter}
              onAssetFilterChange={setAssetFilter}
            />

            {/* Footer Legend & Provenance Disclosure */}
            <div className="mt-8 pt-6 border-t border-terminal-border flex flex-wrap items-center justify-center gap-6 font-mono text-xs text-slate-600 dark:text-slate-400">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                <span>{t('CTA 重仓/偏多 (+20% ~ +100%)', 'CTA Long (+20% ~ +100%)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-500" />
                <span>{t('CFTC 拥挤/极值 (≥85% 分位)', 'CFTC Crowded Extreme (≥85th Pct)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-sky-500" />
                <span>{t('中性均衡 (35%–65% 分位)', 'Neutral (35th–65th Pct)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-500" />
                <span>{t('CTA 偏空 / CFTC 低分位做空 (≤15%)', 'CTA Short / CFTC Crowded Short (≤15th)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-slate-400 dark:bg-slate-600" />
                <span>{t('N/A (数据缺失或热身期 · 绝不伪造)', 'N/A (Missing / Warmup · Zero Fabrication)')}</span>
              </div>
            </div>
          </>
        )}
      </main>

      <PositioningMethodologyModal
        isOpen={isMethodologyOpen}
        onClose={() => setIsMethodologyOpen(false)}
      />
    </div>
  );
}
