'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  BarChart3,
  ShieldCheck,
  FlaskConical,
  GitCompare,
  LayoutGrid,
  Layers,
  History,
  Database,
  Droplets,
  Compass,
  Network,
  Briefcase,
  Calendar,
  TrendingUp,
  Crosshair,
} from 'lucide-react';
import { ThemeToggle } from '../../components/ThemeToggle';
import { LanguageToggle } from '../../components/LanguageToggle';
import { useLanguage } from '../../components/LanguageProvider';
import { APP_BRAND, NAV_LABELS } from '../../lib/i18n';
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

type AnalyticsTab =
  | 'tri-pillar'
  | 'cross-asset'
  | 'dispersion'
  | 'breadth'
  | 'compare'
  | 'backtest'
  | 'portfolio'
  | 'calendar'
  | 'health';

const TABS: { id: AnalyticsTab; label: string; zh: string; icon: React.ReactNode }[] = [
  { id: 'tri-pillar', label: '3-Pillar Synthesis', zh: '三支柱联动总览', icon: <Compass className="w-3.5 h-3.5" /> },
  { id: 'cross-asset', label: 'Equity × CDS (Merton)', zh: '股债背离 (Merton)', icon: <GitCompare className="w-3.5 h-3.5" /> },
  { id: 'dispersion', label: 'Correlation & Dispersion', zh: '隐含相关性与离散度', icon: <Network className="w-3.5 h-3.5" /> },
  { id: 'breadth', label: 'Sector & Fear Breadth', zh: '板块热图与恐慌广度', icon: <LayoutGrid className="w-3.5 h-3.5" /> },
  { id: 'compare', label: 'Peer Comparison', zh: '同业波动率对比', icon: <Layers className="w-3.5 h-3.5" /> },
  { id: 'backtest', label: 'Regime & Signal Backtest', zh: '象限与策略回测', icon: <History className="w-3.5 h-3.5" /> },
  { id: 'portfolio', label: 'Portfolio Risk & Hedge', zh: '组合风控与对冲', icon: <Briefcase className="w-3.5 h-3.5" /> },
  { id: 'calendar', label: 'Macro & Earnings Cal', zh: '宏观与财报日历', icon: <Calendar className="w-3.5 h-3.5" /> },
  { id: 'health', label: 'Data Health & Brief', zh: '数据健康与研报', icon: <Database className="w-3.5 h-3.5" /> },
];

