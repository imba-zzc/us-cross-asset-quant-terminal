'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Calendar, RefreshCw, Plus, Trash2, Loader2 } from 'lucide-react';
import { CalendarEventItem } from '../../types/analytics';
import {
  createCalendarEventApi,
  deleteCalendarEventApi,
  fetchCalendarEvents,
  syncUpcomingEarningsApi,
} from '../../lib/workspaceApi';
import { useLanguage } from '../LanguageProvider';
import { useMarketRefresh } from '../MarketRefreshProvider';

export const CalendarPanel: React.FC = () => {
  const { isZh, t } = useLanguage();
  const [items, setItems] = useState<CalendarEventItem[]>([]);
  const [filterType, setFilterType] = useState<string>('all');
  const [loading, setLoading] = useState(true);
  const { refreshStatus, setRefreshStatus, revision } = useMarketRefresh().earnings;
  const syncing = refreshStatus.status === 'running';
  const [msg, setMsg] = useState<string | null>(null);

  // Add manual event form
  const [evDate, setEvDate] = useState('');
  const [evType, setEvType] = useState<'earnings' | 'fomc' | 'cpi' | 'qra' | 'tax'>('earnings');
  const [evSym, setEvSym] = useState('');
  const [evTitle, setEvTitle] = useState('');

  const load = useCallback(async (et: string) => {
    setLoading(true);
    try {
      const res = await fetchCalendarEvents(75, 7, et);
      setItems(res.items || []);
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(filterType);
  }, [filterType, load, revision]);

  const handleSyncEarnings = async () => {
    setRefreshStatus({ status: 'running' });
    setMsg(null);
    try {
      const res = await syncUpcomingEarningsApi(45);
      setRefreshStatus({
        ...res,
        status: res.days_scanned == null || res.days_scanned === 0 ? 'error' : 'completed',
      });
    } catch {
      setRefreshStatus({ status: 'error' });
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!evDate || !evTitle.trim()) return;
    try {
      await createCalendarEventApi({
        event_date: evDate,
        event_type: evType,
        symbol: evType === 'earnings' && evSym.trim() ? evSym.trim().toUpperCase() : undefined,
        title: evTitle.trim(),
        title_zh: evTitle.trim(),
      });
      setEvTitle('');
      setEvSym('');
      await load(filterType);
    } catch (err: any) {
      setMsg(err?.message || 'Add event failed');
    }
  };

  const badgeClass = (et: string) => {
    if (et === 'fomc') return 'bg-rose-100 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-800';
    if (et === 'tax' || et === 'qra') return 'bg-amber-100 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800';
    if (et === 'earnings') return 'bg-purple-100 dark:bg-purple-950/60 text-purple-700 dark:text-purple-300 border-purple-300 dark:border-purple-800';
    return 'bg-sky-100 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border-sky-300 dark:border-sky-800';
  };

  return (
    <div className="space-y-5 font-mono">
      <section className="rounded-xl terminal-panel p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Calendar className="w-4 h-4 text-amber-500" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('宏观政策 / 流动性抽水与美股财报日历', 'Macro Policy, Treasury Liquidity & Earnings Calendar')}
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {t(
                '内置官方 FOMC / 美债 QRA / 季度缴税日 / 非农 NFP 日程，并支持同步 Nasdaq 公开财报日程（自动联动首页排除财报筛选与详情抽屉跳空测算）。',
                'Official FOMC, Treasury QRA, Tax Drain & NFP schedules plus public Nasdaq earnings calendar sync (feeds Options Screener & DetailDrawer event move).'
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <button
              type="button"
              disabled={syncing}
              onClick={handleSyncEarnings}
              className="px-3 py-1.5 rounded bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-white font-bold flex items-center gap-1.5"
            >
              {syncing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
              {t('同步未来 45 天公开财报', 'Sync 45D Public Earnings')}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          {[
            { id: 'all', zh: '全部事件', en: 'All Events' },
            { id: 'earnings', zh: '个股财报', en: 'Earnings' },
            { id: 'fomc', zh: 'FOMC 决议', en: 'FOMC' },
            { id: 'tax', zh: '税期 TGA 抽水', en: 'Tax Drains' },
            { id: 'qra', zh: '美债再融资 QRA', en: 'Treasury QRA' },
            { id: 'nfp', zh: '非农 NFP', en: 'NFP' },
          ].map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilterType(f.id)}
              className={`px-2.5 py-1 rounded border ${
                filterType === f.id
                  ? 'bg-sky-600 text-white border-sky-500 font-bold'
                  : 'bg-slate-50 dark:bg-[#070b14] text-slate-600 dark:text-slate-400 border-terminal-border'
              }`}
            >
              {isZh ? f.zh : f.en}
            </button>
          ))}
        </div>

        {/* Manual Event Entry */}
        <form onSubmit={handleAdd} className="grid grid-cols-2 sm:grid-cols-6 gap-2 text-xs pt-2 border-t border-terminal-border">
          <input type="date" required value={evDate} onChange={(e) => setEvDate(e.target.value)} className="px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border" />
          <select value={evType} onChange={(e) => setEvType(e.target.value as any)} className="px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border">
            <option value="earnings">{t('财报', 'Earnings')}</option>
            <option value="fomc">FOMC</option>
            <option value="cpi">CPI</option>
            <option value="qra">QRA</option>
            <option value="tax">Tax</option>
          </select>
          <input type="text" value={evSym} onChange={(e) => setEvSym(e.target.value.toUpperCase())} placeholder={t('股票代码 (财报必填)', 'Ticker (if earnings)')} className="px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border uppercase" />
          <input type="text" required value={evTitle} onChange={(e) => setEvTitle(e.target.value)} placeholder={t('事件标题 (如 NVDA Q4 财报)', 'Event title (e.g. NVDA Q4 Earnings)')} className="sm:col-span-2 px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border" />
          <button type="submit" className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-bold flex items-center justify-center gap-1">
            <Plus className="w-3.5 h-3.5" />
            {t('添加日程', 'Add Event')}
          </button>
        </form>

        {refreshStatus.status === 'completed' && refreshStatus.synced_earnings_count != null && (
          <div className="text-xs text-emerald-600 dark:text-emerald-400">
            {t(`已更新 ${refreshStatus.synced_earnings_count} 条财报日程。`,
              `Updated ${refreshStatus.synced_earnings_count} earnings dates.`)}
          </div>
        )}
        {(refreshStatus.status === 'error' || !!refreshStatus.warnings?.length) && (
          <div role="alert" className="text-xs text-amber-600 dark:text-amber-400">
            {t('部分财报日程无法获取，已保留原有记录。', 'Some earnings dates were unavailable. Existing entries were retained.')}
          </div>
        )}
        {msg && <div className="text-xs text-emerald-600 dark:text-emerald-400">{msg}</div>}
      </section>

      <section className="rounded-xl terminal-panel p-5">
        {loading ? (
          <div className="py-12 text-center text-xs text-slate-500">{t('正在加载事件日历...', 'Loading calendar...')}</div>
        ) : items.length === 0 ? (
          <div className="py-12 text-center text-xs text-slate-500">{t('当前窗口无匹配事件。', 'No events in selected window.')}</div>
        ) : (
          <div className="divide-y divide-terminal-border text-xs">
            {items.map((ev) => (
              <div key={ev.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <span className="font-bold text-slate-900 dark:text-white w-24">{ev.event_date}</span>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase border ${badgeClass(ev.event_type)}`}>
                    {ev.event_type}
                  </span>
                  {ev.symbol && (
                    <Link href={`/options?inspect=${encodeURIComponent(ev.symbol)}`} className="font-bold text-sky-600 dark:text-sky-400 hover:underline">
                      {ev.symbol}
                    </Link>
                  )}
                  <span className="text-slate-800 dark:text-slate-200">{isZh ? ev.title_zh : ev.title}</span>
                </div>
                <div className="flex items-center gap-3">
                  {ev.days_until != null && (
                    <span className={`text-[11px] font-bold ${ev.days_until >= 0 && ev.days_until <= 7 ? 'text-rose-500' : 'text-slate-500'}`}>
                      {ev.days_until === 0 ? t('今天', 'TODAY') : ev.days_until > 0 ? `T-${ev.days_until}d` : `+${Math.abs(ev.days_until)}d`}
                    </span>
                  )}
                  {ev.source === 'user_manual' && (
                    <button
                      type="button"
                      onClick={() => deleteCalendarEventApi(ev.id).then(() => load(filterType)).catch(() => {})}
                      className="text-rose-500 hover:text-rose-400 p-1"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
