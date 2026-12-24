'use client';

import { OptionCoverage } from '../OptionCoverage';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Database, CheckCircle2, AlertTriangle, Search, FileText, Copy, Download, Sparkles, Loader2 } from 'lucide-react';
import { DailyBriefResponse, DataHealthResponse } from '../../types/analytics';
import {
  fetchDailyBrief,
  fetchDataHealth,
  generateGroundedAiSummary,
  getQuantTearsheetUrl,
} from '../../lib/analyticsApi';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';
import { localizeSector } from '../../lib/i18n';

export const DataHealthPanel: React.FC = () => {
  const { locale, isZh, t } = useLanguage();
  const [health, setHealth] = useState<DataHealthResponse | null>(null);
  const [brief, setBrief] = useState<DailyBriefResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [copied, setCopied] = useState(false);
  const [aiSummary, setAiSummary] = useState<{ mode: string; model: string; content: string; note?: string | null } | null>(null);
  const [loadingAi, setLoadingAi] = useState(false);

  const handleGenerateAi = async () => {
    setLoadingAi(true);
    try {
      const res = await generateGroundedAiSummary(locale);
      setAiSummary(res);
    } catch {
      // ignore
    } finally {
      setLoadingAi(false);
    }
  };

  const { options, cds, liquidity } = useMarketRefresh();
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    Promise.all([
      fetchDataHealth(controller.signal).catch(() => null),
      fetchDailyBrief(controller.signal).catch(() => null),
    ])
      .then(([h, b]) => {
        if (!controller.signal.aborted) {
          setHealth(h);
          setBrief(b);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [options.revision, cds.revision, liquidity.revision]);

  const filteredTickers = useMemo(() => {
    if (!health?.tickers) return [];
    const q = search.trim().toLowerCase();
    if (!q) return health.tickers;
    return health.tickers.filter((row) => {
      const secLabel = localizeSector(row.sector, locale, row.sector).toLowerCase();
      return (
        row.symbol.toLowerCase().includes(q) ||
        row.sector.toLowerCase().includes(q) ||
        secLabel.includes(q)
      );
    });
  }, [health, search, locale]);

  const briefText = brief
    ? isZh && brief.summary_text_zh
      ? brief.summary_text_zh
      : brief.summary_text
    : '';

  const handleCopyBrief = () => {
    if (!briefText) return;
    navigator.clipboard?.writeText(briefText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  if (loading) {
    return (
      <div className="py-20 text-center font-mono text-xs text-slate-500">
        {t(
          '正在审计 SQLite 数据库覆盖率与 52 周实证就绪状态...',
          'Auditing SQLite database coverage & empirical 52W readiness...'
        )}
      </div>
    );
  }

  return (
    <div className="space-y-5 font-mono">
      <section className="terminal-panel rounded-lg p-4 text-xs leading-6">
        <h2 className="font-bold text-sky-700 dark:text-cyan-300">{t('同步指南', 'Sync guide')}</h2>
        <p>{t('在下方选择模块，使用页面右上方的刷新或同步按钮。期权需先配置 ThetaData Free，估值需配置 SEC 联系信息。同步后返回总览检查观测日期和覆盖率。',
          'Open a module below and use its refresh or sync button. Configure ThetaData Free for options and an SEC contact for valuations. Return to Overview to check dates and coverage.')}</p>
        <div className="mt-1 flex flex-wrap gap-x-5 text-sky-700 dark:text-sky-300">
          <Link href="/liquidity">{t('美元流动性', 'Liquidity')} ↗</Link>
          <Link href="/options">{t('期权波动率', 'Options')} ↗</Link>
          <Link href="/cds">5Y CDS ↗</Link>
          <Link href="/valuation">{t('指数估值', 'Valuations')} ↗</Link>
          <Link href="/positioning">CTA / CFTC ↗</Link>
        </div>
      </section>
      {/* Top KPI Cards */}
      {health && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
          <div className="p-4 rounded-xl terminal-panel">
            <div className="text-[11px] text-slate-500 uppercase">
              {t('期权 EOD 数据覆盖', 'Options EOD Coverage')}
            </div>
            <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
              {health.options.total_rows.toLocaleString()}{' '}
              <span className="text-xs font-normal text-slate-500">{t('条', 'rows')}</span>
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              {isZh
                ? `${health.options.trading_days} 个交易日 (${health.options.earliest_date || 'N/A'} → ${health.options.latest_date || 'N/A'})`
                : `${health.options.trading_days} days (${health.options.earliest_date || 'N/A'} → ${health.options.latest_date || 'N/A'})`}
            </div>
          </div>

          <div className="p-4 rounded-xl terminal-panel">
            <div className="text-[11px] text-slate-500 uppercase">
              {t('52周实证滚动分位就绪', 'Empirical Rolling 52W Ready')}
            </div>
            <div className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1">
              {health.options.rolling_52w_ready_count} / {health.options.universe_size}
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              {isZh
                ? `基准回退: ${health.options.baseline_fallback_count} 只 (最低 ${health.options.min_history_threshold} 天)`
                : `Baseline fallback: ${health.options.baseline_fallback_count} (min ${health.options.min_history_threshold}d)`}
            </div>
          </div>

          <div className="p-4 rounded-xl terminal-panel">
            <div className="text-[11px] text-slate-500 uppercase">
              {t('DTCC CDS 数据覆盖', 'DTCC CDS Coverage')}
            </div>
            <div className="text-2xl font-bold text-rose-600 dark:text-rose-400 mt-1">
              {health.cds.total_rows.toLocaleString()}{' '}
              <span className="text-xs font-normal text-slate-500">{t('条', 'rows')}</span>
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              {isZh
                ? `${health.cds.trading_days} 个交易日 · ${health.cds.multi_tenor_curve_rows} 条多期限曲线`
                : `${health.cds.trading_days} days · ${health.cds.multi_tenor_curve_rows} multi-tenor rows`}
            </div>
          </div>

          {health.liquidity && (
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[11px] text-slate-500 uppercase">
                {t('宏观流动性指标健康', 'Macro Liquidity Health')}
              </div>
              <div className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1">
                {health.liquidity.available_indicators} / {health.liquidity.total_indicators}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {isZh
                  ? `核心 ${health.liquidity.core_available}/${health.liquidity.core_total} · 过期 ${health.liquidity.stale_count} · 缺失 ${health.liquidity.missing_count}`
                  : `Core ${health.liquidity.core_available}/${health.liquidity.core_total} · Stale ${health.liquidity.stale_count} · Missing ${health.liquidity.missing_count}`}
              </div>
            </div>
          )}

          <div className="p-4 rounded-xl terminal-panel">
            <div className="text-[11px] text-slate-500 uppercase">
              {t('SQLite 存储与自动同步', 'SQLite Storage & Auto-Sync')}
            </div>
            <div className="text-2xl font-bold text-sky-600 dark:text-sky-400 mt-1">
              {health.storage.database_size_mb != null
                ? `${health.storage.database_size_mb} MB`
                : t('内存模式', 'Memory')}
            </div>
            <div className="text-[11px] text-slate-500 mt-1">
              {t('定时任务:', 'Scheduler:')}{' '}
              {health.storage.auto_sync?.enabled
                ? `${t('开启', 'ON')} (${health.storage.auto_sync.schedule_et})`
                : t('关闭 (手动同步)', 'OFF (Manual Sync)')}
            </div>
          </div>
        </div>
      )}

      {health && <div className="terminal-panel rounded-lg p-3 font-mono text-[11px] text-slate-500">
        {Object.values(health.storage.methods).join(' · ')}
        <div>{t('缺少完整期权链的有效记录','Valid rows without archived chains')} {health.storage.option_rows_without_chain}</div>
        {health.storage.legacy_quality && <p className="text-amber-500">
          {t('旧版聚合结果已隔离。请重新同步财报和 DTCC 成交。','Legacy aggregates excluded. Refresh filings and DTCC tapes.')}
          {' '}{Object.entries(health.storage.legacy_excluded).map(([k,v])=>k+' '+v).join(' · ')}
        </p>}
      </div>}
      {health && <OptionCoverage stats={health.options} detailed />}

      {/* Daily EOD Brief Card */}
      {brief && (
        <section className="rounded-xl terminal-panel p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4 text-amber-500" />
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('美股跨资产每日数据简报', 'US Cross-Asset Market Monitor — Daily Brief')} ({brief.valuation_date || 'N/A'})
              </h3>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                disabled={loadingAi}
                onClick={handleGenerateAi}
                className="px-2.5 py-1 rounded bg-purple-600/15 hover:bg-purple-600/25 border border-purple-500/40 text-xs text-purple-700 dark:text-purple-300 font-semibold flex items-center gap-1"
              >
                {loadingAi ? <Loader2 className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
                {t('生成跨资产数据摘要', 'Generate Grounded Brief')}
              </button>
              <a
                href={getQuantTearsheetUrl('markdown', locale)}
                download="daily_quant_tearsheet.md"
                className="px-2.5 py-1 rounded bg-emerald-600/15 hover:bg-emerald-600/25 border border-emerald-500/40 text-xs text-emerald-700 dark:text-emerald-300 font-semibold flex items-center gap-1"
              >
                <Download className="w-3 h-3" />
                MD
              </a>
              <a
                href={getQuantTearsheetUrl('html', locale)}
                target="_blank"
                rel="noreferrer"
                className="px-2.5 py-1 rounded bg-sky-600/15 hover:bg-sky-600/25 border border-sky-500/40 text-xs text-sky-700 dark:text-sky-300 font-semibold flex items-center gap-1"
              >
                <FileText className="w-3 h-3" />
                {t('打印 / PDF', 'Print / PDF')}
              </a>
              <button
                type="button"
                onClick={handleCopyBrief}
                className="px-2.5 py-1 rounded bg-slate-100 dark:bg-slate-900 border border-terminal-border text-xs text-slate-700 dark:text-slate-300 hover:border-sky-500 flex items-center gap-1"
              >
                <Copy className="w-3 h-3" />
                {copied ? t('已复制', 'Copied') : t('复制简报', 'Copy Brief')}
              </button>
            </div>
          </div>
          {aiSummary && (
            <div className="p-3.5 rounded-lg bg-purple-50/70 dark:bg-purple-950/25 border border-purple-300/60 dark:border-purple-800/60 space-y-1.5 text-xs">
              <div className="flex items-center justify-between text-[11px] font-bold text-purple-700 dark:text-purple-300">
                <span>
                  {t('跨资产研判摘要', 'Grounded Cross-Asset Synthesis')} ({aiSummary.model})
                </span>
                <span className="text-[10px] opacity-80">{aiSummary.mode}</span>
              </div>
              <pre className="whitespace-pre-wrap text-slate-800 dark:text-slate-200 leading-relaxed font-mono text-[11px]">
                {aiSummary.content}
              </pre>
              {aiSummary.note && <div className="text-[10px] text-slate-500">{aiSummary.note}</div>}
            </div>
          )}
          <pre className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#070c17] border border-terminal-border text-xs text-slate-700 dark:text-slate-300 whitespace-pre-wrap leading-relaxed">
            {briefText}
          </pre>
        </section>
      )}

      {/* Per-Ticker Data Quality Diagnostic Table */}
      <section className="rounded-xl terminal-panel overflow-hidden">
        <div className="p-4 border-b border-terminal-border flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-sky-500" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 dark:text-white">
              {t('单标的数据质量与 52 周实证就绪诊断', 'Per-Ticker Data Quality & 52W Empirical Readiness')} ({filteredTickers.length})
            </h3>
          </div>
          <div className="relative w-full sm:w-56">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t('筛选代码或板块...', 'Filter symbol or sector...')}
              className="w-full pl-8 pr-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070c17] border border-terminal-border text-xs text-slate-900 dark:text-white"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-terminal-border bg-slate-100 dark:bg-[#080d19] text-[11px] uppercase text-slate-500">
                <th className="py-2.5 px-4">{t('标的', 'Ticker')}</th>
                <th className="py-2.5 px-3">{t('52周区间来源', '52W Range Provenance')}</th>
                <th className="py-2.5 px-3 text-right">{t('有效天数', 'Valid Days')}</th>
                <th className="py-2.5 px-3 text-right">{t('近期有效率', 'Recent valid')} ({health?.options.recent_sessions ?? 'N/A'}D)</th>
                <th className="py-2.5 px-3 text-right">{t('90D 期限覆盖', '90D Term Cov')}</th>
                <th className="py-2.5 px-3 text-right">{t('全微笑 / 成交量天数', 'Full Smile / Vol Days')}</th>
                <th className="py-2.5 px-4 text-right">{t('最新日期 / 状态', 'Latest Date / Status')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
              {filteredTickers.map((row) => (
                <tr key={row.symbol} className="hover:bg-slate-50 dark:hover:bg-[#0f182c]">
                  <td className="py-2 px-4">
                    <Link
                      href={`/options?inspect=${encodeURIComponent(row.symbol)}`}
                      className="font-bold text-sky-700 dark:text-sky-400 hover:underline"
                    >
                      {row.symbol}
                    </Link>
                    <span className="ml-2 text-[10px] text-slate-500 uppercase">
                      {localizeSector(row.sector, locale, row.sector)}
                    </span>
                  </td>
                  <td className="py-2 px-3">
                    {row.rolling_52w_ready ? (
                      <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400 text-[11px] font-semibold">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        {t('实证滚动 52W', 'db_rolling_52w')}
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-amber-700 dark:text-amber-400 text-[11px]">
                        <AlertTriangle className="w-3.5 h-3.5" />
                        {row.range_source ? t('基准回退', 'config_baseline') : 'N/A'} ({row.rolling_samples}/{row.min_history_target})
                      </span>
                    )}
                  </td>
                  <td className="py-2 px-3 text-right">
                    {row.valid_rows} / {row.total_rows}
                  </td>
                  <td className="py-2 px-3 text-right font-semibold">
                    {row.valid_rate_30d_pct == null ? 'N/A' : row.valid_rate_30d_pct.toFixed(1) + '%'}
                  </td>
                  <td className="py-2 px-3 text-right">{row.term_90d_coverage_pct == null ? 'N/A' : row.term_90d_coverage_pct.toFixed(1) + '%'}</td>
                  <td className="py-2 px-3 text-right text-slate-500">
                    {row.full_smile_rows} / {row.volume_rows}
                  </td>
                  <td className="py-2 px-4 text-right">
                    <span className="text-slate-700 dark:text-slate-300">{row.latest_date || 'N/A'}</span>
                    <span
                      className={`ml-2 px-1.5 py-0.5 rounded text-[10px] uppercase ${
                        row.latest_status === 'valid'
                          ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                          : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                      }`}
                    >
                      {row.latest_status === 'valid' ? t('有效', 'valid') : row.latest_status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
