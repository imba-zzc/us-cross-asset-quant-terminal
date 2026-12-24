export type Locale = 'zh' | 'en';

export const LANGUAGE_STORAGE_KEY = 'options-dashboard-language';
export const DEFAULT_LOCALE: Locale = 'zh';

export function tr(locale: Locale, zh: string, en: string): string {
  return locale === 'zh' ? zh : en;
}

export const APP_BRAND: Record<
  Locale,
  {
    name: string;
    tagline: string;
  }
> = {
  zh: {
    name: `美股跨资产数据看板 v${process.env.NEXT_PUBLIC_TERMINAL_VERSION}`,
    tagline: '美元流动性 · 期权波动率 · 5Y CDS 信用 · 指数估值 · CTA/CFTC 仓位 · 跨资产数据汇总',
  },
  en: {
    name: `US Cross-Asset Market Monitor v${process.env.NEXT_PUBLIC_TERMINAL_VERSION}`,
    tagline: 'US Liquidity · Options Vol · 5Y CDS · Index Valuations · CTA & CFTC Positioning · Cross-Asset Data',
  },
};

export const NAV_LABELS: Record<
  Locale,
  {
    overview: string;
    options: string;
    cdsMonitor: string;
    liquidity: string;
    valuation: string;
    positioning: string;
    quantLab: string;
    skewRadar: string;
    ivRankRadar: string;
    matrix2d: string;
  }
> = {
  zh: {
    overview: '数据总览',
    options: '期权波动率',
    cdsMonitor: 'CDS 信用',
    liquidity: '美元流动性',
    valuation: '指数估值',
    positioning: 'CTA / 仓位',
    quantLab: '跨资产对比',
    skewRadar: '偏度雷达',
    ivRankRadar: 'IV 分位雷达',
    matrix2d: '二维矩阵',
  },
  en: {
    overview: 'OVERVIEW',
    options: 'OPTIONS VOL',
    cdsMonitor: 'CDS CREDIT',
    liquidity: 'LIQUIDITY',
    valuation: 'VALUATIONS',
    positioning: 'CTA / CFTC',
    quantLab: 'CROSS-ASSET',
    skewRadar: 'SKEW RADAR',
    ivRankRadar: 'IV RANK RADAR',
    matrix2d: '2D MATRIX',
  },
};

export const SECTOR_LABELS_MAP: Record<string, { zh: string; en: string }> = {
  mag7: { zh: '科技七巨头', en: 'Mag 7' },
  ai_semis: { zh: 'AI 与半导体', en: 'AI & Semis' },
  cloud_tech: { zh: '云计算与科技', en: 'Cloud & Tech' },
  crypto_fintech: { zh: '加密与金融科技', en: 'Crypto & Fintech' },
  space_defense: { zh: '航天与国防', en: 'Space & Defense' },
  broad_etf: { zh: 'ETF 与宏观', en: 'ETFs & Macro' },
  value_health: { zh: '金融与医疗', en: 'Fin & Health' },
};

export function localizeSector(sectorId: string, locale: Locale, fallback?: string): string {
  const entry = SECTOR_LABELS_MAP[sectorId];
  if (entry) return locale === 'zh' ? entry.zh : entry.en;
  return fallback || sectorId;
}

export const REGIME_SHORT_LABELS: Record<string, { zh: string; en: string }> = {
  high_high: { zh: '恐慌对冲', en: 'Panic Hedge' },
  high_balanced: { zh: '事件冲击', en: 'Event Shock' },
  high_low: { zh: 'Gamma 轧空', en: 'Gamma Squeeze' },
  neutral_high: { zh: '下行偏斜', en: 'Downside Bias' },
  neutral_balanced: { zh: '稳健均衡', en: 'Equilibrium' },
  neutral_low: { zh: '温和偏多', en: 'Mild Bull' },
  low_high: { zh: '潜伏防守', en: 'Silent Hedge' },
  low_balanced: { zh: '低波蓄势', en: 'Quiet Consol' },
  low_low: { zh: '波动压缩', en: 'Compressed' },
};

export function localizeRegimeShort(key: string | null | undefined, locale: Locale): string {
  if (!key) return 'N/A';
  const entry = REGIME_SHORT_LABELS[key];
  if (!entry) return key;
  return locale === 'zh' ? entry.zh : entry.en;
}

export function localizeSkewClass(cls: string | null | undefined, locale: Locale): string {
  if (!cls) return 'N/A';
  const map: Record<string, { zh: string; en: string }> = {
    high: { zh: '高看跌偏度', en: 'HIGH' },
    balanced: { zh: '平衡偏度', en: 'BALANCED' },
    low: { zh: '低看跌偏度', en: 'LOW' },
    unavailable: { zh: '不可用', en: 'UNAVAILABLE' },
  };
  const entry = map[cls.toLowerCase()];
  return entry ? (locale === 'zh' ? entry.zh : entry.en) : cls.toUpperCase();
}

