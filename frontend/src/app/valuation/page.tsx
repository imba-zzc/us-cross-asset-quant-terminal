'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Loader2, TrendingUp } from 'lucide-react';
import {
  ValuationBasis,
  ValuationDashboardResponse,
  ValuationIndexId,
} from '../../types/valuation';
import {
  fetchValuationDashboard,
  triggerValuationRefresh,
} from '../../lib/valuationApi';
import { ValuationHeader } from '../../components/valuation/ValuationHeader';
import { ActiveMetricTab, IndexSummaryCards } from '../../components/valuation/IndexSummaryCards';
import { ValuationChartsPanel } from '../../components/valuation/ValuationChartsPanel';
import { ConstituentAuditTable } from '../../components/valuation/ConstituentAuditTable';
import { ValuationMethodologyModal } from '../../components/valuation/ValuationMethodologyModal';
import { useMarketRefresh } from '../../components/MarketRefreshProvider';
import { useLanguage } from '../../components/LanguageProvider';

export default function IndexValuationPage() {
  const { isZh, t } = useLanguage();
  const [data, setData] = useState<ValuationDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [years, setYears] = useState<number>(5);
  const [mode, setMode] = useState<'point_in_time'|'restated'>('point_in_time');
  const [basis, setBasis] = useState<ValuationBasis>('ex_financials');
  const [activeMetric, setActiveMetric] = useState<ActiveMetricTab>('pe');
  const [auditIndex, setAuditIndex] = useState<ValuationIndexId>('NDX');
  const [isMethodologyOpen, setIsMethodologyOpen] = useState(false);

  const { refreshStatus, setRefreshStatus, revision } = useMarketRefresh().valuation;

  useEffect(() => {
    document.title = isZh
      ? '美股三大指数基本面估值走势 (NDX · SPX · DJI) · 美股跨资产数据看板'
      : 'US Index Valuation Trends (NDX · SPX · DJI) · US Cross-Asset Market Monitor';
  }, [isZh]);

  const loadDashboard = useCallback(async (yr: number, bs: ValuationBasis, signal: AbortSignal) => {
    try {
      setError(null);
      const res = await fetchValuationDashboard(yr, bs, signal, mode);
      if (!signal.aborted) setData(res);
    } catch (err: any) {
      if (signal.aborted) return;
      console.error('Failed to fetch index valuation dashboard:', err);
      setError(err?.message || '__API_CONN_ERR__');
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, [mode]);

  useEffect(() => {
    const controller = new AbortController();
    loadDashboard(years, basis, controller.signal);
    return () => controller.abort();
  }, [loadDashboard, years, basis, revision]);

  const handleSync = async (forceSec: boolean) => {
    try {
      const res = await triggerValuationRefresh({
        forceSec,
        forcePrices: true,
        forceHoldings: forceSec,
        years: 10,
      });
      setRefreshStatus(res.progress);
    } catch (err: any) {
      setError(
        isZh
          ? `触发三大指数估值同步失败：${err.message}`
          : `Failed to trigger valuation sync: ${err.message}`
      );
    }
  };

  const handleInspectIndex = (idx: ValuationIndexId) => {
    setAuditIndex(idx);
    const el = document.getElementById('constituent-audit-section');
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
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
      ? t('无法连接到后端指数估值 API。', 'Unable to connect to the backend Index Valuation API.')
      : error;

  const progressPct =
    refreshStatus.total_items > 0
      ? Math.min(100, Math.round((refreshStatus.completed_items / refreshStatus.total_items) * 100))
      : 0;

  return (
    <div className="min-h-screen flex flex-col bg-terminal-bg pb-12 transition-colors duration-200">
      <ValuationHeader
        metadata={data?.metadata}
        asOfDate={data?.as_of_date}
        lastSyncedAt={data?.last_synced_at}
        years={years}
        onYearsChange={setYears}
        basis={basis}
        onBasisChange={setBasis}
        onQuickSync={() => handleSync(false)}
        onFullSecSync={() => handleSync(true)}
        onOpenMethodology={() => setIsMethodologyOpen(true)}
        refreshStatus={refreshStatus}
      />

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 md:px-6 mt-5">
        <section className="terminal-panel rounded-xl p-3 mb-4 text-xs font-mono flex flex-wrap items-center gap-3">
          {(['point_in_time','restated'] as const).map(m => <button key={m} type="button" aria-pressed={mode===m}
            onClick={() => { if (mode !== m) {setLoading(true); setData(null); setMode(m);} }}
            className={`rounded px-3 py-2 ${mode===m ? 'bg-sky-600 text-white' : 'text-slate-500'}`}>
            {m==='point_in_time' ? t('按披露时点','Point-in-Time') : t('事后重述','Restated History')}
          </button>)}
          <span className="text-amber-500">{t('固定当前成分股，存在幸存者偏差。ADR 与多类股比例未经历史核实。','Current constituents introduce survivorship bias. Historical ADR and class ratios are unverified.')}</span>
          <span>{mode==='restated' ? t('按期末回填最新修订，仅供事后分析，禁止用于回测。','Latest revisions at period end. Exclude from backtests.') :
            t('仅纳入已披露版本。只有申报日期时，下一美股交易日生效。','Uses disclosed versions only. Date-only filings enter on the next US session.')}</span>
        </section>
        {/* Sync Progress Banner */}
        {refreshStatus.status === 'running' && (
          <div className="mb-5 p-4 rounded-xl bg-indigo-50 dark:bg-indigo-950/35 border border-indigo-300 dark:border-indigo-700/60 font-mono text-xs">
            <div className="flex items-center justify-between gap-3 mb-2">
              <div className="flex items-center gap-2 text-indigo-800 dark:text-indigo-300 font-semibold">
                <Loader2 className="w-4 h-4 animate-spin shrink-0" />
                <span>{syncStatusText}</span>
              </div>
              <span className="text-indigo-800 dark:text-indigo-400 font-bold shrink-0">
                {refreshStatus.completed_items}/{refreshStatus.total_items || '?'} ({progressPct}%)
              </span>
            </div>
            <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-900 overflow-hidden">
              <div
                className="h-full bg-indigo-500 dark:bg-indigo-400 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        )}

        {refreshStatus.status === 'completed' && refreshStatus.series_points_saved > 0 && (
          <div className="mb-5 px-4 py-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-300 dark:border-emerald-800/60 font-mono text-xs text-emerald-800 dark:text-emerald-300 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
              <span>{syncStatusText}</span>
            </div>
            <button
              type="button"
              onClick={() =>
                setRefreshStatus((prev) => ({ ...prev, status: 'idle', series_points_saved: 0 }))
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
              <TrendingUp className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0" />
              <span>{emptyPromptText}</span>
            </div>
            <button
              type="button"
              onClick={() => handleSync(true)}
              className="px-3.5 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white font-semibold shrink-0 transition-colors"
            >
              {t('立即同步 SEC 官方真实数据', 'Sync Official SEC Data Now')}
            </button>
          </div>
        )}

        {/* Error State */}
        {resolvedError && (
          <div className="p-5 rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-300 dark:border-rose-800/60 text-rose-800 dark:text-rose-300 font-mono text-xs mb-6">
            <div className="flex items-center gap-2 font-bold mb-1">
              <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
              {t('指数估值 API 通信异常', 'Index Valuation API Communication Error')}
            </div>
            <p>{resolvedError}</p>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="py-24 text-center font-mono text-slate-600 dark:text-slate-400">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-indigo-600 dark:border-indigo-400 mb-3" />
            <p>{t('正在加载纳斯达克100 · 标普500 · 道琼斯30 估值走势面板...', 'Loading NDX · SPX · DJI Valuation Trends...')}</p>
          </div>
        )}

        {/* Main Content */}
        {!loading && data && (
          <>
            <IndexSummaryCards
              indices={data.indices}
              years={years}
              activeMetric={activeMetric}
              onSelectMetric={setActiveMetric}
              onInspectIndex={handleInspectIndex}
            />

            <ValuationChartsPanel
              indices={data.indices}
              charts={data.charts}
              basis={basis}
              years={years}
              activeMetric={activeMetric}
              onSelectMetric={setActiveMetric}
            />

            {mode === "point_in_time" && <ConstituentAuditTable
              activeIndex={auditIndex}
              onIndexChange={setAuditIndex}
              basis={basis}
              refreshToken={revision}
            />}

            {/* Footer Valuation Legend & Provenance Disclosure */}
            <div className="mt-8 pt-6 border-t border-terminal-border flex flex-wrap items-center justify-center gap-6 font-mono text-xs text-slate-600 dark:text-slate-400">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" />
                <span>{t('历史偏低 (<25% 分位)', 'Low (<25th Pct)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-sky-500" />
                <span>{t('历史合理 (25–75% 分位)', 'Fair (25–75th Pct)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-500" />
                <span>{t('历史偏高 (75–90% 分位)', 'Elevated (75–90th Pct)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-500" />
                <span>{t('历史极高 (≥90% 分位)', 'Extreme (≥90th Pct)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-slate-400 dark:bg-slate-600" />
                <span>{t('N/A (数据缺失或分母≤0 · 绝不伪造)', 'N/A (Missing or Denominator ≤ 0 · Zero Fabrication)')}</span>
              </div>
            </div>
          </>
        )}
      </main>

      <ValuationMethodologyModal
        isOpen={isMethodologyOpen}
        onClose={() => setIsMethodologyOpen(false)}
      />
    </div>
  );
}
