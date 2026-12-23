'use client';

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { DEFAULT_LOCALE, LANGUAGE_STORAGE_KEY, Locale } from '../lib/i18n';

export type { Locale };
export { LANGUAGE_STORAGE_KEY } from '../lib/i18n';

interface LanguageContextValue {
  locale: Locale;
  isZh: boolean;
  mounted: boolean;
  setLocale: (next: Locale) => void;
  toggleLocale: () => void;
  t: (zh: string, en: string) => string;
}

const LanguageContext = createContext<LanguageContextValue>({
  locale: DEFAULT_LOCALE,
  isZh: DEFAULT_LOCALE === 'zh',
  mounted: false,
  setLocale: () => {},
  toggleLocale: () => {},
  t: (zh, en) => (DEFAULT_LOCALE === 'zh' ? zh : en),
});

function applyLocaleToDom(locale: Locale) {
  if (typeof document !== 'undefined') {
    document.documentElement.lang = locale === 'zh' ? 'zh-CN' : 'en';
  }
}

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [locale, setLocaleState] = useState<Locale>(DEFAULT_LOCALE);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    let initial: Locale = DEFAULT_LOCALE;
    try {
      const saved = window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
      if (saved === 'zh' || saved === 'en') {
        initial = saved;
      }
    } catch {
      // Ignore storage errors
    }
    setLocaleState(initial);
    applyLocaleToDom(initial);
    setMounted(true);

    const handleStorage = (e: StorageEvent) => {
      if (e.key === LANGUAGE_STORAGE_KEY && (e.newValue === 'zh' || e.newValue === 'en')) {
        setLocaleState(e.newValue);
        applyLocaleToDom(e.newValue);
      }
    };
    window.addEventListener('storage', handleStorage);
    return () => window.removeEventListener('storage', handleStorage);
  }, []);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    applyLocaleToDom(next);
    if (document.documentElement.dataset.uqt === 'macos') {
      window.dispatchEvent(new CustomEvent('uqt-preference', { detail: { language: next } }));
    }
    try {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, next);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const toggleLocale = useCallback(() => {
    setLocale(locale === 'zh' ? 'en' : 'zh');
  }, [locale, setLocale]);

  const t = useCallback(
    (zh: string, en: string) => (locale === 'zh' ? zh : en),
    [locale]
  );

  return (
    <LanguageContext.Provider
      value={{
        locale,
        isZh: locale === 'zh',
        mounted,
        setLocale,
        toggleLocale,
        t,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
};

export function useLanguage(): LanguageContextValue {
  return useContext(LanguageContext);
}
