'use client';

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Search,
  BarChart3,
  ShieldCheck,
  Droplets,
  FlaskConical,
  FileText,
  X,
  ArrowRight,
  Sliders,
  TrendingUp,
} from 'lucide-react';
import { fetchPublicConfig } from '../lib/api';
import { getQuantTearsheetUrl } from '../lib/analyticsApi';
import { useLanguage } from './LanguageProvider';

interface CommandItem {
  id: string;
  title: string;
  subtitle: string;
  category: 'ticker' | 'cds' | 'liquidity' | 'page' | 'action';
  keywords: string;
  onSelect: () => void;
}

const LIQUIDITY_QUICK_ITEMS = [
  { id: 'sofr_iorb', zh: 'SOFR − IORB 隔夜回购利差', en: 'SOFR − IORB Spread' },
  { id: 'effr_iorb', zh: 'EFFR − IORB 联邦基金利差', en: 'EFFR − IORB Spread' },
  { id: 'sofr_dispersion', zh: 'SOFR 99%−1% 尾部离散度', en: 'SOFR Tail Dispersion' },
  { id: 'rde', zh: 'NY Fed 准备金需求弹性 RDE', en: 'NY Fed Reserve Demand Elasticity (RDE)' },
  { id: 'srf_usage', zh: 'SRF 常备回购便利使用量', en: 'Standing Repo Facility (SRF) Usage' },
  { id: 'fed_net_liquidity', zh: '美联储净流动性 (WALCL−TGA−RRP)', en: 'Fed Net Liquidity' },
  { id: 'bank_reserves', zh: '银行准备金余额 (WRESBAL)', en: 'Bank Reserve Balances' },
  { id: 'treasury_market_depth', zh: '美债市场深度 (拟合噪声 RMSE)', en: 'US Treasury Market Depth' },
  { id: 'move_index', zh: 'ICE BofA MOVE 美债波动率', en: 'ICE BofA MOVE Index' },
  { id: 'real_yield_10y', zh: '10Y TIPS 实际利率 (DFII10)', en: '10Y TIPS Real Yield' },
  { id: 'ofr_fsi', zh: 'OFR 金融压力指数', en: 'OFR Financial Stress Index' },
  { id: 'hy_oas', zh: '美国高收益债信用利差 HY OAS', en: 'US High Yield OAS' },
];

const CDS_QUICK_ENTITIES = [
  'ORCL', 'NVDA', 'MSFT', 'GOOGL', 'AMZN', 'META', 'AAPL', 'AVGO', 'AMD', 'INTC', 'DELL', 'IBM', 'CRWV', 'EQIX', 'IRM', 'DLR', 'CDX_IG', 'CDX_HY',
];

