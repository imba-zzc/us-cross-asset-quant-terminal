'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useConfigRevision } from '../../components/TerminalNav';
import { ChevronDown, Layers } from 'lucide-react';
import { ANALYTICS_TABS, CROSS_ASSET_VIEWS, DATA_OPS, EXTENDED_TOOLS } from '../../lib/analyticsTabs';
import { APP_BRAND } from '../../lib/i18n';
import { useLanguage } from '../../components/LanguageProvider';
import { CrossAssetPanel } from '../../components/analytics/CrossAssetPanel';
import { BreadthPanel } from '../../components/analytics/BreadthPanel';
import { PeerComparePanel } from '../../components/analytics/PeerComparePanel';
import { BacktestPanel } from '../../components/analytics/BacktestPanel';
import { DataHealthPanel } from '../../components/analytics/DataHealthPanel';
import { TriPillarPanel } from '../../components/analytics/TriPillarPanel';
import { DispersionPanel } from '../../components/analytics/DispersionPanel';
import { PortfolioRiskPanel } from '../../components/analytics/PortfolioRiskPanel';
import { CalendarPanel } from '../../components/analytics/CalendarPanel';
import { fetchPublicConfig } from '../../lib/api';

type Tab = typeof ANALYTICS_TABS[number];

function TabLink({ tab, active, onSelect }: { tab: Tab; active: boolean; onSelect?: () => void }) {
  const { locale } = useLanguage();
  const Icon = tab.icon;
  return (
    <Link href={`/analytics?tab=${tab.id}`} scroll={false} onClick={onSelect} aria-current={active ? 'page' : undefined}
      className={`flex items-center gap-1.5 rounded-md px-2.5 py-2 ${active
        ? 'bg-sky-700 font-semibold text-white dark:bg-sky-400/20 dark:text-cyan-200'
        : 'hover:bg-sky-500/10 hover:text-sky-700 dark:hover:text-cyan-300'}`}>
      <Icon size={14} className="shrink-0" />{tab[locale]}
    </Link>
  );
}

function ExtendedTools({ activeTab }: { activeTab: Tab['id'] }) {
  const { locale, t } = useLanguage();
  const [open, setOpen] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const active = EXTENDED_TOOLS.find(tab => tab.id === activeTab);
  const label = t('扩展工具', 'Extended Tools');

  useEffect(() => {
    if (!open) return;
    function dismissOutside(event: Event) {
      if (!container.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpen(false);
        trigger.current?.focus();
      }
    }
    document.addEventListener('pointerdown', dismissOutside);
    document.addEventListener('focusin', dismissOutside);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', dismissOutside);
      document.removeEventListener('focusin', dismissOutside);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div ref={container} className="relative ml-auto">
      <button ref={trigger} type="button" onClick={() => setOpen(value => !value)}
        aria-expanded={open} aria-controls={open ? 'extended-tools' : undefined}
        className={`flex items-center gap-1.5 rounded-md border px-2.5 py-2 hover:bg-sky-500/10 ${active
          ? 'border-sky-500/50 bg-sky-500/10 font-semibold text-sky-700 dark:text-cyan-300'
          : 'border-terminal-border text-slate-600 dark:text-slate-400'}`}>
        {active ? <><span className="sr-only">{label} · </span>{active[locale]}</> : label}
        <ChevronDown size={14} className={open ? 'rotate-180' : ''} />
      </button>
      {open && (
        <nav id="extended-tools" aria-label={label} className="absolute right-0 z-20 mt-1 w-72 max-w-[80vw] rounded-lg border border-terminal-border bg-terminal-card p-1 shadow-lg">
          {EXTENDED_TOOLS.map(tab => (
            <TabLink key={tab.id} tab={tab} active={activeTab === tab.id} onSelect={() => setOpen(false)} />
          ))}
        </nav>
      )}
    </div>
  );
}

export default function AnalyticsWorkstationPage() {
  const { locale, t } = useLanguage();
  const title = t('跨资产对比与数据中心', 'Cross-Asset Analysis & Data Hub');
  const revision = useConfigRevision();
  const params = useSearchParams();
  const requestedTab = params.get('tab');
  const activeTab = ANALYTICS_TABS.find(tab => tab.id === requestedTab)?.id ?? 'tri-pillar';
  const initialSymbol = params.get('symbol')?.trim().toUpperCase() || '';
  const days = Number(params.get('lookback'));
  const lookback = days === 90 || days === 365 ? days : 180;
  const [tickers, setTickers] = useState<string[]>([]);

  useEffect(() => {
    document.title = `${title} · ${APP_BRAND[locale].name}`;
  }, [title, locale]);

  useEffect(() => {
    fetchPublicConfig()
      .then((cfg) => setTickers(cfg.tickers || []))
      .catch(() => {});
  }, [revision]);

  return (
    <div className="min-h-screen bg-terminal-bg pb-12">
      <main className="mx-auto max-w-[1600px] px-4 pt-5 md:px-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h1 className="flex items-center gap-2 text-xl font-bold">
            <Layers className="text-sky-700 dark:text-cyan-300" />{title}
          </h1>
          <span className="font-mono text-xs text-slate-600 dark:text-slate-400">
            THETADATA FREE EOD · 1-DAY DELAYED · {t('本地 BSM 估算 IV / Δ', 'LOCAL BSM IV / Δ ESTIMATES')} · DTCC 5Y CDS
          </span>
        </div>
        <div className="terminal-panel relative z-10 mb-5 divide-y divide-terminal-border rounded-lg px-3 text-[13px] font-medium leading-5">
          {[
            { label: t('跨资产数据对比', 'Cross-Asset Views'), items: CROSS_ASSET_VIEWS },
            { label: t('日历与数据运维', 'Calendar & Data Ops'), items: DATA_OPS },
          ].map(({ label, items }) => (
            <div key={label} className="flex flex-wrap items-center gap-1 py-2">
              <nav aria-label={label} className="grid w-full gap-1 sm:flex sm:w-auto sm:items-center">
                <strong className="px-2 font-mono text-slate-600 dark:text-slate-400 sm:w-44 sm:shrink-0">{label}</strong>
                <div className="grid grid-cols-2 gap-1 sm:flex sm:flex-wrap">
                  {items.map(tab => <TabLink key={tab.id} tab={tab} active={activeTab === tab.id} />)}
                </div>
              </nav>
              {items === DATA_OPS && <ExtendedTools key={activeTab} activeTab={activeTab} />}
            </div>
          ))}
        </div>

        {activeTab === 'tri-pillar' && <TriPillarPanel />}
        {activeTab === 'cross-asset' && <CrossAssetPanel key={initialSymbol + lookback} initialSymbol={initialSymbol} initialLookback={lookback} />}
        {activeTab === 'dispersion' && <DispersionPanel />}
        {activeTab === 'breadth' && <BreadthPanel />}
        {activeTab === 'compare' && <PeerComparePanel availableTickers={tickers} />}
        {activeTab === 'backtest' && <BacktestPanel availableTickers={tickers} />}
        {activeTab === 'portfolio' && <PortfolioRiskPanel availableTickers={tickers} />}
        {activeTab === 'calendar' && <CalendarPanel />}
        {activeTab === 'health' && <DataHealthPanel />}
      </main>
    </div>
  );
}