export function localizeIvClass(cls: string | null | undefined, locale: Locale): string {
  if (!cls) return 'N/A';
  const map: Record<string, { zh: string; en: string }> = {
    high: { zh: '高波动', en: 'HIGH VOL' },
    neutral: { zh: '中性波动', en: 'NEUTRAL VOL' },
    low: { zh: '低波动', en: 'LOW VOL' },
    unavailable: { zh: '不可用', en: 'N/A VOL' },
  };
  const entry = map[cls.toLowerCase()];
  return entry ? (locale === 'zh' ? entry.zh : entry.en) : cls.toUpperCase();
}

export function localizeCdsCategory(cat: string, locale: Locale): string {
  const map: Record<string, { zh: string; en: string }> = {
    big_tech: { zh: '科技巨头', en: 'BIG TECH' },
    neocloud: { zh: '新云 / 算力', en: 'NEOCLOUD' },
    benchmark: { zh: '指数基准', en: 'BENCHMARK' },
  };
  const entry = map[cat];
  return entry ? (locale === 'zh' ? entry.zh : entry.en) : cat.replace('_', ' ').toUpperCase();
}

export function formatDelayBadge(delay: string, forceMock: boolean, locale: Locale): string {
  if (forceMock) {
    return locale === 'zh' ? '演示数据 (MOCK)' : 'DEMO DATA';
  }
  const norm = delay.toLowerCase();
  if (norm === '1_day' || norm === '1 day' || norm === '1-day') {
    // Preserve explicit 1-DAY DELAYED disclosure per project rules
    return locale === 'zh' ? '1-DAY DELAYED (延迟1日)' : '1-DAY DELAYED';
  }
  return delay.toUpperCase().replace(/_/g, ' ');
}

export function formatSyncTimestamp(iso: string | null | undefined, locale: Locale): string {
  if (!iso) return locale === 'zh' ? '未同步' : 'Not Synced';
  try {
    const dt = new Date(iso);
    if (Number.isNaN(dt.getTime())) return iso;
    return dt.toLocaleString(locale === 'zh' ? 'zh-CN' : 'en-US', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export const OVERVIEW_LABELS = {
  zh: {
    title: '跨资产数据总览', clock: '五维市场数据状态', valid: '有效支柱', coverage: '覆盖率', confidence: '置信度',
    confidenceLevel: { high: '高', medium: '中', low: '低' },
    cold: '本地数据库尚未同步市场观测数据',
    partial: '尚无支柱通过有效性检查，请检查观测日期和数据覆盖。',
    demo: '体验期权内存 Demo', health: '查看数据健康与同步指南',
    titles: { liquidity: '美元流动性', options: '期权波动率', credit: '5Y CDS 信用', valuation: '指数估值', positioning: 'CTA / CFTC 仓位' },
    states: { normal: '正常', stressed: '承压', stale: '已过期', insufficient_data: '数据不足', unavailable: '待同步' },
    severity: { critical: '紧急', warning: '预警', info: '提示' },
    radar: '今日关键数据异动与极值', pulse: '跨资产核心数据快照',
    catalysts: '未来 14 天宏观与财报日历', freshness: '数据源新鲜度与覆盖', research: '跨资产对比入口',
    window: '股债回看', refresh: '刷新', error: '无法读取本地数据总览，请检查后端服务后重试。',
  },
  en: {
    title: 'Cross-Asset Data Overview', clock: 'Five-domain market status', valid: 'Valid pillars', coverage: 'Coverage', confidence: 'Confidence',
    confidenceLevel: { high: 'High', medium: 'Medium', low: 'Low' },
    cold: 'No market observations have been synced to the local database.',
    partial: 'No pillar passed validation. Check observation dates and coverage.',
    demo: 'Try in-memory options demo', health: 'Data health & sync guide',
    titles: { liquidity: 'US liquidity', options: 'Options volatility', credit: '5Y CDS credit', valuation: 'Index valuations', positioning: 'CTA / CFTC' },
    states: { normal: 'Normal', stressed: 'Stressed', stale: 'Stale', insufficient_data: 'Insufficient', unavailable: 'Pending' },
    severity: { critical: 'Critical', warning: 'Warning', info: 'Info' },
    radar: 'Notable daily movers & extremes', pulse: 'Cross-asset market snapshot',
    catalysts: 'Macro & earnings calendar · next 14 days', freshness: 'Data freshness & coverage', research: 'Cross-asset views',
    window: 'Equity × CDS', refresh: 'Refresh', error: 'Data overview unavailable. Check the local API and retry.',
  },
};
