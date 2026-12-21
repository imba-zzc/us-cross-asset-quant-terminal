'use client';

import React from 'react';
import { Moon, Sun } from 'lucide-react';
import { useTheme } from './ThemeProvider';
import { useLanguage } from './LanguageProvider';

interface ThemeToggleProps {
  className?: string;
}

export const ThemeToggle: React.FC<ThemeToggleProps> = ({ className = '' }) => {
  const { theme, mounted, setTheme } = useTheme();
  const { t } = useLanguage();

  return (
    <div
      role="group"
      aria-label={t('主题切换', 'Theme switcher')}
      className={`inline-flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 shrink-0 ${className}`}
    >
      <button
        type="button"
        onClick={() => setTheme('dark')}
        aria-pressed={mounted ? theme === 'dark' : undefined}
        title={t('深色模式', 'Dark Mode')}
        className="px-2 py-1 rounded-md text-[12px] font-mono font-semibold tracking-wider transition-all flex items-center gap-1 text-slate-600 hover:text-slate-900 dark:bg-sky-600 dark:text-white dark:shadow-sm dark:shadow-sky-600/40"
      >
        <Moon className="w-3.5 h-3.5" />
        <span className="hidden sm:inline">{t('深色', 'DARK')}</span>
      </button>
      <button
        type="button"
        onClick={() => setTheme('light')}
        aria-pressed={mounted ? theme === 'light' : undefined}
        title={t('浅色模式', 'Light Mode')}
        className="px-2 py-1 rounded-md text-[12px] font-mono font-semibold tracking-wider transition-all flex items-center gap-1 bg-white text-amber-600 shadow-sm border border-slate-200/80 dark:bg-transparent dark:text-slate-400 dark:border-transparent dark:shadow-none dark:hover:text-slate-200"
      >
        <Sun className="w-3.5 h-3.5" />
        <span className="hidden sm:inline">{t('浅色', 'LIGHT')}</span>
      </button>
    </div>
  );
};
