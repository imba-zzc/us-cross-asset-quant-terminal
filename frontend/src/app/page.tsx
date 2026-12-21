'use client';

import React, { useEffect, useState, useMemo, useCallback, useRef } from 'react';
import {
  DashboardResponse,
  PublicConfig,
  TickerSkewRecord,
} from '../types/dashboard';
import { ScreenerFilters } from '../types/analytics';
import {
  fetchAvailableDates,
  fetchDashboard,
  fetchPublicConfig,
  triggerRefresh,
} from '../lib/api';
import { Header, DashboardViewMode } from '../components/Header';
import { SummaryCards } from '../components/SummaryCards';
import {
  FilterBar,
  SectorOption,
  WatchlistGroup,
  EMPTY_SCREENER,
} from '../components/FilterBar';
import { TickerGrid } from '../components/TickerGrid';
import { UniverseMatrixView } from '../components/UniverseMatrixView';
import { DetailDrawer } from '../components/DetailDrawer';
import { MethodologyModal } from '../components/MethodologyModal';
import { useMarketRefresh } from '../components/MarketRefreshProvider';
import { RefreshProgress } from '../components/RefreshProgress';
import { ThemeToggle } from '../components/ThemeToggle';
import { LanguageToggle } from '../components/LanguageToggle';
import { useLanguage } from '../components/LanguageProvider';
import { APP_BRAND, localizeSector } from '../lib/i18n';
import { DailyMoversStrip } from '../components/DailyMoversStrip';
import { AdHocTickerModal } from '../components/AdHocTickerModal';
import { OptionCoverage } from '../components/OptionCoverage';
import { SettingsModal } from '../components/SettingsModal';
import { fetchWatchlistGroups, saveWatchlistGroupsApi } from '../lib/workspaceApi';
import { AlertTriangle, BellRing, KeyRound, X } from 'lucide-react';

const WATCHLIST_STORAGE_KEY = 'options-dashboard-watchlist';
const WATCHLIST_GROUPS_KEY = 'options-dashboard-watchlist-groups-v2';

const SECTOR_ORDER: { id: string; label: string }[] = [
  { id: 'mag7', label: 'Mag 7' },
  { id: 'ai_semis', label: 'AI & Semis' },
  { id: 'cloud_tech', label: 'Cloud & Tech' },
  { id: 'crypto_fintech', label: 'Crypto & Fintech' },
  { id: 'space_defense', label: 'Space & Defense' },
  { id: 'broad_etf', label: 'ETFs & Macro' },
  { id: 'value_health', label: 'Fin & Health' },
];

