import { LiquidityRegime } from '../../types/liquidity';
import { Locale } from '../../lib/i18n';

export interface RegimeVisual {
  badgeClass: string;
  borderClass: string;
  textClass: string;
  strokeHex: string;
  glowHex: string;
  dotClass: string;
  barClass: string;
}

export function getRegimeVisual(status: LiquidityRegime, isDark: boolean): RegimeVisual {
  switch (status) {
    case 'loose':
      return {
        badgeClass:
          'bg-emerald-50 dark:bg-emerald-950/70 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-700/70',
        borderClass: 'border-emerald-300/70 dark:border-emerald-800/60',
        textClass: 'text-emerald-700 dark:text-emerald-400',
        strokeHex: isDark ? '#34d399' : '#059669',
        glowHex: 'rgba(52, 211, 153, 0.55)',
        dotClass: 'bg-emerald-500 dark:bg-emerald-400',
        barClass: 'bg-emerald-500 dark:bg-emerald-400',
      };
    case 'normal':
      return {
        badgeClass:
          'bg-sky-50 dark:bg-sky-950/70 text-sky-700 dark:text-sky-300 border-sky-300 dark:border-sky-700/70',
        borderClass: 'border-sky-300/70 dark:border-sky-800/60',
        textClass: 'text-sky-700 dark:text-sky-400',
        strokeHex: isDark ? '#38bdf8' : '#0284c7',
        glowHex: 'rgba(56, 189, 248, 0.55)',
        dotClass: 'bg-sky-500 dark:bg-sky-400',
        barClass: 'bg-sky-500 dark:bg-sky-400',
      };
    case 'caution':
      return {
        badgeClass:
          'bg-amber-50 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-700/70',
        borderClass: 'border-amber-300/80 dark:border-amber-700/70',
        textClass: 'text-amber-700 dark:text-amber-400',
        strokeHex: isDark ? '#fbbf24' : '#d97706',
        glowHex: 'rgba(251, 191, 36, 0.55)',
        dotClass: 'bg-amber-500 dark:bg-amber-400',
        barClass: 'bg-amber-500 dark:bg-amber-400',
      };
    case 'stress':
      return {
        badgeClass:
          'bg-rose-50 dark:bg-rose-950/75 text-rose-700 dark:text-rose-300 border-rose-300 dark:border-rose-700/70',
        borderClass: 'border-rose-300/80 dark:border-rose-700/70',
        textClass: 'text-rose-700 dark:text-rose-400',
        strokeHex: isDark ? '#fb7185' : '#e11d48',
        glowHex: 'rgba(251, 113, 133, 0.6)',
        dotClass: 'bg-rose-500 dark:bg-rose-400',
        barClass: 'bg-rose-500 dark:bg-rose-400',
      };
    case 'contextual':
      return {
        badgeClass:
          'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 border-indigo-300 dark:border-indigo-800/70',
        borderClass: 'border-indigo-300/60 dark:border-indigo-800/50',
        textClass: 'text-indigo-700 dark:text-indigo-300',
        strokeHex: isDark ? '#818cf8' : '#4f46e5',
        glowHex: 'rgba(129, 140, 248, 0.45)',
        dotClass: 'bg-indigo-500 dark:bg-indigo-400',
        barClass: 'bg-indigo-500 dark:bg-indigo-400',
      };
    default:
      return {
        badgeClass:
          'bg-slate-100 dark:bg-slate-900 text-slate-600 dark:text-slate-400 border-slate-300 dark:border-slate-700',
        borderClass: 'border-slate-300 dark:border-slate-800',
        textClass: 'text-slate-500 dark:text-slate-400',
        strokeHex: isDark ? '#64748b' : '#94a3b8',
        glowHex: 'rgba(100, 116, 139, 0.35)',
        dotClass: 'bg-slate-400 dark:bg-slate-600',
        barClass: 'bg-slate-400 dark:bg-slate-600',
      };
  }
}

export function formatFrequency(freq: string, locale: Locale): string {
  if (freq === 'daily') return locale === 'zh' ? '日频' : 'Daily';
  if (freq === 'weekly') return locale === 'zh' ? '周频' : 'Weekly';
  if (freq === 'monthly') return locale === 'zh' ? '月频' : 'Monthly';
  return freq;
}

export function formatFrequencyZh(freq: string): string {
  return formatFrequency(freq, 'zh');
}
