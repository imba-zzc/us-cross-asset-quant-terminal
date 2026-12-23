import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  X,
  Activity,
  Info,
  AlertTriangle,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  Star,
  ShieldAlert,
  ExternalLink,
  Flag,
  Plus,
  Trash2,
  Waves,
  Calculator,
  Calendar,
  Loader2,
  Sparkles,
} from 'lucide-react';
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  LineChart,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';
import { TickerSkewRecord, HistoricalSkewPoint, PublicConfig, SmilePoint } from '../types/dashboard';
import { EventAnnotation } from '../types/analytics';
import { fetchTickerDetail, fetchTickerHistory } from '../lib/api';
import { createAnnotation, deleteAnnotation, fetchAnnotations } from '../lib/analyticsApi';
import { fetchMultiTenorTermStructure } from '../lib/workspaceApi';
import { JointMatrixCard } from './JointMatrixCard';
import { StrategySandboxPanel } from './StrategySandboxPanel';
import { useTheme } from './ThemeProvider';
import { useLanguage } from './LanguageProvider';
import { localizeRegimeShort, localizeSkewClass } from '../lib/i18n';

interface DetailDrawerProps {
  record: TickerSkewRecord | null;
  onClose: () => void;
  config?: PublicConfig | null;
  isWatchlisted?: boolean;
  onToggleWatchlist?: (symbol: string) => void;
}

type HistoryMetric = 'skew' | 'iv' | 'iv_rank' | 'term_slope' | 'vrp';

