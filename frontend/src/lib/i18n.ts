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
    name: `美股跨资产量化终端 v${process.env.NEXT_PUBLIC_TERMINAL_VERSION}`,
    tagline: '期权波动率 · 5Y CDS 信用 · 美元流动性 · 指数估值 · CTA/杠杆仓位 · 量化研究',
  },
  en: {
    name: `US Cross-Asset Quant Terminal v${process.env.NEXT_PUBLIC_TERMINAL_VERSION}`,
    tagline: 'Options Vol · 5Y CDS · US Liquidity · Valuations · CTA & Lev Funds · Quant Lab',
  },
};

export const NAV_LABELS: Record<
  Locale,
  {
    optionsSkew: string;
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
    optionsSkew: '期权偏度',
    cdsMonitor: 'CDS 监控',
    liquidity: '市场流动性',
    valuation: '指数估值',
    positioning: 'CTA/仓位',
    quantLab: '量化实验室',
    skewRadar: '偏度雷达',
    ivRankRadar: 'IV 分位雷达',
    matrix2d: '二维矩阵',
  },
  en: {
    optionsSkew: 'OPTIONS SKEW',
    cdsMonitor: 'CDS MONITOR',
    liquidity: 'LIQUIDITY',
    valuation: 'VALUATIONS',
    positioning: 'POSITIONING',
    quantLab: 'QUANT LAB',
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
