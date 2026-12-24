'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, BellRing, CheckCircle2, Loader2, ShieldAlert, X } from 'lucide-react';
import {
  CdsDashboardResponse,
  CdsEntityOverview,
} from '../../types/cds';
import {
  fetchCdsDashboard,
  triggerCdsRefresh,
} from '../../lib/cdsApi';
import { CdsHeader } from '../../components/cds/CdsHeader';
import { CdsSummaryBar } from '../../components/cds/CdsSummaryBar';
import { CdsTrendChart, ScaleMode } from '../../components/cds/CdsTrendChart';
import { CdsEntityTable } from '../../components/cds/CdsEntityTable';
import { CdsAuditDrawer } from '../../components/cds/CdsAuditDrawer';
import { CdsMethodologyModal } from '../../components/cds/CdsMethodologyModal';
import { useMarketRefresh } from '../../components/MarketRefreshProvider';
import { useLanguage } from '../../components/LanguageProvider';

const DEFAULT_SELECTED = ['CRWV', 'ORCL', 'NVDA', 'META', 'AMZN', 'GOOGL', 'MSFT'];

export default function CdsMonitorPage() {
  const { t } = useLanguage();
  const [data, setData] = useState<CdsDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Chart & Filter Controls
  const [lookbackDays, setLookbackDays] = useState<number>(365);
  const [syncDays, setSyncDays] = useState<number>(365);
  const [selectedSymbols, setSelectedSymbols] = useState<string[]>(DEFAULT_SELECTED);
  const [scaleMode, setScaleMode] = useState<ScaleMode>('dual');

  // Table Controls
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [search, setSearch] = useState<string>('');
  const [sortBy, setSortBy] = useState<string>('spread_desc');

  // Modals / Drawer
  const [inspectedEntity, setInspectedEntity] = useState<CdsEntityOverview | null>(null);
  const [isMethodologyOpen, setIsMethodologyOpen] = useState(false);
  const [showAlerts, setShowAlerts] = useState(true);

  // Background Sync Progress
  const { refreshStatus, setRefreshStatus, revision } = useMarketRefresh().cds;

  const loadDashboard = useCallback(async (days: number, signal: AbortSignal) => {
    try {
      setError(null);
      const res = await fetchCdsDashboard(days, signal);
      if (!signal.aborted) setData(res);
    } catch (err: any) {
      if (signal.aborted) return;
      console.error('Failed to fetch CDS dashboard:', err);
      setError(err.message || 'Failed to load CDS dashboard from backend.');
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    document.title = t(
      '5Y CDS 信用监控 · 美股跨资产数据看板 | DTCC SEC SBSDR',
      '5Y CDS Monitor · US Cross-Asset Market Monitor | DTCC SEC SBSDR'
    );
  }, [t]);

  useEffect(() => {
    const controller = new AbortController();
    loadDashboard(lookbackDays, controller.signal);
    return () => controller.abort();
  }, [loadDashboard, lookbackDays, revision]);

  const handleSync = async (days: number, forceRecompute: boolean = false) => {
    try {
      const res = await triggerCdsRefresh(days, forceRecompute);
      setRefreshStatus(res.progress);
    } catch (err: any) {
      setError(`Could not trigger DTCC sync: ${err.message}`);
    }
  };

  // Support ?inspect=SYMBOL deep-link from Options DetailDrawer or cross-asset views
  useEffect(() => {
    if (!data?.entities || data.entities.length === 0) return;
    try {
      const params = new URLSearchParams(window.location.search);
      const sym = params.get('inspect')?.trim().toUpperCase();
      if (sym) {
        const match = data.entities.find((e) => e.symbol.toUpperCase() === sym);
        if (match) {
          setInspectedEntity(match);
          window.history.replaceState({}, '', window.location.pathname);
        }
      }
    } catch {
      // ignore
    }
  }, [data]);

  const handleLookbackChange = (days: number) => {
    setLookbackDays(days);
    if (days > 0) setSyncDays(days);
  };

  const handleToggleSymbol = (symbol: string) => {
    setSelectedSymbols((prev) =>
      prev.includes(symbol) ? prev.filter((s) => s !== symbol) : [...prev, symbol]
    );
  };

  const progressPct =
    refreshStatus.total_days > 0
      ? Math.min(100, Math.round((refreshStatus.completed_days / refreshStatus.total_days) * 100))
      : 0;

  const creditAlerts = useMemo(() => {
    if (!data?.entities) return [];
    return data.entities
      .filter(
        (e) =>
          e.category !== 'benchmark' &&
          e.status !== 'unavailable' &&
          ((e.change_5d_bps != null && e.change_5d_bps >= 15) ||
            (e.change_30d_bps != null && e.change_30d_bps >= 25) ||
            Boolean(e.is_curve_inverted))
      )
      .sort((a, b) => (b.change_30d_bps ?? 0) - (a.change_30d_bps ?? 0));
  }, [data]);

  return (
    <div className="min-h-screen flex flex-col bg-terminal-bg pb-12 transition-colors duration-200">
      <CdsHeader
        metadata={data?.metadata}
        asOfDate={data?.as_of_date}
        onSync={handleSync}
        onOpenMethodology={() => setIsMethodologyOpen(true)}
        refreshStatus={refreshStatus}
        syncDays={syncDays}
        onSyncDaysChange={setSyncDays}
        lookbackDays={lookbackDays}
      />

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 md:px-6 mt-5">
        {/* Sync Progress Banner */}
        {refreshStatus.status === 'running' && (
          <div className="mb-5 p-4 rounded-xl bg-sky-50 dark:bg-sky-950/35 border border-sky-300 dark:border-sky-700/60 font-mono text-xs">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2 text-sky-700 dark:text-sky-300 font-semibold">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>{refreshStatus.status_message}</span>
              </div>
              <span className="text-sky-700 dark:text-sky-400 font-bold">
                {refreshStatus.completed_days}/{refreshStatus.total_days} {t('天', 'days')} ({progressPct}%)
              </span>
            </div>
            <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-900 overflow-hidden">
              <div
                className="h-full bg-sky-500 dark:bg-sky-400 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        )}

        {refreshStatus.status === 'completed' && refreshStatus.observations_saved > 0 && (
          <div className="mb-5 px-4 py-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-300 dark:border-emerald-800/60 font-mono text-xs text-emerald-800 dark:text-emerald-300 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              <span>{refreshStatus.status_message}</span>
            </div>
            <button
              onClick={() =>
                setRefreshStatus((prev) => ({ ...prev, status: 'idle', observations_saved: 0 }))
              }
              className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white text-[13px]"
            >
              {t('关闭', 'DISMISS')}
            </button>
          </div>
        )}

        {refreshStatus.status === 'error' && (
          <div className="mb-5 px-4 py-3 rounded-lg bg-rose-50 dark:bg-rose-950/35 border border-rose-300 dark:border-rose-800/60 font-mono text-xs text-rose-800 dark:text-rose-300 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" />
              <span>{refreshStatus.error || refreshStatus.status_message}</span>
            </div>
            <button
              type="button"
              onClick={() =>
                setRefreshStatus((prev) => ({ ...prev, status: 'idle', error: null }))
              }
              className="text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white text-[13px] shrink-0"
            >
              {t('关闭', 'DISMISS')}
            </button>
          </div>
        )}

        {/* Extreme Credit Widening Alerts Strip */}
        {!loading && data && showAlerts && creditAlerts.length > 0 && (
          <div className="mb-5 px-4 py-2.5 rounded-lg bg-rose-50/70 dark:bg-rose-950/20 border border-rose-200 dark:border-rose-900/50 font-mono text-xs flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="flex items-center gap-1.5 font-bold text-rose-700 dark:text-rose-400 shrink-0">
                <BellRing className="w-3.5 h-3.5" />
                {t(`信用利差走阔预警 (${creditAlerts.length}):`, `WIDENING ALERTS (${creditAlerts.length}):`)}
              </span>
              {creditAlerts.map((ent) => (
                <button
                  key={ent.symbol}
                  type="button"
                  onClick={() => setInspectedEntity(ent)}
                  className="px-2 py-0.5 rounded bg-white dark:bg-[#0b1222] border border-rose-200 dark:border-rose-800/60 hover:border-rose-500 text-slate-800 dark:text-slate-200 transition-colors"
                >
                  <strong className="text-rose-700 dark:text-rose-300">{ent.symbol}</strong>{' '}
                  <span className="text-[11px] text-slate-500 dark:text-slate-400">
                    {ent.change_30d_bps != null && ent.change_30d_bps >= 25
                      ? `30D +${ent.change_30d_bps.toFixed(0)}bp`
                      : ent.change_5d_bps != null
                      ? `5D +${ent.change_5d_bps.toFixed(0)}bp`
                      : ''}
                  </span>
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => setShowAlerts(false)}
              aria-label={t('关闭预警条', 'Dismiss widening alerts')}
              className="text-slate-400 hover:text-slate-800 dark:hover:text-white shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Empty DB Notice */}
        {refreshStatus.status !== 'running' && data?.status_message && (
          <div className="mb-5 p-4 rounded-xl bg-amber-50 dark:bg-amber-950/35 border border-amber-300 dark:border-amber-800/70 font-mono text-xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-amber-900 dark:text-amber-200">
            <div className="flex items-center gap-3">
              <ShieldAlert className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0" />
              <span>{data.status_message}</span>
            </div>
            <button
              onClick={() => handleSync(syncDays)}
              className="px-3.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-semibold shrink-0 transition-colors"
            >
              {t(`立即同步 DTCC (${syncDays}天)`, `Sync DTCC Now (${syncDays}D)`)}
            </button>
          </div>
        )}

        {/* Error State */}
        {error && (
          <div className="p-5 rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-300 dark:border-rose-800/60 text-rose-800 dark:text-rose-300 font-mono text-xs mb-6">
            <div className="flex items-center gap-2 font-bold mb-1">
              <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
              {t('CDS 接口通信异常', 'CDS API Communication Error')}
            </div>
            <p>{error}</p>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="py-24 text-center font-mono text-slate-600 dark:text-slate-400">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-sky-600 dark:border-sky-400 mb-3" />
            <p>{t('正在加载 DTCC 科技巨头与新云 5Y CDS 利差数据...', 'Loading DTCC Big Tech & Neocloud CDS Spreads...')}</p>
          </div>
        )}

        {/* Main Dashboard Body */}
        {!loading && data && (
          <>
            <CdsSummaryBar
              summary={data.summary}
              entities={data.entities}
              onSelectCategory={(cat) => setCategoryFilter(cat)}
            />

            <CdsTrendChart
              entities={data.entities}
              series={data.series}
              basisSeries={data.basis_series || []}
              selectedSymbols={selectedSymbols}
              onToggleSymbol={handleToggleSymbol}
              onApplyPreset={setSelectedSymbols}
              scaleMode={scaleMode}
              onScaleModeChange={setScaleMode}
              lookbackDays={lookbackDays}
              onLookbackChange={handleLookbackChange}
              onSelectEntityForAudit={(ent) => setInspectedEntity(ent)}
            />

            <CdsEntityTable
              entities={data.entities}
              selectedChartSymbols={selectedSymbols}
              onToggleChartSymbol={handleToggleSymbol}
              onInspectEntity={(ent) => setInspectedEntity(ent)}
              categoryFilter={categoryFilter}
              onCategoryFilterChange={setCategoryFilter}
              search={search}
              onSearchChange={setSearch}
              sortBy={sortBy}
              onSortChange={setSortBy}
            />

            {/* Footer Attribution & Risk Tier Legend */}
            <div className="mt-10 pt-6 border-t border-terminal-border flex flex-wrap items-center justify-center gap-6 font-mono text-xs text-slate-600 dark:text-slate-400">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 dark:bg-emerald-400" />
                <span>{t('紧致投资级 (< 80 bps)', 'Tight IG (< 80 bps)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-sky-500 dark:bg-sky-300" />
                <span>{t('核心投资级 (80 – 149 bps)', 'Core IG (80 – 149 bps)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-orange-500 dark:bg-orange-400" />
                <span>{t('偏高 / 跨级信用 (150 – 499 bps)', 'Elevated / Crossover (150 – 499 bps)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-500 dark:bg-rose-400" />
                <span>{t('高收益 / 承压警示 (≥ 500 bps)', 'High Yield / Stressed (≥ 500 bps)')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full bg-slate-400 dark:bg-slate-600" />
                <span>{t('N/A (无活跃 5Y 单名 CDS 市场)', 'N/A (No Active 5Y Single-Name CDS)')}</span>
              </div>
            </div>
          </>
        )}
      </main>

      <CdsAuditDrawer
        entity={data?.entities.find((row) => row.symbol === inspectedEntity?.symbol) ?? inspectedEntity}
        lookbackDays={lookbackDays}
        onClose={() => setInspectedEntity(null)}
      />

      <CdsMethodologyModal
        isOpen={isMethodologyOpen}
        onClose={() => setIsMethodologyOpen(false)}
      />
    </div>
  );
}
