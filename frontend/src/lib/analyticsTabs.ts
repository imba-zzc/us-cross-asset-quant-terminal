import { Briefcase, Calendar, Compass, Database, GitCompare, History, Layers, LayoutGrid, Network } from 'lucide-react';

export const CROSS_ASSET_VIEWS = [
  { id: 'tri-pillar', zh: '三支柱联动总览', en: 'Three-pillar overview', icon: Compass, keywords: 'tri pillar macro clock lead lag' },
  { id: 'cross-asset', zh: '股债数据对比：期权 × CDS', en: 'Equity vs. credit · Options × CDS', icon: GitCompare, keywords: 'merton divergence 股债背离' },
  { id: 'breadth', zh: '板块热图与广度', en: 'Sector heatmap & breadth', icon: LayoutGrid, keywords: 'sector fear 热力图' },
  { id: 'compare', zh: '同业波动率对比', en: 'Peer volatility', icon: Layers, keywords: 'peer volatility iv' },
  { id: 'dispersion', zh: '相关性与离散度', en: 'Correlation & dispersion', icon: Network, keywords: 'correlation spy qqq smh relative skew' },
] as const;

export const DATA_OPS = [
  { id: 'calendar', zh: '宏观与财报日历', en: 'Macro & earnings calendar', icon: Calendar, keywords: 'fomc earnings qra tax nfp cpi' },
  { id: 'health', zh: '数据健康与汇总简报', en: 'Data health & daily brief', icon: Database, keywords: 'sync coverage brief 同步 覆盖' },
] as const;

export const EXTENDED_TOOLS = [
  { id: 'backtest', zh: '历史区间统计与回测', en: 'Historical statistics & backtests', icon: History, keywords: 'regime custom signal sharpe 策略 象限' },
  { id: 'portfolio', zh: '持仓记录与风控测算', en: 'Positions & portfolio risk', icon: Briefcase, keywords: 'risk hedge var positions greeks 组合 对冲' },
] as const;

export const ANALYTICS_TABS = [...CROSS_ASSET_VIEWS, ...DATA_OPS, ...EXTENDED_TOOLS];
