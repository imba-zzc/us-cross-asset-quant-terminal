'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useConfigRevision } from '../../components/TerminalNav';
import {
  FlaskConical,
  GitCompare,
  LayoutGrid,
  Layers,
  History,
  Database,
  Compass,
  Network,
  Briefcase,
  Calendar,
} from 'lucide-react';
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
  const { isZh, t } = useLanguage();
  const revision = useConfigRevision();
  const params = useSearchParams();
  const activeTab = TABS.find(tab => tab.id === params.get('tab'))?.id ?? 'tri-pillar';
  const initialSymbol = params.get('symbol')?.trim().toUpperCase() || '';
  const days = Number(params.get('lookback'));
  const lookback = days === 90 || days === 365 ? days : 180;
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
  }, [revision]);

  return (
    <div className="min-h-screen bg-terminal-bg pb-12">
      <main className="mx-auto max-w-[1600px] px-4 pt-5 md:px-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h1 className="flex items-center gap-2 text-xl font-bold">
            <FlaskConical className="text-purple-500" />{t('量化研究实验室', 'Quantitative Research Lab')}
          </h1>
          <span className="font-mono text-xs text-slate-600 dark:text-slate-400">
            THETADATA FREE EOD · 1-DAY DELAYED · {t('本地 BSM 估算 IV / Δ', 'LOCAL BSM IV / Δ')} · DTCC 5Y CDS
          </span>
        </div>
        <div className="terminal-panel mb-5 rounded-lg px-3 font-mono text-xs">
          {[t('跨资产研究与建模', 'Research & models'), t('日历与数据运维', 'Calendar & data')].map((group, index) => (
            <nav key={group} aria-label={group} className="flex flex-wrap items-center gap-1 py-2 first:border-b first:border-terminal-border">
              <strong className="w-36 text-slate-600 dark:text-slate-400">{group}</strong>
              {TABS.filter(tab => ['calendar', 'health'].includes(tab.id) === (index === 1)).map(tab => (
                <Link key={tab.id} href={`/analytics?tab=${tab.id}`} scroll={false}
                  aria-current={activeTab === tab.id ? 'page' : undefined}
                  className={`flex items-center gap-1.5 rounded-md px-2.5 py-2 ${activeTab === tab.id
                    ? 'bg-purple-600 font-semibold text-white' : 'hover:bg-purple-500/10'}`}>
                  {tab.icon}{isZh ? tab.zh : tab.label}
                </Link>
              ))}
            </nav>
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
