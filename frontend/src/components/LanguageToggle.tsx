'use client';

import React from 'react';
import { Languages } from 'lucide-react';
import { useLanguage } from './LanguageProvider';

interface LanguageToggleProps {
  className?: string;
}

export const LanguageToggle: React.FC<LanguageToggleProps> = ({ className = '' }) => {
  const { locale, mounted, setLocale } = useLanguage();

  return (
    <div
      role="group"
      aria-label={locale === 'zh' ? '语言切换' : 'Language switcher'}
      title={locale === 'zh' ? '切换界面语言 (中文 / English)' : 'Switch interface language (Chinese / English)'}
      className={`inline-flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 shrink-0 ${className}`}
    >
      <span className="pl-1.5 pr-1 text-slate-500 dark:text-slate-400 hidden sm:inline-flex items-center">
        <Languages className="w-3.5 h-3.5" />
      </span>
      <button
        type="button"
        onClick={() => setLocale('zh')}
        aria-pressed={mounted ? locale === 'zh' : undefined}
        title="切换到中文"
        className={`px-2 py-1 rounded-md text-[12px] font-mono font-semibold tracking-wider transition-all ${
          locale === 'zh'
            ? 'bg-white text-sky-700 shadow-sm border border-slate-200/80 dark:bg-sky-600 dark:text-white dark:border-transparent dark:shadow-sky-600/40'
            : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200 border border-transparent'
        }`}
      >
        中文
      </button>
      <button
        type="button"
        onClick={() => setLocale('en')}
        aria-pressed={mounted ? locale === 'en' : undefined}
        title="Switch to English"
        className={`px-2 py-1 rounded-md text-[12px] font-mono font-semibold tracking-wider transition-all ${
          locale === 'en'
            ? 'bg-white text-sky-700 shadow-sm border border-slate-200/80 dark:bg-sky-600 dark:text-white dark:border-transparent dark:shadow-sky-600/40'
            : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200 border border-transparent'
        }`}
      >
        EN
      </button>
    </div>
  );
};
