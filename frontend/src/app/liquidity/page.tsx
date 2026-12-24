'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Droplets, Loader2 } from 'lucide-react';
import {
  LiquidityDashboardResponse,
  LiquidityIndicatorCard,
} from '../../types/liquidity';
import {
  fetchLiquidityDashboard,
  triggerLiquidityRefresh,
} from '../../lib/liquidityApi';
import { LiquidityHeader } from '../../components/liquidity/LiquidityHeader';
import { LiquidityHeroSummary } from '../../components/liquidity/LiquidityHeroSummary';
import { LiquidityIndicatorGrid } from '../../components/liquidity/LiquidityIndicatorGrid';
import { LiquidityChartsPanel } from '../../components/liquidity/LiquidityChartsPanel';
import { LiquidityDetailDrawer } from '../../components/liquidity/LiquidityDetailDrawer';
import { LiquidityMethodologyModal } from '../../components/liquidity/LiquidityMethodologyModal';
import { useMarketRefresh } from '../../components/MarketRefreshProvider';
import { useLanguage } from '../../components/LanguageProvider';

export default function MarketLiquidityPage() {
  const { isZh, t } = useLanguage();
  const [data, setData] = useState<LiquidityDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.title = isZh
      ? '美元市场流动性监控 · 美股跨资产数据看板'
      : 'US Market Liquidity Monitor · US Cross-Asset Market Monitor';
  }, [isZh]);

  // Filters & controls
  const [lookbackDays, setLookbackDays] = useState<number>(365);
  const [scopeFilter, setScopeFilter] = useState<'all' | 'core'>('all');
  const [pillarFilter, setPillarFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [search, setSearch] = useState<string>('');

  // Inspection drawer & methodology modal
  const [inspectedIndicator, setInspectedIndicator] = useState<LiquidityIndicatorCard | null>(null);
  const [isMethodologyOpen, setIsMethodologyOpen] = useState(false);

  // Sync progress
  const { refreshStatus, setRefreshStatus, revision } = useMarketRefresh().liquidity;

  const loadDashboard = useCallback(async (days: number, signal: AbortSignal) => {
    try {
      setError(null);
      const res = await fetchLiquidityDashboard(days, signal);
      if (!signal.aborted) setData(res);
    } catch (err: any) {
      if (signal.aborted) return;
      console.error('Failed to fetch liquidity dashboard:', err);
      setError(err.message || '__API_CONN_ERR__');
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadDashboard(lookbackDays, controller.signal);
    return () => controller.abort();
  }, [loadDashboard, lookbackDays, revision]);

  // Support ?indicator=<id> deep-link from global Ctrl+K command palette
  useEffect(() => {
    if (!data?.indicators?.length) return;
    try {
      const params = new URLSearchParams(window.location.search);
      const indId = params.get('indicator')?.trim().toLowerCase();
      if (indId) {
        const found = data.indicators.find((c) => c.id.toLowerCase() === indId);
        if (found) setInspectedIndicator(found);
      }
    } catch {
      // ignore
    }
  }, [data]);

  const handleSync = async () => {
    try {
      const res = await triggerLiquidityRefresh(1825, true);
      setRefreshStatus(res.progress);
    } catch (err: any) {
      setError(
        isZh
          ? `触发实时数据同步失败：${err.message}`
          : `Failed to trigger live data sync: ${err.message}`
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
      ? t('无法连接到后端市场流动性 API。', 'Unable to connect to the backend Market Liquidity API.')
      : error;

  const progressPct =
    refreshStatus.total_sources > 0
      ? Math.min(100, Math.round((refreshStatus.completed_sources / refreshStatus.total_sources) * 100))
      : 0;

  return (
    <div className="min-h-screen flex flex-col bg-terminal-bg pb-12 transition-colors duration-200">
      <LiquidityHeader
        metadata={data?.metadata}
        asOfDate={data?.as_of_date}
        lastSyncedAt={data?.last_synced_at}
        lookbackDays={lookbackDays}
        onLookbackChange={setLookbackDays}
        onSync={handleSync}
        onOpenMethodology={() => setIsMethodologyOpen(true)}
        refreshStatus={refreshStatus}
      />

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 md:px-6 mt-5">
        {/* Sync Progress Banner */}
        {refreshStatus.status === 'running' && (
          <div className="mb-5 p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/35 border border-emerald-300 dark:border-emerald-700/60 font-mono text-xs">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2 text-emerald-800 dark:text-emerald-300 font-semibold">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>{syncStatusText}</span>
              </div>
              <span className="text-emerald-800 dark:text-emerald-400 font-bold">
                {refreshStatus.completed_sources}/{refreshStatus.total_sources || '?'}{' '}
                {t('个数据源', 'sources')} ({progressPct}%)
              </span>
            </div>
            <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-900 overflow-hidden">
              <div
                className="h-full bg-emerald-500 dark:bg-emerald-400 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        )}

        {refreshStatus.status === 'completed' && refreshStatus.observations_saved > 0 && (
          <div className="mb-5 px-4 py-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-300 dark:border-emerald-800/60 font-mono text-xs text-emerald-800 dark:text-emerald-300 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
              <span>{syncStatusText}</span>
            </div>
            <button
              type="button"
              onClick={() =>
                setRefreshStatus((prev) => ({ ...prev, status: 'idle', observations_saved: 0 }))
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
              <Droplets className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0" />
              <span>{emptyPromptText}</span>
            </div>
            <button
              type="button"
              onClick={handleSync}
              className="px-3.5 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-semibold shrink-0 transition-colors"
            >
              {t('立即同步官方真实数据', 'Sync Official Data Now')}
            </button>
          </div>
        )}

        {/* Error State */}
        {resolvedError && (
          <div className="p-5 rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-300 dark:border-rose-800/60 text-rose-800 dark:text-rose-300 font-mono text-xs mb-6">
            <div className="flex items-center gap-2 font-bold mb-1">
              <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
              {t('市场流动性 API 通信异常', 'Market Liquidity API Communication Error')}
            </div>
            <p>{resolvedError}</p>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="py-24 text-center font-mono text-slate-600 dark:text-slate-400">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-emerald-600 dark:border-emerald-400 mb-3" />
            <p>{t('正在加载美元市场流动性监控面板...', 'Loading US Market Liquidity Monitor...')}</p>
          </div>
        )}

        {/* Main Dashboard Body */}
        {!loading && data && (
          <>
            <LiquidityHeroSummary
              diagnosis={data.diagnosis}
              pillars={data.pillars}
              activePillar={pillarFilter}
              onSelectPillar={setPillarFilter}
            />

            <LiquidityIndicatorGrid
              indicators={data.indicators}
              scopeFilter={scopeFilter}
              onScopeFilterChange={setScopeFilter}
              pillarFilter={pillarFilter}
              onPillarFilterChange={setPillarFilter}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
              search={search}
              onSearchChange={setSearch}
              onInspectIndicator={setInspectedIndicator}
            />

            <LiquidityChartsPanel structural={data.structural} />

            {/* Footer Legend */}
            <div className="mt-8 pt-6 border-t border-terminal-border flex flex-wrap items-center justify-center gap-6 font-mono text-xs text-slate-600 dark:text-slate-400">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 dark:bg-emerald-400" />
                <span>{t('充裕 / 宽松 (0–25)', 'Ample / Loose (0–25)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-sky-500 dark:bg-sky-400" />
                <span>{t('中性 / 正常 (25–50)', 'Neutral / Normal (25–50)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-500 dark:bg-amber-400" />
                <span>{t('边际偏紧 (50–75)', 'Tightening / Caution (50–75)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-500 dark:bg-rose-400" />
                <span>{t('压力警示 (75–100)', 'Stress Alert (75–100)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-slate-400 dark:bg-slate-600" />
                <span>{t('N/A (数据未同步或缺失 · 绝不伪造)', 'N/A (Not Synced / Missing · Zero Fabrication)')}</span>
              </div>
            </div>
          </>
        )}
      </main>

      <LiquidityDetailDrawer
        indicator={data?.indicators.find((row) => row.id === inspectedIndicator?.id) ?? inspectedIndicator}
        onClose={() => setInspectedIndicator(null)}
      />

      <LiquidityMethodologyModal
        isOpen={isMethodologyOpen}
        onClose={() => setIsMethodologyOpen(false)}
      />
    </div>
  );
}