export const DetailDrawer: React.FC<DetailDrawerProps> = ({
  record,
  onClose,
  config,
  isWatchlisted = false,
  onToggleWatchlist,
}) => {
  const { theme } = useTheme();
  const { locale, t } = useLanguage();
  const isDark = theme === 'dark';

  const [comparisonDates, setComparisonDates] = useState<Record<string, string>>({});
  const [history, setHistory] = useState<HistoricalSkewPoint[]>([]);
  const [historyMessage, setHistoryMessage] = useState<string | null>(null);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [chartMetric, setChartMetric] = useState<HistoryMetric>('skew');
  const [overlaySpot, setOverlaySpot] = useState(false);
  const [showPutSources, setShowPutSources] = useState(false);
  const [showCallSources, setShowCallSources] = useState(false);

  // Event Annotations
  const [annotations, setAnnotations] = useState<EventAnnotation[]>([]);
  const [showAddAnn, setShowAddAnn] = useState(false);
  const [annDate, setAnnDate] = useState('');
  const [annLabel, setAnnLabel] = useState('');
  const [annCategory, setAnnCategory] = useState('earnings');

  // Enriched detail (Breeden-Litzenberger Tail PDF), On-Demand Multi-Tenor Term Curve & Strategy Sandbox
  const [fullRecord, setFullRecord] = useState<TickerSkewRecord | null>(null);
  const [showSandbox, setShowSandbox] = useState(false);
  const [termCurve, setTermCurve] = useState<Array<{ bucket: string; expiration: string; dte: number; atm_iv_pct: number; forward_vol_pct?: number | null; is_calendar_arb?: boolean }>>([]);
  const [loadingTermCurve, setLoadingTermCurve] = useState(false);
  const [termCurveErr, setTermCurveErr] = useState<string | null>(null);

  // Esc key to close
  useEffect(() => {
    if (!record) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [record, onClose]);

  // Load history + annotations with AbortController guard
  useEffect(() => {
    if (!record) return;
    setShowPutSources(false);
    setShowCallSources(false);
    setShowAddAnn(false);
    setShowSandbox(false);
    setFullRecord(record);
    setTermCurve([]);
    setTermCurveErr(null);
    setAnnDate(record.valuation_date || '');
    setLoadingHistory(true);
    const controller = new AbortController();

    fetchTickerDetail(record.symbol, record.valuation_date, record.provider?.toLowerCase().startsWith('mock'))
      .then((detailed) => {
        if (!controller.signal.aborted && detailed) setFullRecord(detailed);
      })
      .catch(() => {});

    setHistory([]);
    setHistoryMessage(null);
    setAnnotations([]);
    setComparisonDates({});
    if (record.provider?.toLowerCase().startsWith('mock')) {
      setLoadingHistory(false);
      return () => controller.abort();
    }
    fetchTickerHistory(record.symbol, controller.signal, record.valuation_date)
      .then((res) => {
        if (!controller.signal.aborted) {
          setComparisonDates(res.comparison_dates || {});
          setHistory(res.history || []);
          setHistoryMessage(res.message || null);
        }
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return;
        console.error('Failed to load history:', err);
        setHistory([]);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingHistory(false);
      });

    fetchAnnotations(record.symbol, true, controller.signal)
      .then((items) => {
        if (!controller.signal.aborted) setAnnotations(items);
      })
      .catch(() => {});

    return () => controller.abort();
  }, [record]);

  // Multi-date IV Smile comparison data (Today vs 5D ago vs 30D ago)
  const smileComparison = useMemo(() => {
    if (!record) return { data: [], todayDate: null, d5Date: null, d30Date: null, source: null };

    const todayPts = record.status === 'valid' ? record.smile_points || [] : [];
    const compare = (key: string) => history.find(h => h.valuation_date === comparisonDates[key]
      && h.smile_source === 'full_chain_smile');
    const h5 = compare('5d');
    const h30 = compare('21d');

    const bucketMap = new Map<
      number,
      { moneyness: number; today?: number; d5?: number; d30?: number; label?: string }
    >();

    const roundBucket = (m: number) => Math.round(m * 2) / 2; // 0.5% moneyness bin
    const insertPts = (pts: SmilePoint[] | undefined, field: 'today' | 'd5' | 'd30') => {
      if (!pts) return;
      pts.forEach((p) => {
        const key = roundBucket(p.moneyness_pct);
        const cur = bucketMap.get(key) || { moneyness: key, label: p.bucket || undefined };
        cur[field] = Number((p.iv * 100).toFixed(2));
        bucketMap.set(key, cur);
      });
    };

    insertPts(todayPts, 'today');
    insertPts(h5?.smile_points, 'd5');
    insertPts(h30?.smile_points, 'd30');

    const sorted = Array.from(bucketMap.values()).sort((a, b) => a.moneyness - b.moneyness);
    return {
      data: sorted,
      todayDate: record.valuation_date,
      d5Date: h5?.valuation_date || null,
      d30Date: h30?.valuation_date || null,
      source: record.smile_source ?? null,
    };
  }, [record, history, comparisonDates]);

  const historyChartData = useMemo(() => {
    return history.map((h) => ({
      ...h,
      atm_iv_pct: h.atm_iv != null ? Number((h.atm_iv * 100).toFixed(1)) : null,
      hv20_pct: h.hv20 != null ? Number((h.hv20 * 100).toFixed(1)) : null,
    }));
  }, [history]);

  const historyDateSet = useMemo(
    () => new Set(history.map((h) => h.valuation_date)),
    [history]
  );

  if (!record) return null;
  const activeRecord = fullRecord && fullRecord.symbol === record.symbol
    && fullRecord.valuation_date === record.valuation_date && fullRecord.provider === record.provider
    ? fullRecord : record;

  const method = activeRecord.term_method ?? 'single_expiry';
  const termInputs = activeRecord.term_inputs ?? [];
  const termLabel = method === 'single_expiry'
    ? t('单到期日', 'Single expiry') : t('恒定期限 · 总方差插值', 'Constant maturity · total variance');
  const termWeights = termInputs.map(leg =>
    `${leg.expiration} · ${leg.dte}D × ${(leg.weight * 100).toFixed(2)}%`
  ).join(' + ') || activeRecord.expiration || 'N/A';
  const termTooltip = [t('IV 为本地 BSM 估计', 'IV is a local BSM estimate'), termLabel, method, termWeights].join(' · ');

  const isDemo = activeRecord.provider?.toLowerCase().startsWith('mock');
  const sourceLabel = isDemo ? 'DEMO DATA' : 'THETADATA FREE EOD · 1-DAY DELAYED';

  const handleLoadTermCurve = async () => {
    setLoadingTermCurve(true);
    setTermCurveErr(null);
    try {
      const res = await fetchMultiTenorTermStructure(
        activeRecord.symbol,
        activeRecord.valuation_date,
        isDemo
      );
      if (res.error) setTermCurveErr(res.error);
      else if (res.warnings?.length) setTermCurveErr(res.warnings.join(' · '));
      setTermCurve(res.points || []);
    } catch (err: any) {
      setTermCurveErr(err?.message || 'Failed fetching multi-tenor curve');
    } finally {
      setLoadingTermCurve(false);
    }
  };

  const handleAddAnnotation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!annDate || !annLabel.trim()) return;
    try {
      const colorMap: Record<string, string> = {
        earnings: '#f59e0b',
        macro: '#38bdf8',
        debt: '#f43f5e',
        policy: '#a855f7',
        custom: '#10b981',
      };
      const created = await createAnnotation({
        event_date: annDate,
        scope: record.symbol,
        label: annLabel.trim(),
        category: annCategory,
        color: colorMap[annCategory] || '#f59e0b',
      });
      setAnnotations((prev) => [...prev, created]);
      setAnnLabel('');
      setShowAddAnn(false);
    } catch (err) {
      console.error('Failed adding annotation:', err);
    }
  };

  const handleRemoveAnnotation = async (id: number) => {
    try {
      await deleteAnnotation(id);
      setAnnotations((prev) => prev.filter((a) => a.id !== id));
    } catch (err) {
      console.error('Failed deleting annotation:', err);
    }
  };

  const rawVolStr =
    record.raw_put_skew_vol_points != null
      ? `${record.raw_put_skew_vol_points >= 0 ? '+' : ''}${record.raw_put_skew_vol_points.toFixed(1)} vol`
      : 'N/A';

  const classificationColor =
    record.classification === 'high'
      ? 'text-rose-700 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/80 border-rose-300 dark:border-rose-800'
      : record.classification === 'low'
      ? 'text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/80 border-emerald-300 dark:border-emerald-800'
      : record.classification === 'balanced'
      ? 'text-sky-700 dark:text-sky-400 bg-sky-50 dark:bg-sky-950/80 border-sky-300 dark:border-sky-800'
      : 'text-slate-600 dark:text-slate-400 bg-slate-100 dark:bg-slate-900 border-slate-300 dark:border-slate-700';

  const ivClassificationColor =
    record.iv_classification === 'high'
      ? 'text-rose-700 dark:text-rose-400 bg-rose-50 dark:bg-rose-950/80 border-rose-300 dark:border-rose-800'
      : record.iv_classification === 'neutral'
      ? 'text-amber-700 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/80 border-amber-300 dark:border-amber-800'
      : record.iv_classification === 'low'
      ? 'text-cyan-700 dark:text-cyan-400 bg-cyan-50 dark:bg-cyan-950/80 border-cyan-300 dark:border-cyan-800'
      : 'text-slate-600 dark:text-slate-400 bg-slate-100 dark:bg-slate-900 border-slate-300 dark:border-slate-700';

  const chartAccent =
    chartMetric === 'iv'
      ? isDark ? '#fbbf24' : '#d97706'
      : chartMetric === 'iv_rank'
      ? isDark ? '#22d3ee' : '#0891b2'
      : chartMetric === 'term_slope'
      ? isDark ? '#fb7185' : '#e11d48'
      : chartMetric === 'vrp'
      ? isDark ? '#34d399' : '#059669'
      : isDark ? '#38bdf8' : '#0284c7';

  const metricDataKey =
    chartMetric === 'iv'
      ? 'atm_iv_pct'
      : chartMetric === 'iv_rank'
      ? 'iv_rank'
      : chartMetric === 'term_slope'
      ? 'term_slope_30_90'
      : chartMetric === 'vrp'
      ? 'vrp_vol_points'
      : 'raw_put_skew_vol_points';

  const skewSource = record.skew_range_source === 'db_rolling_52w'
    ? t('滚动 52 周', 'Rolling 52W')
    : record.skew_range_source === 'config_baseline' ? t('校准基准', 'Baseline') : 'N/A';
  const rangeSourceLabel =
    record.range_source === 'db_rolling_52w'
      ? t('滚动 52 周实证数据库 (db_rolling_52w)', 'Empirical Rolling 52W DB')
      : record.range_source === 'config_baseline'
      ? t('校准基准区间 (config_baseline)', 'Calibrated Baseline')
      : 'N/A';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t(`${record.symbol} 期权偏度审计抽屉`, `${record.symbol} Options Skew Audit Drawer`)}
      onClick={onClose}
      className="fixed inset-0 z-50 overflow-hidden bg-slate-900/45 dark:bg-black/60 backdrop-blur-sm flex justify-end transition-opacity"
    >
      <div
        data-uqt-detail={record.symbol}
        data-date={record.valuation_date}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-3xl sm:max-w-4xl bg-white dark:bg-[#090e1a] border-l border-terminal-border h-full overflow-y-auto flex flex-col shadow-2xl"
      >
        {/* Drawer Header */}
        <div className="px-6 py-5 border-b border-terminal-border flex items-center justify-between sticky top-0 bg-white/95 dark:bg-[#090e1a]/95 backdrop-blur z-10">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-3xl font-bold font-mono text-slate-900 dark:text-white tracking-wider">
              {record.symbol}
            </h2>
            <span className="text-[11px] font-mono font-semibold text-sky-700 dark:text-cyan-300">
              {sourceLabel} · {t('本地 BSM 估算 IV / Δ', 'LOCAL BSM IV / Δ')}
            </span>
            {onToggleWatchlist && (
              <button
                type="button"
                onClick={() => onToggleWatchlist(record.symbol)}
                title={isWatchlisted ? t('移出自选股', 'Remove from Watchlist') : t('加入自选股', 'Add to Watchlist')}
                className={`p-1.5 rounded border transition-colors ${
                  isWatchlisted
                    ? 'bg-amber-50 dark:bg-amber-950/60 border-amber-400 text-amber-500'
                    : 'bg-slate-50 dark:bg-slate-900 border-terminal-border text-slate-400 hover:text-amber-500'
                }`}
              >
                <Star className={`w-4 h-4 ${isWatchlisted ? 'fill-current' : ''}`} />
              </button>
            )}
            <span className={`px-3 py-1 text-sm font-mono font-semibold rounded uppercase border ${classificationColor}`}>
              {locale === 'zh' ? localizeSkewClass(record.classification, locale) : `${record.classification} SKEW`}
            </span>
            {record.iv_rank != null && (
              <span className={`px-3 py-1 text-sm font-mono font-semibold rounded uppercase border ${ivClassificationColor}`}>
                IV RANK {Math.round(record.iv_rank)}
              </span>
            )}
            {record.regime_shifted && (
              <span className="px-2.5 py-1 text-xs font-mono font-bold rounded uppercase bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                {t('跃迁:', 'SHIFT:')} {localizeRegimeShort(record.prev_regime_key, locale)} → {localizeRegimeShort(record.regime_key, locale)}
              </span>
            )}
            {record.status !== 'valid' && (
              <span className="px-2.5 py-1 text-sm font-mono rounded uppercase bg-amber-100 dark:bg-amber-950/80 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                {record.status}
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t('关闭抽屉', 'Close drawer')}
            className="p-1.5 rounded text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
        </div>

        {/* Drawer Content */}
        <div className="p-6 space-y-6 text-slate-700 dark:text-slate-300 font-mono text-sm">
          {/* Top Key Metrics Banner */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 p-5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border">
            <div>
              <div className="text-[13px] text-slate-500 uppercase">
                {(record.skew_score_method ?? config?.skew_score_method) === 'cross_sectional_percentile'
                  ? t('全池截面分位', 'Universe Pct')
                  : record.skew_range_source === 'config_baseline'
                    ? t('冷启动基准排名', 'Baseline Rank')
                    : t('52 周偏度排名', '52W Skew Rank')}
              </div>
              <div className="text-3xl font-bold text-slate-900 dark:text-white mt-1 flex items-baseline gap-2">
                <span>{record.skew_score != null ? Math.round(record.skew_score) : 'N/A'}</span>
                {record.skew_score_chg_1d != null && (
                  <span
                    className={`text-xs font-semibold ${
                      record.skew_score_chg_1d >= 0 ? 'text-rose-500' : 'text-emerald-500'
                    }`}
                  >
                    {record.skew_score_chg_1d >= 0 ? '+' : ''}
                    {record.skew_score_chg_1d.toFixed(0)} (1D)
                  </span>
                )}
              </div>
              <div className="text-[12px] text-slate-500 mt-0.5">
                {record.skew_score_method === 'cross_sectional_percentile'
                  ? <>{skewSource} · {record.skew_rank_52w?.toFixed(1) ?? 'N/A'}</>
                  : record.skew_52w_low != null && record.skew_52w_high != null
                  ? `[${record.skew_52w_low >= 0 ? '+' : ''}${record.skew_52w_low.toFixed(1)} ~ ${record.skew_52w_high >= 0 ? '+' : ''}${record.skew_52w_high.toFixed(1)} vol]`
                  : t('52周区间 N/A', '52w Range N/A')}
              </div>
            </div>
            <div title={termTooltip}>
              <div className="text-[13px] text-slate-500 uppercase">{t('原始看跌偏度', 'Raw Put Skew')}</div>
              <div className="text-2xl sm:text-[28px] leading-tight font-bold text-sky-600 dark:text-sky-400 mt-1.5 whitespace-nowrap">
                {rawVolStr}
              </div>
              <div className="text-[12px] text-slate-500 mt-1">
                {record.normalized_skew != null
                  ? t(
                      `标准化: ${(record.normalized_skew * 100).toFixed(1)}% ATM`,
                      `Norm: ${(record.normalized_skew * 100).toFixed(1)}% of ATM`
                    )
                  : record.raw_put_skew != null
                  ? `${record.raw_put_skew.toFixed(4)} dec`
                  : 'N/A'}
              </div>
            </div>
            <div title={termTooltip}>
              <div className="text-[13px] text-slate-500 uppercase">
                {method === 'single_expiry' ? '30' : activeRecord.dte}D ATM IV · {t('本地 BSM', 'Local BSM')}
              </div>
              <div className="text-3xl font-bold text-slate-800 dark:text-slate-200 mt-1">
                {record.atm_iv != null ? `${(record.atm_iv * 100).toFixed(1)}%` : 'N/A'}
              </div>
              <div className="text-[12px] text-slate-500 mt-0.5">
                {record.iv_90d != null
                  ? `90D: ${(record.iv_90d * 100).toFixed(1)}%`
                  : record.atm_method || t('平值隐含波动率', 'At-The-Money')}
              </div>
            </div>
            <div>
              <div className="text-[13px] text-slate-500 uppercase">{t('52周 IV Rank', '52w IV Rank')}</div>
              <div className="text-3xl font-bold text-amber-600 dark:text-amber-400 mt-1 flex items-baseline gap-2">
                <span>{record.iv_rank != null ? Math.round(record.iv_rank) : 'N/A'}</span>
                {record.iv_rank_chg_1d != null && (
                  <span
                    className={`text-xs font-semibold ${
                      record.iv_rank_chg_1d >= 0 ? 'text-rose-500' : 'text-emerald-500'
                    }`}
                  >
                    {record.iv_rank_chg_1d >= 0 ? '+' : ''}
                    {record.iv_rank_chg_1d.toFixed(0)} (1D)
                  </span>
                )}
              </div>
              <div className="text-[12px] text-slate-500 mt-0.5">
                {record.iv_52w_low != null && record.iv_52w_high != null
                  ? `[${(record.iv_52w_low * 100).toFixed(0)}% - ${(record.iv_52w_high * 100).toFixed(0)}%]`
                  : t('52周区间 N/A', '52w Range N/A')}
              </div>
            </div>
          </div>

          {/* Secondary Enriched Quant Metrics Strip (VRP, Butterfly, Implied Move, P/C Volume) */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="text-[11px] text-slate-500 uppercase">VRP (IV30−HV20)</div>
              <div
                className={`text-lg font-bold mt-0.5 ${
                  record.vrp_vol_points == null
                    ? 'text-slate-400'
                    : record.vrp_vol_points >= 0
                    ? 'text-emerald-600 dark:text-emerald-400'
                    : 'text-rose-600 dark:text-rose-400'
                }`}
              >
                {record.vrp_vol_points != null
                  ? `${record.vrp_vol_points >= 0 ? '+' : ''}${record.vrp_vol_points.toFixed(1)}v`
                  : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">
                HV20: {record.hv20 != null ? `${(record.hv20 * 100).toFixed(1)}%` : 'N/A'}
                {record.iv_rv_ratio != null ? ` (${record.iv_rv_ratio.toFixed(2)}x)` : ''}
              </div>
            </div>

            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="text-[11px] text-slate-500 uppercase">{t('25Δ 蝶式曲率', '25Δ Butterfly')}</div>
              <div className="text-lg font-bold text-purple-600 dark:text-purple-400 mt-0.5">
                {record.butterfly_25d_vol_points != null
                  ? `${record.butterfly_25d_vol_points >= 0 ? '+' : ''}${record.butterfly_25d_vol_points.toFixed(2)}v`
                  : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">{t('尾部曲率', 'Wing Curvature')}</div>
            </div>

            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="text-[11px] text-slate-500 uppercase">{t('标准化偏度', 'Norm. Skew')}</div>
              <div className="text-lg font-bold text-sky-600 dark:text-sky-400 mt-0.5">
                {record.normalized_skew != null
                  ? `${(record.normalized_skew * 100).toFixed(1)}%`
                  : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">Skew / ATM IV</div>
            </div>

            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="text-[11px] text-slate-500 uppercase">{t('30D 1σ 预期波幅', '30D 1σ Move')}</div>
              <div className="text-lg font-bold text-amber-600 dark:text-amber-400 mt-0.5">
                {record.implied_move_pct != null ? `±${record.implied_move_pct.toFixed(1)}%` : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">
                {record.implied_move_usd != null ? `±$${record.implied_move_usd.toFixed(2)}` : t('隐含区间', 'Expected Range')}
              </div>
            </div>

            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="text-[11px] text-slate-500 uppercase">{t('Put/Call 成交比', 'P/C Vol Ratio')}</div>
              <div className="text-lg font-bold text-slate-900 dark:text-white mt-0.5">
                {record.put_call_volume_ratio != null
                  ? `${record.put_call_volume_ratio.toFixed(2)}x`
                  : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">
                {record.volume_spike_ratio != null
                  ? t(`成交 ${record.volume_spike_ratio.toFixed(1)}x 20日均`, `Vol ${record.volume_spike_ratio.toFixed(1)}x 20D`)
                  : record.put_volume != null && record.call_volume != null
                  ? `${((record.put_volume + record.call_volume) / 1000).toFixed(1)}k EOD`
                  : t('刷新同步获取', 'Sync to populate')}
              </div>
            </div>
          </div>

          {/* Forward Vol (30D->90D), Upcoming Earnings Countdown & On-Demand Multi-Tenor Curve */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="text-[11px] text-slate-500 uppercase">{t('30D→90D 远期波动率', '30D→90D Forward Vol')}</div>
              <div className="text-lg font-bold text-sky-600 dark:text-sky-400 mt-0.5">
                {activeRecord.forward_vol_30_90_pct != null ? `${activeRecord.forward_vol_30_90_pct.toFixed(1)}%` : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">
                {activeRecord.is_calendar_arb
                  ? t('负远期方差 · 日历套利预警', 'Negative fwd variance (Cal Arb)')
                  : t('总方差可加性推算', 'Total variance additivity')}
              </div>
            </div>

            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="text-[11px] text-slate-500 uppercase flex items-center gap-1">
                <Calendar className="w-3 h-3 text-purple-500" />
                {t('下次财报与事件跳空', 'Next Earnings & Event Move')}
              </div>
              <div className="text-lg font-bold text-purple-600 dark:text-purple-400 mt-0.5">
                {activeRecord.next_earnings_date
                  ? `${activeRecord.next_earnings_date} (${activeRecord.days_to_earnings}d)`
                  : 'N/A'}
              </div>
              <div className="text-[11px] text-slate-500">
                {activeRecord.earnings_implied_move_pct != null
                  ? t(`隐含财报跳空 ±${activeRecord.earnings_implied_move_pct.toFixed(1)}%`, `Implied Earnings Move ±${activeRecord.earnings_implied_move_pct.toFixed(1)}%`)
                  : t('无日历排期或窗口外', 'Outside 30D window / Unscheduled')}
              </div>
            </div>

            <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border flex flex-col justify-between gap-2">
              <div className="text-[11px] text-slate-500 uppercase">{t('高级工具 (零批量配额消耗)', 'On-Demand Quant Tools')}</div>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => setShowSandbox((v) => !v)}
                  className={`px-2.5 py-1 rounded text-[11px] font-bold border flex items-center gap-1 transition-colors ${
                    showSandbox
                      ? 'bg-sky-600 text-white border-sky-500'
                      : 'bg-white dark:bg-[#070b14] border-sky-400/60 text-sky-700 dark:text-sky-300 hover:bg-sky-50 dark:hover:bg-sky-950/40'
                  }`}
                >
                  <Calculator className="w-3 h-3" />
                  {t('策略损益沙盒', 'Strategy Sandbox')}
                </button>
                <button
                  type="button"
                  disabled={loadingTermCurve}
                  onClick={handleLoadTermCurve}
                  className="px-2.5 py-1 rounded text-[11px] font-bold border bg-white dark:bg-[#070b14] border-purple-400/60 text-purple-700 dark:text-purple-300 hover:bg-purple-50 dark:hover:bg-purple-950/40 flex items-center gap-1"
                >
                  {loadingTermCurve ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
                  {t('7D-180D 期限曲线', '7D-180D Curve')}
                </button>
              </div>
            </div>
          </div>

          {/* Expandable Strategy Payoff & 2D P&L Scenario Sandbox */}
          {showSandbox && <StrategySandboxPanel record={activeRecord} />}

          {/* On-Demand Multi-Tenor Term Structure Curve */}
          {(termCurve.length > 0 || termCurveErr) && (
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#0b111e] border border-purple-300/60 dark:border-purple-800/50 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-bold uppercase text-purple-700 dark:text-purple-300">
                  {t('按需多期限波动率曲面 (7D / 30D / 60D / 90D / 180D · 本地 BSM)', 'On-Demand Multi-Tenor IV Curve (7D–180D · Local BSM)')}
                </span>
                <span className="text-[10px] text-slate-500">{sourceLabel}</span>
              </div>
              {termCurveErr && <div className="text-amber-600 dark:text-amber-400">{termCurveErr}</div>}
              {termCurve.length > 0 && (
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                  {termCurve.map((pt) => (
                    <div key={pt.bucket} className="p-2 rounded bg-white dark:bg-[#070b14] border border-terminal-border text-center">
                      <div className="text-[10px] text-slate-500">{pt.bucket} ({pt.dte}D)</div>
                      <div className="text-sm font-bold text-slate-900 dark:text-white mt-0.5">{pt.atm_iv_pct.toFixed(1)}%</div>
                      <div className="text-[10px] text-sky-600 dark:text-sky-400">
                        {pt.forward_vol_pct != null ? `Fwd ${pt.forward_vol_pct.toFixed(1)}%` : pt.expiration}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Local BSM Second-Order Greeks & Breeden-Litzenberger Risk-Neutral Tail Probabilities */}
          {(activeRecord.local_greeks || activeRecord.tail_probs) && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
              {activeRecord.local_greeks && (
                <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#0b111e] border border-terminal-border space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-bold uppercase text-slate-700 dark:text-slate-200">
                      {t('本地 BSM 一阶与二阶希腊字母', 'Local BSM 1st & 2nd-Order Greeks')}
                    </span>
                    <span className="text-[10px] text-slate-500">{t('本地模型推算', 'Model-Derived')}</span>
                  </div>
                  <table className="w-full text-[11px] border-collapse">
                    <thead>
                      <tr className="text-slate-500 border-b border-terminal-border">
                        <th className="py-1 text-left">{t('锚点', 'Anchor')}</th>
                        <th className="py-1 text-right">Δ</th>
                        <th className="py-1 text-right">Γ</th>
                        <th className="py-1 text-right">Vega</th>
                        <th className="py-1 text-right">Θ/d</th>
                        <th className="py-1 text-right">Vanna</th>
                        <th className="py-1 text-right">Volga</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[
                        { lbl: '25Δ Put', g: activeRecord.local_greeks.put_25d },
                        { lbl: 'ATM Call', g: activeRecord.local_greeks.atm_call },
                        { lbl: '25Δ Call', g: activeRecord.local_greeks.call_25d },
                      ]
                        .filter((row) => row.g)
                        .map((row) => (
                          <tr key={row.lbl} className="border-b border-slate-200/60 dark:border-slate-800/60">
                            <td className="py-1.5 font-semibold text-slate-800 dark:text-slate-200">{row.lbl}</td>
                            <td className="py-1.5 text-right">{row.g!.delta.toFixed(2)}</td>
                            <td className="py-1.5 text-right">{row.g!.gamma.toFixed(4)}</td>
                            <td className="py-1.5 text-right text-purple-600 dark:text-purple-400">{row.g!.vega.toFixed(2)}</td>
                            <td className="py-1.5 text-right text-rose-500">{row.g!.theta.toFixed(2)}</td>
                            <td className="py-1.5 text-right">{row.g!.vanna.toFixed(4)}</td>
                            <td className="py-1.5 text-right">{row.g!.volga.toFixed(4)}</td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              )}

              {activeRecord.tail_probs && !activeRecord.tail_probs.valid && (
                <div className="p-4 rounded-xl border border-terminal-border text-xs text-amber-500">
                  {t('风险中性尾部概率', 'Risk-neutral tails')} · N/A · {
                    ['non_convex_smile', 'invalid_probability_mass'].includes(activeRecord.tail_probs.diagnostic ?? '')
                      ? t('拟合曲面非凸或概率质量异常', 'Non-convex fitted smile or invalid probability mass')
                      : t('合格行权价不足或定价输入无效', 'Insufficient verified strikes or invalid pricing inputs')}
                </div>
              )}
              {activeRecord.tail_probs?.valid && (
                <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#0b111e] border border-terminal-border space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-bold uppercase text-slate-700 dark:text-slate-200">
                      {t('风险中性尾部概率分布 (Breeden-Litzenberger)', 'Risk-Neutral Tail Probabilities & Implied PDF')}
                    </span>
                    <span className="text-[10px] text-slate-500">{activeRecord.dte}D Local BSM</span>
                  </div>
                  <div className="grid grid-cols-4 gap-1.5 text-center">
                    <div className="p-1.5 rounded bg-rose-50 dark:bg-rose-950/35 border border-rose-200 dark:border-rose-900/60">
                      <div className="text-[10px] text-slate-500">P(≤ -20%)</div>
                      <div className="font-bold text-rose-600 dark:text-rose-400">
                        {activeRecord.tail_probs.prob_down_20pct != null ? `${activeRecord.tail_probs.prob_down_20pct.toFixed(1)}%` : 'N/A'}
                      </div>
                    </div>
                    <div className="p-1.5 rounded bg-amber-50 dark:bg-amber-950/35 border border-amber-200 dark:border-amber-900/60">
                      <div className="text-[10px] text-slate-500">P(≤ -10%)</div>
                      <div className="font-bold text-amber-600 dark:text-amber-400">
                        {activeRecord.tail_probs.prob_down_10pct != null ? `${activeRecord.tail_probs.prob_down_10pct.toFixed(1)}%` : 'N/A'}
                      </div>
                    </div>
                    <div className="p-1.5 rounded bg-emerald-50 dark:bg-emerald-950/35 border border-emerald-200 dark:border-emerald-900/60">
                      <div className="text-[10px] text-slate-500">P(≥ +10%)</div>
                      <div className="font-bold text-emerald-600 dark:text-emerald-400">
                        {activeRecord.tail_probs.prob_up_10pct != null ? `${activeRecord.tail_probs.prob_up_10pct.toFixed(1)}%` : 'N/A'}
                      </div>
                    </div>
                    <div className="p-1.5 rounded bg-sky-50 dark:bg-sky-950/35 border border-sky-200 dark:border-sky-900/60">
                      <div className="text-[10px] text-slate-500">P(≥ +20%)</div>
                      <div className="font-bold text-sky-600 dark:text-sky-400">
                        {activeRecord.tail_probs.prob_up_20pct != null ? `${activeRecord.tail_probs.prob_up_20pct.toFixed(1)}%` : 'N/A'}
                      </div>
                    </div>
                  </div>
                  {activeRecord.tail_probs.pdf_points.length > 4 && (
                    <div className="h-[105px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <ComposedChart data={activeRecord.tail_probs.pdf_points} margin={{ top: 4, right: 6, bottom: 0, left: -24 }}>
                          <XAxis dataKey="return_pct" tick={{ fontSize: 9 }} stroke="#64748b" tickFormatter={(v) => `${v}%`} />
                          <YAxis tick={false} axisLine={false} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: isDark ? '#091122' : '#fff',
                              borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
                              fontSize: '10px',
                            }}
                          />
                          <ReferenceLine x={0} stroke="#94a3b8" strokeDasharray="2 2" />
                          <Area type="monotone" dataKey="density" name={t('每 1% 收益区间概率（小数）', 'Probability per 1% return bin (fraction)')} stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.22} isAnimationActive={false} />
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Cross-Asset 5Y CDS Linkage Card (shown when overlapping with DTCC CDS universe) */}
          {record.cds_5y_bps != null && (
            <div className="p-4 rounded-xl bg-gradient-to-r from-rose-50/90 to-sky-50/70 dark:from-rose-950/30 dark:to-sky-950/25 border border-rose-300/70 dark:border-rose-800/60 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-start gap-3">
                <ShieldAlert className="w-5 h-5 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
                <div>
                  <div className="text-xs font-bold uppercase tracking-wider text-rose-700 dark:text-rose-300">
                    {t(
                      `跨资产 5Y CDS 信用联动 (${record.cds_symbol})`,
                      `Cross-Asset 5Y CDS Credit Monitor Linkage (${record.cds_symbol})`
                    )}
                  </div>
                  <div className="text-sm text-slate-800 dark:text-slate-200 mt-0.5">
                    {t('5Y 平价利差：', '5Y Par Spread:')}{' '}
                    <strong className="text-slate-950 dark:text-white">
                      {record.cds_5y_bps.toFixed(1)} bps
                    </strong>
                    {record.cds_change_5d_bps != null && (
                      <span
                        className={`ml-2 text-xs font-bold ${
                          record.cds_change_5d_bps > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'
                        }`}
                      >
                        5D {record.cds_change_5d_bps >= 0 ? '+' : ''}
                        {record.cds_change_5d_bps.toFixed(1)}bp
                      </span>
                    )}
                    {record.cds_change_30d_bps != null && (
                      <span className="ml-2 text-xs text-slate-500">
                        30D {record.cds_change_30d_bps >= 0 ? '+' : ''}
                        {record.cds_change_30d_bps.toFixed(1)}bp
                      </span>
                    )}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Link
                  href={`/cds?inspect=${encodeURIComponent(record.cds_symbol || record.symbol)}`}
                  className="px-2.5 py-1.5 rounded bg-white dark:bg-[#090e1a] border border-rose-300 dark:border-rose-700 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/50 text-xs font-semibold flex items-center gap-1"
                >
                  {t('5Y CDS 详情', '5Y CDS Detail')}
                  <ExternalLink className="w-3 h-3" />
                </Link>
                <Link
                  href={`/analytics?tab=cross-asset&symbol=${encodeURIComponent(record.symbol)}`}
                  className="px-2.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1"
                >
                  {t('股债背离分析', 'Divergence Lab')}
                  <ExternalLink className="w-3 h-3" />
                </Link>
              </div>
            </div>
          )}

          {/* Section: IV & Put Skew Joint Signal Matrix (with live per-ticker backtest stats) */}
          <JointMatrixCard
            record={record}
            skewLowMax={config?.score_thresholds?.low_max ?? 25}
            skewHighMin={config?.score_thresholds?.high_min ?? 80}
            ivLowMax={config?.iv_rank_thresholds?.low_max ?? 30}
            ivHighMin={config?.iv_rank_thresholds?.high_min ?? 60}
          />

          {/* Section: IV Smile Multi-Date Curve Comparison */}
          {record.status !== 'valid' || (record.smile_points?.length ?? 0) < 2 ? (
            <div className="text-xs text-amber-500">{t('微笑曲线 N/A · 本日缺少有效合约报价', 'Smile N/A · Insufficient valid quotes on this date')}</div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
                <div className="flex items-center gap-2">
                  <Waves className="w-4 h-4 text-purple-600 dark:text-purple-400" />
                  <span>{t('30D 波动率微笑多日对比', '30D Volatility Smile Comparison')}</span>
                  <span className="text-[11px] font-normal px-2 py-0.5 rounded bg-purple-50 dark:bg-purple-950/50 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800/60">
                    {smileComparison.source === 'full_chain_smile'
                      ? t('全链 BSM 微笑曲面', 'FULL CHAIN BSM SMILE')
                      : t('局部报价 · 非完整微笑', 'Partial quoted smile')}
                  </span>
                </div>
                <div className="flex items-center gap-3 text-[11px] font-normal">
                  <span className="flex items-center gap-1 text-sky-600 dark:text-sky-400">
                    <span className="w-2.5 h-0.5 bg-sky-500 inline-block" />
                    {t('估值日', 'As of')} ({smileComparison.todayDate})
                  </span>
                  {!smileComparison.d5Date && <span>-5D N/A</span>}
                  {!smileComparison.d30Date && <span>-21D N/A</span>}
                  {smileComparison.d5Date && (
                    <span className="flex items-center gap-1 text-amber-600 dark:text-amber-400">
                      <span className="w-2.5 h-0.5 bg-amber-500 inline-block" />
                      -5D ({smileComparison.d5Date})
                    </span>
                  )}
                  {smileComparison.d30Date && (
                    <span className="flex items-center gap-1 text-slate-500">
                      <span className="w-2.5 h-0.5 bg-slate-400 inline-block" />
                      -21D ({smileComparison.d30Date})
                    </span>
                  )}
                </div>
              </div>
              <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={smileComparison.data} margin={{ top: 8, right: 20, left: -6, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} />
                    <XAxis
                      dataKey="moneyness"
                      type="number"
                      domain={['dataMin', 'dataMax']}
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      tickFormatter={(v) => `${v > 0 ? '+' : ''}${v}%`}
                      stroke={isDark ? '#475569' : '#94a3b8'}
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      unit="%"
                      domain={['auto', 'auto']}
                      stroke={isDark ? '#475569' : '#94a3b8'}
                    />
                    <ReferenceLine x={0} stroke={isDark ? '#334155' : '#94a3b8'} strokeDasharray="3 3" />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                        borderColor: '#a855f7',
                        borderRadius: '6px',
                        fontSize: 12,
                        fontFamily: 'monospace',
                      }}
                      labelFormatter={(v) => `Moneyness: ${Number(v) > 0 ? '+' : ''}${v}% vs Fwd`}
                      formatter={(val: any, name: string) => [`${Number(val).toFixed(1)}%`, name]}
                    />
                    <Line
                      type="monotone"
                      dataKey="today"
                      name={`Today (${smileComparison.todayDate})`}
                      stroke={isDark ? '#38bdf8' : '#0284c7'}
                      strokeWidth={2.4}
                      dot={{ r: 3 }}
                      connectNulls
                    />
                    {smileComparison.d5Date && (
                      <Line
                        type="monotone"
                        dataKey="d5"
                        name={`-5D (${smileComparison.d5Date})`}
                        stroke={isDark ? '#fbbf24' : '#d97706'}
                        strokeWidth={1.6}
                        strokeDasharray="4 3"
                        dot={{ r: 2 }}
                        connectNulls
                      />
                    )}
                    {smileComparison.d30Date && (
                      <Line
                        type="monotone"
                        dataKey="d30"
                        name={`-21D (${smileComparison.d30Date})`}
                        stroke={isDark ? '#94a3b8' : '#64748b'}
                        strokeWidth={1.4}
                        strokeDasharray="2 3"
                        dot={false}
                        connectNulls
                      />
                    )}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {/* Section: Historical Trend Chart (with Term Slope, VRP, Dual-Axis Spot Overlay & Event Annotations) */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
              <div className="flex flex-wrap items-center gap-2">
                <span>{t('历史趋势走势', 'Historical Trend')}</span>
                <div className="flex flex-wrap items-center p-0.5 rounded bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-800">
                  {(
                    [
                      { id: 'skew', label: t('看跌偏度', 'Put Skew'), cls: 'bg-sky-600' },
                      { id: 'iv', label: 'ATM IV', cls: 'bg-amber-600' },
                      { id: 'iv_rank', label: 'IV Rank', cls: 'bg-cyan-600' },
                      { id: 'term_slope', label: t('期限斜率', 'Term Slope'), cls: 'bg-rose-600' },
                      { id: 'vrp', label: 'VRP', cls: 'bg-emerald-600' },
                    ] as { id: HistoryMetric; label: string; cls: string }[]
                  ).map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => setChartMetric(m.id)}
                      className={`px-2 py-0.5 rounded text-[11px] font-mono transition-colors ${
                        chartMetric === m.id
                          ? `${m.cls} text-white font-bold`
                          : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  onClick={() => setOverlaySpot((p) => !p)}
                  className={`px-2 py-0.5 rounded text-[11px] font-mono border transition-colors ${
                    overlaySpot
                      ? 'bg-purple-600 text-white border-purple-500 font-bold'
                      : 'bg-slate-100 dark:bg-slate-900 border-terminal-border text-slate-600 dark:text-slate-400 hover:border-purple-500'
                  }`}
                >
                  {t('+ 叠加现价 ($)', '+ Spot ($)')}
                </button>

                <button
                  type="button"
                  onClick={() => setShowAddAnn((p) => !p)}
                  className="px-2 py-0.5 rounded text-[11px] font-mono border border-terminal-border bg-slate-100 dark:bg-slate-900 text-amber-700 dark:text-amber-300 hover:border-amber-500 flex items-center gap-1"
                >
                  <Flag className="w-3 h-3" />
                  {t('标记事件', 'Event')}
                </button>
              </div>
              <span className="text-[12px] text-slate-500 font-normal">
                {history.length > 0 ? `${history.length}D EOD` : 'DAILY EOD'}
              </span>
            </div>

            {showAddAnn && (
              <form
                onSubmit={handleAddAnnotation}
                className="p-3 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-amber-400/50 flex flex-wrap items-center gap-2 text-xs"
              >
                <input
                  type="date"
                  value={annDate}
                  onChange={(e) => setAnnDate(e.target.value)}
                  className="px-2 py-1 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white"
                  required
                />
                <input
                  type="text"
                  value={annLabel}
                  onChange={(e) => setAnnLabel(e.target.value)}
                  placeholder={t('事件标签（如 Q3 财报、发债公告）...', 'Event label (e.g. Q3 Earnings, Bond Issue)...')}
                  className="flex-1 min-w-[160px] px-2.5 py-1 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white"
                  required
                />
                <select
                  value={annCategory}
                  onChange={(e) => setAnnCategory(e.target.value)}
                  className="px-2 py-1 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-800 dark:text-slate-200"
                >
                  <option value="earnings">{t('财报', 'Earnings')}</option>
                  <option value="macro">{t('宏观 / FOMC', 'Macro / FOMC')}</option>
                  <option value="debt">{t('发债 / 资本开支', 'Debt / CapEx')}</option>
                  <option value="policy">{t('政策监管', 'Policy')}</option>
                  <option value="custom">{t('自定义', 'Custom')}</option>
                </select>
                <button
                  type="submit"
                  className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-500 text-white font-semibold flex items-center gap-1"
                >
                  <Plus className="w-3 h-3" />
                  {t('标注', 'Pin')}
                </button>
              </form>
            )}

            <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border h-60 flex items-center justify-center">
              {loadingHistory ? (
                <div className="text-slate-500">{t('正在加载历史走势...', 'Loading historical trend...')}</div>
              ) : historyChartData.length > 1 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={historyChartData}
                    margin={{ top: 8, right: overlaySpot ? 12 : 24, left: -6, bottom: 0 }}
                  >
                    <defs>
                      <linearGradient id="trendGradient" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor={chartAccent} stopOpacity={isDark ? 0.22 : 0.25} />
                        <stop offset="100%" stopColor={chartAccent} stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#162238' : '#e2e8f0'} vertical={false} />
                    <XAxis
                      dataKey="valuation_date"
                      stroke={isDark ? '#475569' : '#94a3b8'}
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      tickLine={false}
                      axisLine={{ stroke: isDark ? '#1e293b' : '#cbd5e1' }}
                      minTickGap={50}
                    />
                    <YAxis
                      yAxisId="left"
                      stroke={isDark ? '#475569' : '#94a3b8'}
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      tickLine={false}
                      axisLine={false}
                      domain={chartMetric === 'iv_rank' ? [0, 100] : ['auto', 'auto']}
                      unit={chartMetric === 'iv' ? '%' : ''}
                    />
                    {overlaySpot && (
                      <YAxis
                        yAxisId="right"
                        orientation="right"
                        stroke={isDark ? '#c084fc' : '#9333ea'}
                        tick={{ fontSize: 11, fill: isDark ? '#d8b4fe' : '#7e22ce' }}
                        tickLine={false}
                        axisLine={false}
                        domain={['auto', 'auto']}
                        tickFormatter={(v) => `$${Math.round(v)}`}
                        width={56}
                      />
                    )}
                    {(chartMetric === 'term_slope' || chartMetric === 'vrp') && (
                      <ReferenceLine yAxisId="left" y={0} stroke={isDark ? '#475569' : '#94a3b8'} strokeDasharray="4 4" />
                    )}
                    {annotations
                      .filter((a) => historyDateSet.has(a.event_date))
                      .map((a) => (
                        <ReferenceLine
                          key={a.id}
                          yAxisId="left"
                          x={a.event_date}
                          stroke={a.color || '#f59e0b'}
                          strokeDasharray="3 3"
                          label={{
                            value: a.label,
                            position: 'insideTopRight',
                            fill: a.color || '#f59e0b',
                            fontSize: 10,
                          }}
                        />
                      ))}
                    <Tooltip
                      cursor={{ stroke: isDark ? '#475569' : '#94a3b8', strokeWidth: 1, strokeDasharray: '3 3' }}
                      contentStyle={{
                        backgroundColor: isDark ? 'rgba(7, 13, 26, 0.96)' : 'rgba(255, 255, 255, 0.97)',
                        borderColor: chartAccent,
                        borderRadius: '6px',
                        boxShadow: isDark ? '0 8px 24px rgba(0, 0, 0, 0.6)' : '0 8px 24px rgba(15, 23, 42, 0.14)',
                        fontSize: 12,
                        fontFamily: 'monospace',
                        color: isDark ? '#f8fafc' : '#0f172a',
                        padding: '8px 12px',
                      }}
                      formatter={(val: any, name: string) => {
                        if (name === 'Spot Price') return [`$${Number(val).toFixed(2)}`, 'Spot Price'];
                        if (chartMetric === 'iv') return [`${Number(val).toFixed(1)}%`, '30D ATM IV'];
                        if (chartMetric === 'iv_rank') return [`${Number(val).toFixed(1)} / 100`, '52W IV Rank'];
                        if (chartMetric === 'term_slope') return [`${Number(val) >= 0 ? '+' : ''}${Number(val).toFixed(2)} vol`, 'Term Slope (30D-90D)'];
                        if (chartMetric === 'vrp') return [`${Number(val) >= 0 ? '+' : ''}${Number(val).toFixed(2)} vol`, 'VRP (IV30-HV20)'];
                        return [`${Number(val).toFixed(2)} vol`, 'Raw Put Skew'];
                      }}
                    />
                    <Area
                      yAxisId="left"
                      type="monotone"
                      dataKey={metricDataKey}
                      name={chartMetric}
                      stroke={chartAccent}
                      strokeWidth={2}
                      fillOpacity={1}
                      fill="url(#trendGradient)"
                      baseValue="dataMin"
                      connectNulls={true}
                      dot={history.length <= 20 ? { r: 2, fill: chartAccent } : false}
                      activeDot={{ r: 4.5, stroke: isDark ? '#070d1a' : '#ffffff', strokeWidth: 2, fill: chartAccent }}
                    />
                    {overlaySpot && (
                      <Line
                        yAxisId="right"
                        type="monotone"
                        dataKey="underlying_price"
                        name="Spot Price"
                        stroke={isDark ? '#c084fc' : '#9333ea'}
                        strokeWidth={1.7}
                        dot={false}
                        connectNulls={true}
                      />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="text-center text-slate-500 text-sm p-4">
                  <Info className="w-5 h-5 mx-auto mb-1 text-slate-400 dark:text-slate-600" />
                  {historyMessage || t('随着每日收盘快照累积，历史趋势曲线将自动呈现。', 'Historical observations will appear as EOD snapshots accumulate.')}
                </div>
              )}
            </div>

            {annotations.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="text-slate-500">{t('已标注事件:', 'Pinned Events:')}</span>
                {annotations.map((a) => (
                  <span
                    key={a.id}
                    className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-900 border border-terminal-border text-slate-700 dark:text-slate-300"
                  >
                    <span className="w-2 h-2 rounded-full" style={{ backgroundColor: a.color }} />
                    <span>{a.event_date}</span>
                    <strong>{a.label}</strong>
                    <button
                      type="button"
                      onClick={() => handleRemoveAnnotation(a.id)}
                      className="text-slate-400 hover:text-rose-500"
                      title={t('删除事件标注', 'Remove event annotation')}
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Section: Audit Calculation Pipeline */}
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
              <Activity className="w-4 h-4 text-sky-600 dark:text-sky-400" />
              {t('量化计算链路与审计明细', 'Calculation Pipeline & Audit Trail')}
            </div>

            <div className="divide-y divide-slate-200 dark:divide-slate-800/80 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('标的现货价格 (S):', 'Underlying Spot Price (S):')}</span>
                <span className="text-slate-900 dark:text-white font-medium">
                  {record.underlying_price != null ? `$${record.underlying_price.toFixed(2)}` : 'N/A'}{' '}
                  <span className="text-[13px] text-slate-500 font-normal">
                    [{record.underlying_price_source || 'N/A'}]
                  </span>
                </span>
              </div>

              <div title={termTooltip} className="p-3.5 space-y-1 border-l-2 border-cyan-500 bg-sky-500/5">
                <div className="text-sky-700 dark:text-cyan-300">{termLabel} · {t('本地 BSM 估计', 'Local BSM estimate')}</div>
                <div className="font-mono text-xs text-slate-500 dark:text-slate-400">{method}</div>
                <div className="font-mono text-sm tabular-nums">{termWeights}</div>
                {activeRecord.warnings?.includes('mixed_term_methods') && (
                  <div className="text-amber-500">{t('历史窗口包含不同期限方法，排名不可用', 'Ranks unavailable across mixed term methods')}</div>
                )}
              </div>
              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('目标到期日与剩余天数:', 'Target Expiration & DTE:')}</span>
                <span className="text-slate-900 dark:text-white font-medium">
                  {record.expiration || 'N/A'}{' '}
                  <span className="text-sky-600 dark:text-sky-400 font-normal">
                    ({record.dte != null ? t(`${record.dte} 个自然日`, `${record.dte} calendar days`) : 'N/A'})
                  </span>
                </span>
              </div>

              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('波动率期限结构 (30D vs 90D):', 'Volatility Term Structure (30D vs 90D):')}</span>
                <span className="text-slate-900 dark:text-white font-medium">
                  {record.iv_90d != null && record.term_slope_30_90 != null ? (
                    <>
                      90D {(record.iv_90d * 100).toFixed(1)}% · {t('斜率', 'Slope')}{' '}
                      <span
                        className={
                          record.term_slope_30_90 > 2
                            ? 'text-rose-600 dark:text-rose-400 font-bold'
                            : record.term_slope_30_90 < -2
                            ? 'text-emerald-600 dark:text-emerald-400 font-bold'
                            : 'text-sky-600 dark:text-sky-400'
                        }
                      >
                        {record.term_slope_30_90 >= 0 ? '+' : ''}
                        {record.term_slope_30_90.toFixed(2)} vol
                      </span>{' '}
                      <span className="text-[12px] text-slate-500 font-normal">
                        [{record.term_slope_30_90 > 0 ? t('近端倒挂', 'Backwardation') : t('远期升水', 'Contango')}
                        {record.term_dte != null ? ` · ${record.term_dte}D` : ''}]
                      </span>
                    </>
                  ) : (
                    <span className="text-slate-500">{t('N/A（执行 EOD 刷新以填充 90D 期限数据）', 'N/A (Run EOD refresh to populate 90D)')}</span>
                  )}
                </span>
              </div>

              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('历史实现波动率 (HV20 / HV30) 与 VRP:', 'Realized Vol (HV20 / HV30) & VRP:')}</span>
                <span className="text-slate-900 dark:text-white font-medium">
                  {record.hv20 != null ? `${(record.hv20 * 100).toFixed(1)}%` : 'N/A'} /{' '}
                  {record.hv30 != null ? `${(record.hv30 * 100).toFixed(1)}%` : 'N/A'}{' '}
                  <span className="text-[13px] text-slate-500 font-normal">
                    [VRP:{' '}
                    {record.vrp_vol_points != null
                      ? `${record.vrp_vol_points >= 0 ? '+' : ''}${record.vrp_vol_points.toFixed(1)} vol`
                      : 'N/A'}
                    ]
                  </span>
                </span>
              </div>

              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('IV 排名区间来源', 'IV rank range source')}</span>
                <span className="text-slate-900 dark:text-white font-medium">{rangeSourceLabel}</span>
              </div>
              <div className="p-3.5 flex justify-between items-center">
                <span>{t('偏度截面百分位 / 52周排名', 'Skew percentile / 52W rank')}</span>
                <span>{record.cross_sectional_percentile?.toFixed(1) ?? 'N/A'} / {record.skew_rank_52w?.toFixed(1) ?? 'N/A'} · {skewSource}</span>
              </div>

              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('无风险利率 (r):', 'Risk-Free Rate (r):')}</span>
                <span className="text-slate-900 dark:text-white font-medium">
                  {record.risk_free_rate != null ? `${(record.risk_free_rate * 100).toFixed(3)}%` : 'N/A'}{' '}
                  <span className="text-[13px] text-slate-500 font-normal">
                    [{record.rate_source || 'N/A'}]
                  </span>
                </span>
              </div>

              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('隐含远期价格 (F):', 'Implied Forward (F):')}</span>
                <span className="text-slate-900 dark:text-white font-medium">
                  {record.implied_forward != null ? `$${record.implied_forward.toFixed(2)}` : 'N/A'}{' '}
                  <span className="text-[13px] text-slate-500 font-normal">
                    ({record.forward_sample_count ?? 'N/A'} {t('组配对行权价', 'paired strikes')}, σ={record.forward_dispersion != null ? record.forward_dispersion.toFixed(2) : 'N/A'})
                  </span>
                </span>
              </div>

              <div className="p-3.5 flex justify-between items-center">
                <span className="text-slate-600 dark:text-slate-400">{t('隐含股息/持有率 (q):', 'Implied Carry (q):')}</span>
                <span className="text-slate-900 dark:text-white font-medium">
                  {record.implied_carry != null ? `${(record.implied_carry * 100).toFixed(2)}%` : 'N/A'}{' '}
                  <span className="text-[13px] text-slate-500 font-normal">[{t('看涨看跌平价反推', 'Put-Call Parity')}]</span>
                </span>
              </div>
            </div>
          </div>

          {/* Section: 25Δ Wings & Interpolation Transparency */}
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
              <Info className="w-4 h-4 text-sky-600 dark:text-sky-400" />
              {t('25 Delta 两翼合约筛选与插值明细', '25 Delta Wing Selection')}
            </div>

            {/* Put Wing */}
            <div className="rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border p-3.5 space-y-2">
              <div className="flex justify-between items-center">
                <span className="font-semibold text-rose-600 dark:text-rose-400">{t('25Δ 看跌期权合约 (PUT)', '25Δ PUT CONTRACT')}</span>
                <span className="text-[13px] px-2.5 py-0.5 rounded bg-rose-100 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800/40">
                  {record.put_contract_details?.selection_method?.toUpperCase() || 'N/A'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-sm pt-1.5 border-t border-slate-200 dark:border-slate-800/80">
                <div>
                  <span className="text-slate-500">{t('解算隐波 IV: ', 'Solved IV: ')}</span>
                  <span className="text-slate-900 dark:text-white font-bold">
                    <span title={termTooltip}>{record.put_25d_iv != null ? `${(record.put_25d_iv * 100).toFixed(1)}%` : 'N/A'}</span>
                  </span>
                </div>
                <div>
                  <span className="text-slate-500">{t('有效 Delta: ', 'Effective Delta: ')}</span>
                  <span className="text-slate-900 dark:text-white font-mono">
                    {record.put_25d_delta != null ? record.put_25d_delta.toFixed(3) : 'N/A'}
                  </span>
                </div>
              </div>

              {record.put_contract_details?.source_contracts && record.put_contract_details.source_contracts.length > 0 && (
                <div className="pt-2">
                  <button
                    type="button"
                    data-uqt-wing="put"
                    onClick={() => setShowPutSources(!showPutSources)}
                    className="flex items-center gap-1 text-[13px] text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200"
                  >
                    {showPutSources ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                    {showPutSources
                      ? t('隐藏包络原始报价', 'Hide Bracketing Quotes')
                      : t('查看包络原始报价（来源审计）', 'View Bracketing Quotes (Source Transparency)')}
                  </button>
                  {showPutSources && (
                    <div className="mt-2 space-y-1.5 p-2.5 rounded bg-white dark:bg-[#070b14] border border-slate-200 dark:border-slate-800 text-[13px]">
                      {record.put_contract_details.source_contracts.map((c, i) => (
                        <div key={i} className="flex justify-between items-center text-slate-700 dark:text-slate-300">
                          <span>K: ${c.strike}</span>
                          <span>Δ: {c.delta.toFixed(3)}</span>
                          <span>IV: {(c.iv * 100).toFixed(1)}%</span>
                          <span className="text-slate-500">B/A: ${c.bid.toFixed(2)} / ${c.ask.toFixed(2)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Call Wing */}
            <div className="rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border p-3.5 space-y-2">
              <div className="flex justify-between items-center">
                <span className="font-semibold text-emerald-600 dark:text-emerald-400">{t('25Δ 看涨期权合约 (CALL)', '25Δ CALL CONTRACT')}</span>
                <span className="text-[13px] px-2.5 py-0.5 rounded bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/40">
                  {record.call_contract_details?.selection_method?.toUpperCase() || 'N/A'}
                </span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-sm pt-1.5 border-t border-slate-200 dark:border-slate-800/80">
                <div>
                  <span className="text-slate-500">{t('解算隐波 IV: ', 'Solved IV: ')}</span>
                  <span className="text-slate-900 dark:text-white font-bold">
                    <span title={termTooltip}>{record.call_25d_iv != null ? `${(record.call_25d_iv * 100).toFixed(1)}%` : 'N/A'}</span>
                  </span>
                </div>
                <div>
                  <span className="text-slate-500">{t('有效 Delta: ', 'Effective Delta: ')}</span>
                  <span className="text-slate-900 dark:text-white font-mono">
                    {record.call_25d_delta != null ? `+${record.call_25d_delta.toFixed(3)}` : 'N/A'}
                  </span>
                </div>
              </div>

              {record.call_contract_details?.source_contracts && record.call_contract_details.source_contracts.length > 0 && (
                <div className="pt-2">
                  <button
                    type="button"
                    data-uqt-wing="call"
                    onClick={() => setShowCallSources(!showCallSources)}
                    className="flex items-center gap-1 text-[13px] text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200"
                  >
                    {showCallSources ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                    {showCallSources
                      ? t('隐藏包络原始报价', 'Hide Bracketing Quotes')
                      : t('查看包络原始报价（来源审计）', 'View Bracketing Quotes (Source Transparency)')}
                  </button>
                  {showCallSources && (
                    <div className="mt-2 space-y-1.5 p-2.5 rounded bg-white dark:bg-[#070b14] border border-slate-200 dark:border-slate-800 text-[13px]">
                      {record.call_contract_details.source_contracts.map((c, i) => (
                        <div key={i} className="flex justify-between items-center text-slate-700 dark:text-slate-300">
                          <span>K: ${c.strike}</span>
                          <span>Δ: +{c.delta.toFixed(3)}</span>
                          <span>IV: {(c.iv * 100).toFixed(1)}%</span>
                          <span className="text-slate-500">B/A: ${c.bid.toFixed(2)} / ${c.ask.toFixed(2)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Section: Diagnostics & Warnings */}
          <div className="space-y-2">
            <div className="text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
              {t('数据质量诊断与告警', 'Diagnostics & Data Warnings')}
            </div>
            <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
              {record.warnings.length === 0 ? (
                <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 text-sm">
                  <CheckCircle className="w-4 h-4 shrink-0" />
                  {t('全部报价质量过滤与定价无套利校验均已通过，无异常告警。', 'All quote quality filters and pricing checks passed with zero anomalies.')}
                </div>
              ) : (
                <ul className="space-y-1.5 text-amber-700 dark:text-amber-400 text-sm">
                  {record.warnings.map((w, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-500 shrink-0 mt-0.5" />
                      <span>{w}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {/* Methodology Caveat Footer */}
          <div className="p-3.5 rounded bg-slate-50 dark:bg-[#070b14] border border-slate-200 dark:border-slate-800/80 text-[13px] text-slate-500 leading-relaxed">
            {isDemo ? t('演示数据，IV 和 Delta 由本地 BSM 模型估算。', 'DEMO DATA · Synthetic quotes and local BSM estimates of IV and Delta.') : t(
              '方法论声明：IV、Delta、蝶式曲率及微笑曲线均基于 THETADATA FREE EOD（1-DAY DELAYED）NBBO 报价，采用带连续持有率近似的欧式 Black-Scholes-Merton 模型在本地推算，并非交易所或 ThetaData Standard 官方 Greeks。',
              'Methodology: IV, Delta, Butterfly, and Smile points are locally derived from ThetaData Free EOD (1-day delayed) NBBO quotes using a European Black-Scholes-Merton model with continuous dividend/carry approximation. Not official exchange or ThetaData Standard Greeks.'
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
