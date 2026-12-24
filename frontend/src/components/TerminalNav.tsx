'use client';

import { createContext, Suspense, useCallback, useContext, useEffect, useState } from 'react';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { Activity, ChartNoAxesCombined, Crosshair, Droplets, FileText, FlaskConical, LayoutDashboard, Settings2, ShieldCheck, TrendingUp } from 'lucide-react';
import { fetchPublicConfig } from '../lib/api';
import { getQuantTearsheetUrl } from '../lib/analyticsApi';
import { APP_BRAND, NAV_LABELS } from '../lib/i18n';
import type { PublicConfig } from '../types/dashboard';
import { useLanguage } from './LanguageProvider';
import { LanguageToggle } from './LanguageToggle';
import { ThemeToggle } from './ThemeToggle';
import { CommandPalette } from './CommandPalette';

const SettingsModal = dynamic(() => import('./SettingsModal').then(m => m.SettingsModal));
const ConfigRevision = createContext(0);
export const useConfigRevision = () => useContext(ConfigRevision);

const pages = [
  ['/', 'overview', LayoutDashboard],
  ['/options', 'options', Activity],
  ['/cds', 'cdsMonitor', ShieldCheck],
  ['/liquidity', 'liquidity', Droplets],
  ['/valuation', 'valuation', TrendingUp],
  ['/positioning', 'positioning', Crosshair],
  ['/analytics', 'quantLab', FlaskConical],
] as const;

function QueryActions({ openSettings }: { openSettings: () => void }) {
  const params = useSearchParams();
  const path = usePathname();
  const router = useRouter();
  useEffect(() => {
    const query = new URLSearchParams(params);
    const symbol = query.get('inspect') || query.get('symbol');
    if (path === '/' && symbol) {
      query.delete('symbol');
      query.set('inspect', symbol);
      router.replace('/options?' + query.toString());
    } else if (query.get('openSettings') === '1') {
      openSettings();
      query.delete('openSettings');
      window.history.replaceState(null, '', path + (query.size ? '?' + query : ''));
    }
  }, [params, path, openSettings, router]);
  return null;
}

export function TerminalNav({ children }: { children: React.ReactNode }) {
  const { t, locale } = useLanguage();
  const path = usePathname().replace(/\/$/, '') || '/';
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const [revision, setRevision] = useState(0);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const openSettings = useCallback(() => setOpen(true), []);
  useEffect(() => {
    if (!open) return;
    let active = true;
    setFailed(false);
    fetchPublicConfig().then(c => { if (active) setConfig(c); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [open]);

  const report = t('每日研报', 'Daily brief');
  const settings = t('终端设置', 'Terminal settings');
  const action = 'inline-flex items-center gap-1.5 rounded-md p-2 text-slate-600 dark:text-slate-300 hover:bg-sky-500/10 hover:text-sky-600 dark:hover:text-sky-300';
  return (
    <ConfigRevision.Provider value={revision}>
      <header className="lg:sticky top-0 z-30 border-b border-terminal-border bg-terminal-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-2 px-3 py-2 xl:px-5 lg:flex-nowrap">
          <Link href="/" title={APP_BRAND[locale].name} aria-label={APP_BRAND[locale].name} className="flex items-center gap-2 font-mono font-bold tracking-wider text-sky-700 dark:text-cyan-300">
            <ChartNoAxesCombined className="h-7 w-7" />
            <span className="hidden sm:block lg:hidden xl:block">UQT</span>
          </Link>
          <nav aria-label={t('终端导航', 'Terminal navigation')} className="order-last flex w-full flex-wrap items-center gap-0.5 font-mono text-[12px] font-semibold lg:order-none lg:w-auto lg:flex-1 lg:flex-nowrap min-[1360px]:text-[13px] 2xl:text-xs">
            {pages.map(([href, key, Icon]) => (
              <div key={href} className={key === 'options' || key === 'quantLab' ? 'ml-0.5 border-l border-terminal-border pl-1 xl:ml-1 xl:pl-2' : ''}>
                <Link href={href} aria-current={path === href ? 'page' : undefined}
                  className={`flex items-center gap-1.5 whitespace-nowrap rounded-md px-1.5 py-1.5 xl:px-2 xl:py-2 2xl:px-3 ${path === href
                    ? 'bg-sky-100 text-sky-800 ring-1 ring-inset ring-sky-400/40 dark:bg-sky-400/15 dark:text-cyan-300'
                    : 'text-slate-600 hover:bg-sky-500/10 dark:text-slate-300 dark:hover:text-white'}`}>
                  <Icon className="hidden h-4 w-4 xl:block" />
                  {NAV_LABELS[locale][key]}
                </Link>
              </div>
            ))}
          </nav>
          <div className="flex items-center gap-1 text-xs font-medium">
            <a className={action} title={report} aria-label={report} href={getQuantTearsheetUrl('html', locale)} target="_blank" rel="noreferrer">
              <FileText size={16} /><span className="hidden min-[1360px]:inline">{report}</span>
            </a>
            <button type="button" className={action} title={settings} aria-label={settings} onClick={openSettings}><Settings2 size={17} /></button>
            <LanguageToggle /><ThemeToggle />
          </div>
        </div>
      </header>
      <Suspense><QueryActions openSettings={openSettings} /></Suspense>
      {children}
      <CommandPalette key={revision} onSettings={openSettings} />
      {open && config && <SettingsModal isOpen config={config} onClose={() => { setOpen(false); setConfig(null); }}
        onConfigUpdated={next => { setConfig(next); setRevision(n => n + 1); }} />}
      {open && !config && (
        <div className="fixed inset-0 z-50 grid place-content-center bg-slate-950/60" role="status">
          <div className="rounded-lg border border-terminal-border bg-terminal-card p-5 text-sm">
            {failed ? t('无法加载设置', 'Settings unavailable') : t('正在读取设置…', 'Loading settings…')}
            <button type="button" className={action} onClick={() => setOpen(false)}>{t('关闭', 'Close')}</button>
          </div>
        </div>
      )}
    </ConfigRevision.Provider>
  );
}