export default function DashboardPage() {
  const { locale, t } = useLanguage();
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [demoRequested, setForceMock] = useState(false);
  const forceMock = demoRequested || config?.provider?.plan === 'Demo';

  // View, Search, Filter, Screener, Sort
  const [viewMode, setViewMode] = useState<DashboardViewMode>('skew');
  const [search, setSearch] = useState('');
  const [activeFilter, setActiveFilter] = useState('all');
  const [activeSector, setActiveSector] = useState('all');
  const [sortBy, setSortBy] = useState('score_desc');
  const [showAlerts, setShowAlerts] = useState(true);
  const [screener, setScreener] = useState<ScreenerFilters>({ ...EMPTY_SCREENER });

  // Multi-Group Watchlist persisted in localStorage (with seamless migration from legacy key)
  const [watchlistGroups, setWatchlistGroups] = useState<WatchlistGroup[]>([
    { id: 'default', name: 'Default', symbols: [] },
  ]);
  const [activeGroupId, setActiveGroupId] = useState<string>('default');

  useEffect(() => {
    let active = true;
    fetchWatchlistGroups()
      .then((serverGroups) => {
        if (!active) return;
        const serverHasSymbols = serverGroups.some((g) => g.symbols && g.symbols.length > 0) || serverGroups.length > 1;
        if (serverHasSymbols) {
          setWatchlistGroups(serverGroups);
          return;
        }
        // Seamless one-time migration from legacy browser localStorage to SQLite
        try {
          const savedGroups = window.localStorage.getItem(WATCHLIST_GROUPS_KEY);
          if (savedGroups) {
            const parsed = JSON.parse(savedGroups);
            if (Array.isArray(parsed) && parsed.some((g: any) => (g?.symbols?.length ?? 0) > 0)) {
              setWatchlistGroups(parsed);
              saveWatchlistGroupsApi(parsed).catch(() => {});
              return;
            }
          }
          const legacy = window.localStorage.getItem(WATCHLIST_STORAGE_KEY);
          if (legacy) {
            const parsed = JSON.parse(legacy);
            if (Array.isArray(parsed) && parsed.length > 0) {
              const migrated = [{ id: 'default', name: 'Default', symbols: parsed }];
              setWatchlistGroups(migrated);
              saveWatchlistGroupsApi(migrated).catch(() => {});
              return;
            }
          }
        } catch {
          // ignore
        }
        if (serverGroups.length > 0) setWatchlistGroups(serverGroups);
      })
      .catch(() => {
        // Offline fallback to localStorage
        try {
          const savedGroups = window.localStorage.getItem(WATCHLIST_GROUPS_KEY);
          if (savedGroups) {
            const parsed = JSON.parse(savedGroups);
            if (Array.isArray(parsed) && parsed.length > 0) setWatchlistGroups(parsed);
          }
        } catch {
          // ignore
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const persistGroups = useCallback((next: WatchlistGroup[]) => {
    saveWatchlistGroupsApi(next).catch(() => {});
    try {
      window.localStorage.setItem(WATCHLIST_GROUPS_KEY, JSON.stringify(next));
      const def = next.find((g) => g.id === 'default');
      if (def) {
        window.localStorage.setItem(WATCHLIST_STORAGE_KEY, JSON.stringify(def.symbols));
      }
    } catch {
      // Ignore storage errors
    }
  }, []);

  const watchlist = useMemo(() => {
    const grp = watchlistGroups.find((g) => g.id === activeGroupId) || watchlistGroups[0];
    return new Set<string>(grp?.symbols || []);
  }, [watchlistGroups, activeGroupId]);

  const handleToggleWatchlist = useCallback(
    (symbol: string) => {
      setWatchlistGroups((prev) => {
        const next = prev.map((g) => {
          if (g.id !== activeGroupId) return g;
          const set = new Set(g.symbols);
          if (set.has(symbol)) set.delete(symbol);
          else set.add(symbol);
          return { ...g, symbols: Array.from(set) };
        });
        persistGroups(next);
        return next;
      });
    },
    [activeGroupId, persistGroups]
  );

  const handleCreateWatchlistGroup = useCallback(
    (name: string) => {
      const id = `grp_${Date.now()}`;
      setWatchlistGroups((prev) => {
        const next = [...prev, { id, name, symbols: [] }];
        persistGroups(next);
        return next;
      });
      setActiveGroupId(id);
      setActiveSector('watchlist');
    },
    [persistGroups]
  );

  const handleDeleteWatchlistGroup = useCallback(
    (id: string) => {
      if (id === 'default') return;
      setWatchlistGroups((prev) => {
        const next = prev.filter((g) => g.id !== id);
        persistGroups(next);
        return next;
      });
      setActiveGroupId('default');
    },
    [persistGroups]
  );

  const handleViewModeChange = (mode: DashboardViewMode) => {
    setViewMode(mode);
    setActiveFilter('all');
    if (mode === 'iv_rank') {
      setSortBy('iv_rank_desc');
    } else if (mode === 'skew') {
      setSortBy('score_desc');
    }
  };

  // Modals & Drawers
  const [selectedTicker, setSelectedTicker] = useState<TickerSkewRecord | null>(null);
  const [isMethodologyOpen, setIsMethodologyOpen] = useState(false);
  const [isAdHocOpen, setIsAdHocOpen] = useState(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);

  const { options, cds, earnings } = useMarketRefresh();
  const { refreshStatus, setRefreshStatus } = options;

  useEffect(() => {
    fetchPublicConfig().then(setConfig).catch(() => {});
  }, []);

  useEffect(() => {
    let active = true;
    fetchAvailableDates()
      .then((res) => { if (active) setAvailableDates(res.dates || []); })
      .catch(() => {});
    return () => { active = false; };
  }, [options.revision]);

  // A slow response started before a mode/date change must never replace the new snapshot.
  const dashboardRequest = useRef(0);
  const loadData = useCallback(
    async (mockFlag: boolean, dateStr?: string, signal?: AbortSignal) => {
      const request = ++dashboardRequest.current;
      try {
        setError(null);
        const res = await fetchDashboard(mockFlag, mockFlag ? undefined : dateStr || undefined, signal);
        if (request === dashboardRequest.current && !signal?.aborted) {
          setData(res);
        }
      } catch (err: any) {
        if (request !== dashboardRequest.current || err?.name === 'AbortError') return;
        console.error('Error fetching dashboard:', err);
        setError(err.message || 'Failed to connect to backend.');
      } finally {
        if (request === dashboardRequest.current && !signal?.aborted) setLoading(false);
      }
    },
    []
  );

  // Keep replay and demo views pinned during background updates.
  const marketRevision = forceMock ? options.revision : selectedDate ? 0
    : options.revision + cds.revision + earnings.revision;
  useEffect(() => {
    const controller = new AbortController();
    loadData(forceMock, selectedDate, controller.signal);
    return () => controller.abort();
  }, [forceMock, selectedDate, loadData, marketRevision]);

  // Support ?inspect=SYMBOL deep-link from /cds or /analytics without breaking static export
  useEffect(() => {
    if (!data?.items || data.items.length === 0) return;
    try {
      const params = new URLSearchParams(window.location.search);
      const inspectSym = params.get('inspect')?.trim().toUpperCase();
      if (inspectSym) {
        const match = data.items.find((r) => r.symbol.toUpperCase() === inspectSym);
        if (match) {
          setSelectedTicker(match);
          // Clean URL query once consumed so closing drawer doesn't re-open
          window.history.replaceState({}, '', window.location.pathname);
        }
      }
    } catch {
      // ignore
    }
  }, [data]);

  const handleRefresh = async () => {
    try {
      setError(null);
      const res = await triggerRefresh(undefined, forceMock);
      setRefreshStatus(res.progress);
    } catch (err: any) {
      setError(`Could not trigger refresh: ${err.message}`);
    }
  };

  const handleToggleMock = () => {
    setLoading(true);
    setSelectedTicker(null);
    setForceMock((prev) => !prev);
  };

  // Keep browser tab title synced with active language
  useEffect(() => {
    document.title = forceMock ? 'DEMO DATA · US Cross-Asset Quant Terminal' : t(
      '期权偏度与波动率 · 美股跨资产量化终端 | ThetaData Free EOD',
      'Options Volatility & Skew · US Cross-Asset Quant Terminal | ThetaData Free EOD'
    );
  }, [t, forceMock]);

  // Compute sector counts dynamically from items + config metadata
  const sectorOptions: SectorOption[] = useMemo(() => {
    if (!data?.items) return [];
    const countsBySector: Record<string, number> = {};
    data.items.forEach((item) => {
      const sec = item.sector || config?.ticker_metadata?.[item.symbol]?.sector;
      if (sec) countsBySector[sec] = (countsBySector[sec] || 0) + 1;
    });
    return SECTOR_ORDER.filter((s) => (countsBySector[s.id] || 0) > 0).map((s) => ({
      id: s.id,
      label: localizeSector(s.id, locale, s.label),
      count: countsBySector[s.id] || 0,
    }));
  }, [data, config, locale]);

  // Extreme regime alerts
  const extremeAlerts = useMemo(() => {
    if (!data?.items) return [];
    const skewHigh = config?.alerts?.skew_high ?? 90;
    const skewLow = config?.alerts?.skew_low ?? 10;
    const ivHigh = config?.alerts?.iv_high ?? 80;

    return data.items
      .filter((r) => r.status === 'valid')
      .map((r) => {
        const tags: string[] = [];
        if (r.skew_score != null && r.skew_score >= skewHigh)
          tags.push(t(`偏度 ${Math.round(r.skew_score)}`, `Skew ${Math.round(r.skew_score)}`));
        else if (r.skew_score != null && r.skew_score <= skewLow)
          tags.push(t(`低偏度 ${Math.round(r.skew_score)}`, `Low Skew ${Math.round(r.skew_score)}`));
        if (r.iv_rank != null && r.iv_rank >= ivHigh) tags.push(`IVR ${Math.round(r.iv_rank)}`);
        if (r.term_slope_30_90 != null && r.term_slope_30_90 >= 5) {
          tags.push(t(`倒挂 +${r.term_slope_30_90.toFixed(1)}v`, `BWD +${r.term_slope_30_90.toFixed(1)}v`));
        }
        return { record: r, tags };
      })
      .filter((x) => x.tags.length > 0)
      .sort((a, b) => (b.record.skew_score ?? 0) - (a.record.skew_score ?? 0));
  }, [data, config, t]);

  // Filter, Screen, and Sort items
  const filteredRecords = useMemo(() => {
    if (!data || !data.items) return [];

    const parseOptNum = (s: string): number | null => {
      const t = s.trim();
      if (!t) return null;
      const n = Number(t);
      return Number.isFinite(n) ? n : null;
    };
    const skMin = parseOptNum(screener.skewMin);
    const skMax = parseOptNum(screener.skewMax);
    const ivMin = parseOptNum(screener.ivMin);
    const ivMax = parseOptNum(screener.ivMax);
    const vrpMin = parseOptNum(screener.vrpMin);
    const vrpMax = parseOptNum(screener.vrpMax);
    const tMin = parseOptNum(screener.termMin);
    const tMax = parseOptNum(screener.termMax);

    return data.items
      .filter((item) => {
        if (search.trim() && !item.symbol.toUpperCase().includes(search.trim().toUpperCase())) {
          return false;
        }

        if (activeSector === 'watchlist') {
          if (!watchlist.has(item.symbol)) return false;
        } else if (activeSector !== 'all') {
          const sec = item.sector || config?.ticker_metadata?.[item.symbol]?.sector;
          if (sec !== activeSector) return false;
        }

        if (viewMode === 'iv_rank') {
          if (activeFilter === 'high' && item.iv_classification !== 'high') return false;
          if (activeFilter === 'neutral' && item.iv_classification !== 'neutral') return false;
          if (activeFilter === 'low' && item.iv_classification !== 'low') return false;
          if (activeFilter === 'unavailable' && item.iv_classification !== 'unavailable') return false;
        } else {
          if (activeFilter === 'high' && item.classification !== 'high') return false;
          if (activeFilter === 'balanced' && item.classification !== 'balanced') return false;
          if (activeFilter === 'low' && item.classification !== 'low') return false;
          if (activeFilter === 'unavailable' && item.classification !== 'unavailable') return false;
        }

        // Multi-factor Quantitative Screener rules
        if (skMin !== null && (item.skew_score == null || item.skew_score < skMin)) return false;
        if (skMax !== null && (item.skew_score == null || item.skew_score > skMax)) return false;
        if (ivMin !== null && (item.iv_rank == null || item.iv_rank < ivMin)) return false;
        if (ivMax !== null && (item.iv_rank == null || item.iv_rank > ivMax)) return false;
        if (vrpMin !== null && (item.vrp_vol_points == null || item.vrp_vol_points < vrpMin)) return false;
        if (vrpMax !== null && (item.vrp_vol_points == null || item.vrp_vol_points > vrpMax)) return false;
        if (tMin !== null && (item.term_slope_30_90 == null || item.term_slope_30_90 < tMin)) return false;
        if (tMax !== null && (item.term_slope_30_90 == null || item.term_slope_30_90 > tMax)) return false;
        const exclEarn = parseOptNum(screener.excludeEarningsDays || '');
        if (exclEarn !== null && item.days_to_earnings != null && item.days_to_earnings >= 0 && item.days_to_earnings <= exclEarn) {
          return false;
        }
        if (screener.regimeShiftOnly && !item.regime_shifted) return false;
        if (screener.cdsOnly && item.cds_5y_bps == null) return false;

        return true;
      })
      .sort((a, b) => {
        const descCmp = (av?: number | null, bv?: number | null) => {
          const x = av ?? -99999;
          const y = bv ?? -99999;
          return x === y ? a.symbol.localeCompare(b.symbol) : y - x;
        };
        const ascCmp = (av?: number | null, bv?: number | null) => {
          const x = av ?? 99999;
          const y = bv ?? 99999;
          return x === y ? a.symbol.localeCompare(b.symbol) : x - y;
        };

        switch (sortBy) {
          case 'iv_rank_desc':
            return descCmp(a.iv_rank, b.iv_rank);
          case 'iv_rank_asc':
            return ascCmp(a.iv_rank, b.iv_rank);
          case 'iv_chg1d_desc':
            return descCmp(a.iv_rank_chg_1d, b.iv_rank_chg_1d);
          case 'atm_iv_desc':
            return descCmp(a.atm_iv, b.atm_iv);
          case 'atm_iv_asc':
            return ascCmp(a.atm_iv, b.atm_iv);
          case 'vrp_desc':
            return descCmp(a.vrp_vol_points, b.vrp_vol_points);
          case 'butterfly_desc':
            return descCmp(a.butterfly_25d_vol_points, b.butterfly_25d_vol_points);
          case 'norm_skew_desc':
            return descCmp(a.normalized_skew, b.normalized_skew);
          case 'implied_move_desc':
            return descCmp(a.implied_move_pct, b.implied_move_pct);
          case 'term_desc':
            return descCmp(a.term_slope_30_90, b.term_slope_30_90);
          case 'skew_chg1d_desc':
            return descCmp(a.skew_score_chg_1d, b.skew_score_chg_1d);
          case 'skew_chg5d_desc':
            return descCmp(a.skew_score_chg_5d, b.skew_score_chg_5d);
          case 'score_desc':
            return descCmp(a.skew_score, b.skew_score);
          case 'score_asc':
            return ascCmp(a.skew_score, b.skew_score);
          case 'raw_desc':
            return descCmp(a.raw_put_skew_vol_points, b.raw_put_skew_vol_points);
          case 'raw_asc':
            return ascCmp(a.raw_put_skew_vol_points, b.raw_put_skew_vol_points);
          case 'ticker_asc':
            return a.symbol.localeCompare(b.symbol);
          default:
            return 0;
        }
      });
  }, [data, search, activeFilter, activeSector, sortBy, viewMode, watchlist, config, screener]);

  const counts = useMemo(() => {
    if (!data || !data.items) {
      return { all: 0, high: 0, balanced: 0, low: 0, unavailable: 0 };
    }
    if (viewMode === 'iv_rank') {
      return {
        all: data.items.length,
        high: data.summary.iv_high ?? 0,
        balanced: data.summary.iv_neutral ?? 0,
        low: data.summary.iv_low ?? 0,
        unavailable: data.summary.iv_unavailable ?? data.summary.unavailable,
      };
    }
    return {
      all: data.items.length,
      high: data.summary.high,
      balanced: data.summary.balanced,
      low: data.summary.low,
      unavailable: data.summary.unavailable,
    };
  }, [data, viewMode]);

  // Support ?symbol=XXX deep-link (e.g. from Ctrl+K Command Palette or CDS/Analytics links)
  useEffect(() => {
    if (!data?.items?.length) return;
    try {
      const params = new URLSearchParams(window.location.search);
      const sym = params.get('symbol')?.trim().toUpperCase();
      if (sym) {
        const found = data.items.find((r) => r.symbol.toUpperCase() === sym);
        if (found) setSelectedTicker(found);
      }
      if (params.get('openSettings') === '1') {
        setIsSettingsOpen(true);
      }
    } catch {
      // ignore
    }
  }, [data]);

  const skewLowMax = config?.score_thresholds?.low_max ?? 25;
  const skewHighMin = config?.score_thresholds?.high_min ?? 80;
  const ivLowMax = config?.iv_rank_thresholds?.low_max ?? 30;
  const ivHighMin = config?.iv_rank_thresholds?.high_min ?? 60;

  return (
    <div className="min-h-screen flex flex-col bg-terminal-bg pb-12 transition-colors duration-200">
      {data ? (
        <Header
          provider={data.provider}
          valuationDate={data.valuation_date}
          latestDate={availableDates[0] || null}
          availableDates={availableDates}
          selectedDate={selectedDate}
          onSelectDate={(date) => {
            const next = date === availableDates[0] ? '' : date;
            if (next === selectedDate) return;
            setLoading(true);
            setSelectedTicker(null);
            setSelectedDate(next);
          }}
          isStale={data.is_stale}
          onRefresh={handleRefresh}
          onOpenMethodology={() => setIsMethodologyOpen(true)}
          onOpenAdHoc={() => setIsAdHocOpen(true)}
          onOpenSettings={() => setIsSettingsOpen(true)}
          refreshStatus={refreshStatus}
          forceMock={forceMock}
          onToggleMock={handleToggleMock}
          viewMode={viewMode}
          onViewModeChange={handleViewModeChange}
          config={config}
        />
      ) : (
        <header className="border-b border-terminal-border bg-terminal-bg/90 backdrop-blur sticky top-0 z-30 px-6 py-4">
          <div className="max-w-[1600px] mx-auto flex items-center justify-between gap-4">
            <div>
              <div className="text-[10px] font-mono font-bold uppercase tracking-[0.16em] text-sky-700 dark:text-sky-400 mb-0.5">
                {APP_BRAND[locale].name}
              </div>
              <h1 className="text-xl md:text-2xl font-bold tracking-wider uppercase text-slate-900 dark:text-slate-100">
                {t('期权 Put/Call IV 偏度雷达', 'Options Put/Call I.V. Skew Radar')}
              </h1>
            </div>
            <div className="flex items-center gap-2">
              <LanguageToggle />
              <ThemeToggle />
            </div>
          </div>
        </header>
      )}

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 md:px-6 mt-4">
        {!loading && !forceMock && data?.coverage && <OptionCoverage stats={data.coverage} replay={!!selectedDate} />}
        {/* API Key Not Configured / Empty DB Notice */}
        {!loading && refreshStatus.status !== 'running' && data && !forceMock && (config?.is_configured === false || data.items.length === 0) && (
          <div className="mb-6 p-4 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-800/80 font-mono text-xs flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-amber-900 dark:text-amber-200">
            <div className="flex items-center gap-3">
              <KeyRound className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0" />
              <div>
                <strong className="text-amber-950 dark:text-white">{t('数据提示：', 'Data Notice:')}</strong>
                <span className="ml-1 text-amber-800 dark:text-amber-300/90">
                  {config?.is_configured === false
                    ? t('未配置 ThetaData 凭据，无法更新期权行情。', 'Configure ThetaData credentials to update options.')
                    : t('本地还没有可用的期权收盘数据。', 'No options EOD observations are cached yet.')}
                </span>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {!forceMock && (
                <button
                  type="button"
                  onClick={handleToggleMock}
                  className="px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-white font-medium transition-colors"
                >
                  {t('加载演示数据 (Mock)', 'Load Demo Mock Universe')}
                </button>
              )}
              {config?.is_configured && !forceMock && (
                <button
                  type="button"
                  onClick={handleRefresh}
                  className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium transition-colors"
                >
                  {t('立即刷新 EOD', 'Refresh EOD Now')}
                </button>
              )}
            </div>
          </div>
        )}

        {/* Refresh Progress Indicator */}
        <RefreshProgress
          status={refreshStatus}
          onDismiss={() =>
            setRefreshStatus((prev) => ({ ...prev, status: 'idle', error: null }))
          }
        />

        {/* Inline Dismissible Error State */}
        {error && (
          <div className="p-5 rounded-lg bg-rose-50 dark:bg-rose-950/30 border border-rose-300 dark:border-rose-800/60 text-rose-800 dark:text-rose-300 font-mono text-xs mb-6 flex items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2 font-bold mb-1">
                <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
                {t('后端通信异常', 'Backend Communication Error')}
              </div>
              <p>{error}</p>
            </div>
            <button
              type="button"
              onClick={() => setError(null)}
              aria-label={t('关闭错误提示', 'Dismiss error')}
              className="p-1 rounded hover:bg-rose-200/60 dark:hover:bg-rose-900/50"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Extreme Regime Alerts Strip */}
        {!loading && data && showAlerts && extremeAlerts.length > 0 && (
          <div className="mb-4 px-4 py-2.5 rounded-lg bg-rose-50/70 dark:bg-rose-950/20 border border-rose-200 dark:border-rose-900/50 font-mono text-xs flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="flex items-center gap-1.5 font-bold text-rose-700 dark:text-rose-400 shrink-0">
                <BellRing className="w-3.5 h-3.5" />
                {t(`极端状态预警 (${extremeAlerts.length}):`, `EXTREME REGIMES (${extremeAlerts.length}):`)}
              </span>
              {extremeAlerts.slice(0, 8).map(({ record, tags }) => (
                <button
                  key={record.symbol}
                  type="button"
                  onClick={() => setSelectedTicker(record)}
                  className="px-2 py-0.5 rounded bg-white dark:bg-[#0b1222] border border-rose-200 dark:border-rose-800/60 hover:border-rose-500 text-slate-800 dark:text-slate-200 transition-colors"
                >
                  <strong className="text-rose-700 dark:text-rose-300">{record.symbol}</strong>{' '}
                  <span className="text-[11px] text-slate-500 dark:text-slate-400">
                    ({tags.join(' · ')})
                  </span>
                </button>
              ))}
              {extremeAlerts.length > 8 && (
                <span className="text-[11px] text-slate-500">
                  {t(`另有 +${extremeAlerts.length - 8} 个`, `+${extremeAlerts.length - 8} more`)}
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => setShowAlerts(false)}
              aria-label={t('关闭预警条', 'Dismiss alerts')}
              className="text-slate-400 hover:text-slate-800 dark:hover:text-white shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Loading State */}
        {loading && (
          <div className="py-24 text-center font-mono text-slate-600 dark:text-slate-400">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-sky-600 dark:border-sky-400 mb-3" />
            <p>{t('正在加载美股期权偏度股票池...', 'Loading Options Skew Universe...')}</p>
          </div>
        )}

        {/* Loaded Content */}
        {!loading && data && (
          <>
            {viewMode !== 'matrix' && (
              <SummaryCards
                summary={data.summary}
                activeFilter={activeFilter}
                onSelectFilter={setActiveFilter}
                viewMode={viewMode}
                config={config}
              />
            )}

            {!forceMock && (
              <DailyMoversStrip
                records={data.items}
                onSelectTicker={(r) => setSelectedTicker(r)}
              />
            )}

            <FilterBar
              search={search}
              onSearchChange={setSearch}
              activeFilter={activeFilter}
              onFilterChange={setActiveFilter}
              sortBy={sortBy}
              onSortChange={setSortBy}
              counts={counts}
              viewMode={viewMode}
              sectors={sectorOptions}
              activeSector={activeSector}
              onSectorChange={setActiveSector}
              watchlistCount={watchlist.size}
              watchlistGroups={watchlistGroups}
              activeWatchlistGroupId={activeGroupId}
              onSelectWatchlistGroup={setActiveGroupId}
              onCreateWatchlistGroup={handleCreateWatchlistGroup}
              onDeleteWatchlistGroup={handleDeleteWatchlistGroup}
              screener={screener}
              onScreenerChange={setScreener}
            />

            {viewMode === 'matrix' ? (
              <UniverseMatrixView
                records={filteredRecords}
                onSelectTicker={(r) => setSelectedTicker(r)}
                skewLowMax={skewLowMax}
                skewHighMin={skewHighMin}
                ivLowMax={ivLowMax}
                ivHighMin={ivHighMin}
                watchlist={watchlist}
                valuationDate={data.valuation_date}
                forceMock={forceMock}
              />
            ) : (
              <TickerGrid
                records={filteredRecords}
                onSelectTicker={(r) => setSelectedTicker(r)}
                viewMode={viewMode}
                scoreMethod={data.skew_score_method}
                ivLowMax={ivLowMax}
                ivHighMin={ivHighMin}
                watchlist={watchlist}
                onToggleWatchlist={handleToggleWatchlist}
              />
            )}

            {/* Dynamic Bottom Legend */}
            {viewMode === 'iv_rank' ? (
              <div className="mt-12 pt-6 border-t border-terminal-border flex flex-wrap items-center justify-center gap-6 font-mono text-xs text-slate-600 dark:text-slate-400">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-rose-500 shadow-sm shadow-rose-500/50" />
                  <span>{t(`高波动区 (IV Rank ≥ ${ivHighMin})`, `High Vol Zone (IV Rank ≥ ${ivHighMin})`)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-500 dark:bg-amber-400 shadow-sm shadow-amber-500/40" />
                  <span>{t(`中性区 (${ivLowMax} ≤ IV Rank < ${ivHighMin})`, `Neutral Zone (${ivLowMax} ≤ IV Rank < ${ivHighMin})`)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-cyan-600 dark:bg-cyan-400 shadow-sm shadow-cyan-500/40" />
                  <span>{t(`低波动区 (IV Rank < ${ivLowMax})`, `Low Vol Zone (IV Rank < ${ivLowMax})`)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-slate-400 dark:bg-slate-600" />
                  <span>{t('不可用 / 数据缺失 (N/A)', 'Unavailable / Data Absent')}</span>
                </div>
              </div>
            ) : (
              <div className="mt-12 pt-6 border-t border-terminal-border flex flex-wrap items-center justify-center gap-6 font-mono text-xs text-slate-600 dark:text-slate-400">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-rose-500 shadow-sm shadow-rose-500/50" />
                  <span>{t(`高看跌偏度 (分位 ≥ ${skewHighMin})`, `High Put Skew (Rank ≥ ${skewHighMin})`)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-sky-500 dark:bg-sky-400 shadow-sm shadow-sky-500/40" />
                  <span>{t(`平衡偏度 (${skewLowMax} < 分位 < ${skewHighMin})`, `Balanced Skew (${skewLowMax} < Rank < ${skewHighMin})`)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 shadow-sm shadow-emerald-500/50" />
                  <span>{t(`低看跌偏度 (分位 ≤ ${skewLowMax})`, `Low Put Skew (Rank ≤ ${skewLowMax})`)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-slate-400 dark:bg-slate-600" />
                  <span>{t('不可用 / 数据缺失 (N/A)', 'Unavailable / Data Absent')}</span>
                </div>
              </div>
            )}
          </>
        )}
      </main>

      <DetailDrawer
        record={selectedTicker}
        onClose={() => setSelectedTicker(null)}
        config={config}
        isWatchlisted={selectedTicker ? watchlist.has(selectedTicker.symbol) : false}
        onToggleWatchlist={handleToggleWatchlist}
      />

      <MethodologyModal
        isOpen={isMethodologyOpen}
        onClose={() => setIsMethodologyOpen(false)}
        config={config}
      />

      <AdHocTickerModal
        isOpen={isAdHocOpen}
        onClose={() => setIsAdHocOpen(false)}
        valuationDate={data?.valuation_date}
        forceMock={forceMock}
        onResultReady={(rec, added) => {
          setSelectedTicker(rec);
          if (added) {
            loadData(forceMock, selectedDate);
            fetchPublicConfig().then(setConfig).catch(() => {});
          }
        }}
      />

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        config={config}
        onConfigUpdated={(nextCfg) => {
          setSelectedTicker(null);
          setLoading(true);
          setData(null);
          setConfig(nextCfg);
          loadData(forceMock, selectedDate);
        }}
      />
    </div>
  );
}
