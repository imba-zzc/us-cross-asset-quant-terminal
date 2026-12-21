export type Theme = 'dark' | 'light';

export const THEME_STORAGE_KEY = 'options-dashboard-theme';

/**
 * Adapts bright/pastel dark-mode chart series hex colors for high contrast on light canvases.
 * In dark mode, the original configured color is returned verbatim.
 */
const LIGHT_SERIES_COLOR_MAP: Record<string, string> = {
  '#cbd5e1': '#475569',
  '#94a3b8': '#64748b',
  '#fbbf24': '#d97706',
  '#eab308': '#ca8a04',
  '#38bdf8': '#0284c7',
  '#60a5fa': '#2563eb',
  '#2dd4bf': '#0d9488',
  '#34d399': '#059669',
  '#22c55e': '#16a34a',
  '#c084fc': '#9333ea',
  '#f472b6': '#db2777',
  '#fb7185': '#e11d48',
  '#fb923c': '#ea580c',
  '#818cf8': '#4f46e5',
  '#06b6d4': '#0891b2',
};

export function resolveChartColor(hex: string, isDark: boolean): string {
  if (isDark || !hex) return hex;
  return LIGHT_SERIES_COLOR_MAP[hex.toLowerCase()] ?? hex;
}