export default function AnalyticsWorkstationPage() {
  const { locale, isZh, t } = useLanguage();
  const nav = NAV_LABELS[locale];
  const brand = APP_BRAND[locale];
  const [activeTab, setActiveTab] = useState<AnalyticsTab>('cross-asset');
  const [initialSymbol, setInitialSymbol] = useState<string>('');
  const [tickers, setTickers] = useState<string[]>([]);

  useEffect(() => {
    document.title = isZh
      ? '量化研究实验室 · 美股跨资产量化终端'
      : 'Quantitative Research Lab · US Cross-Asset Quant Terminal';
  }, [isZh]);

  useEffect(() => {
    fetchPublicConfig()
      .then((cfg) => setTickers(cfg.tickers || []))
      .catch(() => {});

    try {
      const params = new URLSearchParams(window.location.search);
      const tabParam = params.get('tab') as AnalyticsTab | null;
      const symParam = params.get('symbol')?.trim().toUpperCase() || '';
      if (tabParam && TABS.some((tab) => tab.id === tabParam)) {
        setActiveTab(tabParam);
      }
      if (symParam) {
        setInitialSymbol(symParam);
      }
    } catch {
      // ignore
    }
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-terminal-bg pb-12 transition-colors duration-200">
      <header className="border-b border-terminal-border bg-terminal-bg/90 backdrop-blur sticky top-0 z-30 px-6 py-4">
        <div className="max-w-[1600px] mx-auto flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-1">
              <span className="inline-flex items-center gap-1.5 text-[10px] font-mono font-bold uppercase tracking-[0.16em] text-sky-700 dark:text-sky-400">
                <span className="w-1.5 h-1.5 rounded-full bg-purple-500 dark:bg-purple-400" />
                {brand.name}
              </span>
              <span className="text-[10px] font-mono text-slate-400 dark:text-slate-600 hidden sm:inline">/</span>
              <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400 hidden sm:inline">
                {brand.tagline}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-xl md:text-2xl font-bold tracking-wider uppercase text-slate-900 dark:text-slate-100 flex items-center gap-2">
                <FlaskConical className="w-6 h-6 text-purple-600 dark:text-purple-400" />
                {t('量化研究实验室', 'Quantitative Research Lab')}
              </h1>

              <div className="flex flex-wrap items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 ml-0 sm:ml-2">
                <Link
                  href="/"
                  className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-sky-700 dark:hover:text-sky-300 hover:bg-sky-100/80 dark:hover:bg-sky-950/40 flex items-center gap-1.5"
                >
                  <BarChart3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                  {nav.optionsSkew}
                </Link>
                <Link
                  href="/cds"
                  className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-rose-700 dark:hover:text-rose-300 hover:bg-rose-100/80 dark:hover:bg-rose-950/40 flex items-center gap-1.5"
                >
                  <ShieldCheck className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />
                  {nav.cdsMonitor}
                </Link>
                <Link
                  href="/liquidity"
                  className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-emerald-700 dark:hover:text-emerald-300 hover:bg-emerald-100/80 dark:hover:bg-emerald-950/40 flex items-center gap-1.5"
                >
                  <Droplets className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                  {nav.liquidity}
                </Link>
                <Link
                  href="/valuation"
                  className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-indigo-700 dark:hover:text-indigo-300 hover:bg-indigo-100/80 dark:hover:bg-indigo-950/40 flex items-center gap-1.5"
                >
                  <TrendingUp className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />
                  {nav.valuation}
                </Link>
                <Link
                  href="/positioning"
                  className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider transition-all text-slate-600 dark:text-slate-400 hover:text-amber-700 dark:hover:text-amber-300 hover:bg-amber-100/80 dark:hover:bg-amber-950/40 flex items-center gap-1.5"
                >
                  <Crosshair className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400" />
                  {nav.positioning}
                </Link>
                <span className="px-3 py-1 rounded text-xs font-mono font-bold tracking-wider bg-purple-600 text-white shadow-md shadow-purple-600/30 flex items-center gap-1.5">
                  <FlaskConical className="w-3.5 h-3.5" />
                  {nav.quantLab}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 mt-2 text-xs font-mono text-slate-500">
              <span className="px-2 py-0.5 rounded bg-terminal-surface border border-terminal-border text-sky-700 dark:text-sky-400">
                {t(
                  'THETADATA FREE EOD · 1-DAY DELAYED · 本地 BSM 模型 IV',
                  'THETADATA FREE EOD · 1-DAY DELAYED · LOCAL BSM IV'
                )}
              </span>
              <span className="px-2 py-0.5 rounded bg-terminal-surface border border-terminal-border text-rose-700 dark:text-rose-400">
                {t(
                  'DTCC SEC SBSDR 与 CFTC PPD · 5年期 ISDA CDS',
                  'DTCC SEC SBSDR & CFTC PPD · 5Y ISDA CDS'
                )}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <LanguageToggle />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 md:px-6 mt-5">
        {/* Sub-Navigation Tab Strip */}
        <div className="flex flex-wrap items-center gap-2 mb-5 p-1.5 rounded-xl bg-terminal-surface border border-terminal-border font-mono text-xs">
          {TABS.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-3.5 py-2 rounded-lg transition-all flex items-center gap-2 ${
                  active
                    ? 'bg-purple-600 text-white font-bold shadow-md shadow-purple-600/25'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-900/70'
                }`}
              >
                {tab.icon}
                <span>{isZh ? tab.zh : tab.label}</span>
              </button>
            );
          })}
        </div>

        {activeTab === 'tri-pillar' && <TriPillarPanel />}
        {activeTab === 'cross-asset' && <CrossAssetPanel initialSymbol={initialSymbol} />}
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