export function CommandPalette({ onSettings }: { onSettings: () => void }) {
  const router = useRouter();
  const { isZh, locale, t } = useLanguage();
  const [shortcut, setShortcut] = useState('Ctrl+K');
  useEffect(() => {
    if (document.documentElement.dataset.uqt === 'macos') setShortcut('⌘K');
  }, []);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [tickers, setTickers] = useState<string[]>([]);
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === 'Escape' && open) {
        setOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setActiveIdx(0);
    const timer = setTimeout(() => inputRef.current?.focus(), 30);
    return () => clearTimeout(timer);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    if (tickers.length === 0) {
      fetchPublicConfig()
        .then((cfg) => setTickers(cfg.tickers || []))
        .catch(() => {});
    }
  }, [open, tickers.length]);

  const commands = useMemo<CommandItem[]>(() => {
    const go = (href: string) => {
      setOpen(false);
      // A symbol search within Options should keep the user's active demo and view.
      if (href.startsWith('/options?inspect=') && window.location.pathname.replace(/\/$/, '') === '/options') {
        const current = new URLSearchParams(window.location.search);
        const target = new URL(href, window.location.origin);
        for (const key of ['demo', 'view']) {
          const value = current.get(key);
          if (value) target.searchParams.set(key, value);
        }
        router.push(target.pathname + target.search);
      } else {
        router.push(href);
      }
    };

    const items: CommandItem[] = [
      {
        id: 'nav-overview',
        title: t('跨资产总控台 (/)', 'Cross-Asset Command Center (/)'),
        subtitle: t('五支柱状态、信号与组合风控', 'Five pillars, signals and portfolio risk'),
        category: 'page',
        keywords: 'overview home cross asset 总览 首页',
        onSelect: () => go('/'),
      },
      {
        id: 'nav-options',
        title: t('期权偏度与波动率雷达 (/options)', 'Options Vol & Skew Radar (/options)'),
        subtitle: t('60 标的 30D 25Δ 偏度 / IV Rank / 2D 矩阵', '60-ticker Skew, IV Rank & 2D Matrix'),
        category: 'page',
        keywords: 'options skew iv radar matrix',
        onSelect: () => go('/options'),
      },
      {
        id: 'nav-cds',
        title: t('5Y CDS 信用利差监控 (/cds)', '5Y CDS Credit Monitor (/cds)'),
        subtitle: t('DTCC Big Tech & Neocloud 信用曲线', 'DTCC Big Tech & Neocloud Credit Curves'),
        category: 'page',
        keywords: 'cds credit dtcc spread default',
        onSelect: () => go('/cds'),
      },
      {
        id: 'nav-liquidity',
        title: t('美元市场流动性监控 (/liquidity)', 'US Market Liquidity Monitor (/liquidity)'),
        subtitle: t('28 项官方流动性指标 / 收益率曲线 / SOFR 尾部', '28 official macro indicators, yield curve & SOFR tail'),
        category: 'page',
        keywords: 'liquidity fed sofr rde move treasury yield curve',
        onSelect: () => go('/liquidity'),
      },
      {
        id: 'nav-valuation',
        title: t('美股三大指数估值走势 (/valuation)', 'US Index Valuation Trends (/valuation)'),
        subtitle: t('纳斯达克100 · 标普500 · 道琼斯30 PE / PS / PB / PCF / FCF 历史走势', 'NDX · SPX · DJI historical PE / PS / PB / PCF / FCF via SEC EDGAR'),
        category: 'page',
        keywords: 'valuation pe ps pb pcf fcf ndx spx dji nasdaq sp500 dow jones 纳斯达克 标普 道琼斯 估值',
        onSelect: () => go('/valuation'),
      },
      {
        id: 'nav-positioning',
        title: t('CTA 实时仓位与 CFTC 杠杆基金监控 (/positioning)', 'CTA & CFTC Leveraged Funds Positioning (/positioning)'),
        subtitle: t('18 品种系统化 CTA 实时仓位走势/触发位/情景推演 + 24 品种 CFTC 官方杠杆基金与管理基金净持仓', 'Systematic CTA positioning, triggers & 1W flows + Official CFTC TFF Leveraged Funds & Managed Money'),
        category: 'page',
        keywords: 'cta positioning leveraged funds cftc cot managed money futures 仓位 杠杆基金 趋势 资金流',
        onSelect: () => go('/positioning'),
      },
      {
        id: 'nav-tripillar',
        title: t('三支柱跨资产联动 (/analytics?tab=tri-pillar)', '3-Pillar Synthesis (/analytics?tab=tri-pillar)'),
        subtitle: t('流动性 × 期权恐慌 × CDS 领先滞后相关性', 'Liquidity × Options Breadth × CDS Lead-Lag'),
        category: 'page',
        keywords: 'tri pillar macro clock lead lag cross asset',
        onSelect: () => go('/analytics?tab=tri-pillar'),
      },
      {
        id: 'nav-dispersion',
        title: t('隐含相关性与离散度 (/analytics?tab=dispersion)', 'Implied Correlation & Dispersion'),
        subtitle: t('SPY/QQQ/SMH/SOXX 离散度与相对偏度排行', 'SPY/QQQ/SMH/SOXX Dispersion & Relative Skew'),
        category: 'page',
        keywords: 'dispersion correlation spy qqq smh relative skew',
        onSelect: () => go('/analytics?tab=dispersion'),
      },
      {
        id: 'nav-portfolio',
        title: t('个人持仓风控与尾部对冲 (/analytics?tab=portfolio)', 'Portfolio Risk & Tail-Hedge Desk'),
        subtitle: t('组合 Greeks / 30D VaR / SPY 25Δ Put 对冲测算', 'Portfolio Greeks, 30D VaR & 25D Put Hedge'),
        category: 'page',
        keywords: 'portfolio risk hedge var positions greeks',
        onSelect: () => go('/analytics?tab=portfolio'),
      },
      {
        id: 'nav-calendar',
        title: t('宏观政策与财报日历 (/analytics?tab=calendar)', 'Macro & Earnings Calendar'),
        subtitle: t('FOMC / QRA / 税期 TGA 抽水 / 财报同步', 'FOMC, Treasury QRA, Tax Drains & Earnings'),
        category: 'page',
        keywords: 'calendar fomc earnings qra tax nfp cpi',
        onSelect: () => go('/analytics?tab=calendar'),
      },
      {
        id: 'nav-backtest',
        title: t('3×3 象限与自定义信号回测 (/analytics?tab=backtest)', 'Regime & Custom Signal Backtester'),
        subtitle: t('去重叠冷却期 / 象限跃迁 / 宏观流动性条件回测', 'Cooldown, Transitions & Liquidity-Conditioned Backtest'),
        category: 'page',
        keywords: 'backtest regime custom signal sharpe',
        onSelect: () => go('/analytics?tab=backtest'),
      },
      {
        id: 'act-tearsheet',
        title: t('打开可打印 / PDF 每日量化研报', 'Open Printable / PDF Daily Quant Tearsheet'),
        subtitle: t('汇总三支柱快照、异动、象限跃迁与 CDS 预警', 'Three-pillar EOD report ready to print or save as PDF'),
        category: 'action',
        keywords: 'report tearsheet pdf export brief',
        onSelect: () => {
          setOpen(false);
          window.open(getQuantTearsheetUrl('html', locale), '_blank');
        },
      },
      {
        id: 'act-settings',
        title: t('打开终端设置 / 自定义规则 / 资产池管理', 'Open Terminal Settings / Alert Rules / Universe'),
        subtitle: t('配置三支柱告警阈值、SQLite 规则与定向回填', 'Thresholds, Custom SQLite Rules & Symbol Backfill'),
        category: 'action',
        keywords: 'settings rules alerts universe backfill config',
        onSelect: () => { setOpen(false); onSettings(); },
      },
    ];

    tickers.forEach((sym) => {
      items.push({
        id: `opt-${sym}`,
        title: `${sym} — ${t('期权偏度详情与策略沙盒', 'Options Audit & Strategy Sandbox')}`,
        subtitle: t('打开个股审计抽屉、二阶希腊字母与损益沙盒', 'Open Options DetailDrawer, Greeks & Payoff Sandbox'),
        category: 'ticker',
        keywords: `${sym} option skew iv greeks sandbox`,
        onSelect: () => go(`/options?inspect=${encodeURIComponent(sym)}`),
      });
    });

    CDS_QUICK_ENTITIES.forEach((sym) => {
      items.push({
        id: `cds-${sym}`,
        title: `${sym} — ${t('5Y CDS 信用曲线与 Merton 估值', '5Y CDS Curve & Merton Fair Value')}`,
        subtitle: t('查看 DTCC 成交记录、远期违约强度与股债残差', 'Inspect DTCC prints, forward hazard & Merton residual'),
        category: 'cds',
        keywords: `${sym} cds credit dtcc merton default`,
        onSelect: () => go(`/cds?inspect=${encodeURIComponent(sym)}`),
      });
    });

    LIQUIDITY_QUICK_ITEMS.forEach((ind) => {
      items.push({
        id: `liq-${ind.id}`,
        title: isZh ? ind.zh : ind.en,
        subtitle: t('美元市场流动性监控指标详情', 'US Market Liquidity Indicator Detail'),
        category: 'liquidity',
        keywords: `${ind.id} ${ind.zh} ${ind.en} liquidity macro`,
        onSelect: () => go(`/liquidity?indicator=${encodeURIComponent(ind.id)}`),
      });
    });

    return items;
  }, [tickers, isZh, locale, router, t, onSettings]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands.slice(0, 14);
    return commands
      .filter((c) => c.title.toLowerCase().includes(q) || c.keywords.toLowerCase().includes(q))
      .slice(0, 16);
  }, [commands, query]);

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        title={t('全局快捷命令面板', 'Global Command Palette') + ' (' + shortcut + ')'}
        className="fixed bottom-4 right-4 z-40 px-3 py-2 rounded-full bg-slate-900/90 dark:bg-sky-950/90 text-slate-100 border border-sky-500/50 shadow-lg hover:bg-sky-700 transition-all font-mono text-xs flex items-center gap-2 backdrop-blur"
      >
        <Search className="w-3.5 h-3.5 text-sky-400" />
        <span className="hidden sm:inline">{t('快捷跳转', 'Jump')}</span>
        <kbd className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-sky-300 border border-slate-700">{shortcut}</kbd>
      </button>
    );
  }

  const catIcon = (cat: CommandItem['category']) => {
    if (cat === 'ticker') return <BarChart3 className="w-3.5 h-3.5 text-sky-500 shrink-0" />;
    if (cat === 'cds') return <ShieldCheck className="w-3.5 h-3.5 text-rose-500 shrink-0" />;
    if (cat === 'liquidity') return <Droplets className="w-3.5 h-3.5 text-emerald-500 shrink-0" />;
    if (cat === 'action') return <Sliders className="w-3.5 h-3.5 text-amber-500 shrink-0" />;
    return <FlaskConical className="w-3.5 h-3.5 text-purple-500 shrink-0" />;
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Global Command Palette"
      onClick={() => setOpen(false)}
      className="fixed inset-0 z-[70] bg-slate-950/65 backdrop-blur-sm flex items-start justify-center pt-[12vh] p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl rounded-xl bg-white dark:bg-[#090f1d] border border-sky-500/40 shadow-2xl overflow-hidden font-mono"
      >
        <div className="flex items-center gap-2.5 px-4 py-3 border-b border-terminal-border">
          <Search className="w-4 h-4 text-sky-500 shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIdx(0);
            }}
            onKeyDown={(e) => {
              if (e.nativeEvent.isComposing) return;
              if (e.key === 'ArrowDown') {
                e.preventDefault();
                setActiveIdx((i) => Math.min(filtered.length - 1, i + 1));
              } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                setActiveIdx((i) => Math.max(0, i - 1));
              } else if (e.key === 'Enter' && filtered[activeIdx]) {
                e.preventDefault();
                filtered[activeIdx].onSelect();
              }
            }}
            placeholder={t('输入股票代码 (NVDA/ORCL)、CDS、流动性指标 (SOFR/MOVE) 或功能...', 'Search ticker (NVDA/ORCL), CDS, liquidity (SOFR/MOVE), or action...')}
            className="flex-1 bg-transparent text-xs text-slate-900 dark:text-white focus:outline-none"
          />
          <button type="button" onClick={() => setOpen(false)} className="text-slate-400 hover:text-slate-900 dark:hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="max-h-[380px] overflow-y-auto divide-y divide-terminal-border/60">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-500">
              {t('未找到匹配项。', 'No matching tickers, indicators, or commands.')}
            </div>
          ) : (
            filtered.map((item, idx) => (
              <button
                key={item.id}
                type="button"
                onClick={item.onSelect}
                onMouseEnter={() => setActiveIdx(idx)}
                className={`w-full px-4 py-2.5 text-left flex items-center justify-between gap-3 transition-colors ${
                  idx === activeIdx
                    ? 'bg-sky-50 dark:bg-sky-950/50 text-sky-900 dark:text-sky-100'
                    : 'text-slate-700 dark:text-slate-300'
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  {catIcon(item.category)}
                  <div className="min-w-0">
                    <div className="text-xs font-bold truncate">{item.title}</div>
                    <div className="text-[10px] text-slate-500 truncate">{item.subtitle}</div>
                  </div>
                </div>
                <ArrowRight className="w-3.5 h-3.5 opacity-40 shrink-0" />
              </button>
            ))
          )}
        </div>

        <div className="px-4 py-2 bg-slate-50 dark:bg-[#060b16] border-t border-terminal-border flex items-center justify-between text-[10px] text-slate-500">
          <span>↑↓ {t('选择', 'Navigate')} · Enter {t('打开', 'Open')} · Esc {t('关闭', 'Close')}</span>
          <span className="flex items-center gap-1">
            <FileText className="w-3 h-3" /> US Cross-Asset Quant Terminal
          </span>
        </div>
      </div>
    </div>
  );
};
