'use client';

import Link from 'next/link';
import { Activity, ArrowUpRight, CalendarDays, Compass, Crosshair, Database, Droplets, GitCompare, Layers, LayoutGrid, ShieldCheck, TrendingUp } from 'lucide-react';
import { OVERVIEW_LABELS } from '../lib/i18n';
import { Overview, PillarId, PillarState, pillarIds } from '../lib/overviewApi';
import { useLanguage } from './LanguageProvider';

const modules = {
  liquidity: ['/liquidity', Droplets, 'text-teal-700 dark:text-teal-300'],
  options: ['/options', Activity, 'text-sky-700 dark:text-sky-300'],
  credit: ['/cds', ShieldCheck, 'text-rose-700 dark:text-rose-300'],
  valuation: ['/valuation', TrendingUp, 'text-violet-700 dark:text-violet-300'],
  positioning: ['/positioning', Crosshair, 'text-amber-700 dark:text-amber-300'],
} as const;

const tones: Record<PillarState, string> = {
  normal: 'text-emerald-700 dark:text-emerald-300',
  stressed: 'text-rose-700 dark:text-rose-300',
  stale: 'text-amber-700 dark:text-amber-300',
  insufficient_data: 'text-orange-700 dark:text-orange-300',
  unavailable: 'text-slate-600 dark:text-slate-400',
};
export const muted = 'text-slate-600 dark:text-slate-400';
export const accent = 'text-sky-700 dark:text-cyan-300';
export const heading = 'flex items-center gap-2 text-[15px] font-semibold';
const panel = 'terminal-panel rounded-xl p-4';
const row = 'flex items-center justify-between gap-2';

export function number(value: number | null, unit = '', digits = 2) {
  if (value == null || !Number.isFinite(value)) return 'N/A';
  return value.toLocaleString('en-US', { maximumFractionDigits: digits }) + unit;
}

type Metric = [key: string, label: string, unit: string];

export function PillarGrid({ data }: { data: Overview }) {
  const { locale, t } = useLanguage();
  const copy = OVERVIEW_LABELS[locale];
  const fields: Record<PillarId, Metric[]> = {
    liquidity: [['liquidity_stress', t('流动性压力', 'Stress score'), ' / 100'], ['fed_net_liquidity_t', t('净流动性', 'Net liquidity'), ' T'], ['move_index', 'MOVE', '']],
    options: [['high_skew_pct', t('高偏度占比', 'High skew'), '%'], ['high_iv_pct', t('高 IV 占比', 'High IV'), '%'], ['spy_atm_iv_pct', 'SPY ATM IV', '%']],
    credit: [['big_tech_cds_median_bps', t('科技巨头中位', 'Big Tech median'), ' bp'], ['cdx_ig_bps', 'CDX IG', ' bp'], ['cdx_hy_bps', 'CDX HY', ' bp']],
    valuation: [['spx_pe', 'SPX P/E TTM', '×'], ['ndx_pe', 'NDX P/E TTM', '×'], ['dji_pe', 'DJI P/E TTM', '×']],
    positioning: [['cta_position_pct', t('美股 CTA', 'US equity CTA'), '%'], ['cftc_net_notional_b', t('杠杆基金净额', 'Leveraged net'), ' B'], ['cftc_percentile_3y', t('CFTC 3Y 分位', 'CFTC 3Y rank'), '%']],
  };
  return (
    <section aria-label={copy.clock} className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3 min-[1150px]:grid-cols-5">
      {pillarIds.map(id => {
        const p = data.pillars[id];
        const [href, Icon, color] = modules[id];
        const detail = p.indicators.map(i => [
          i.metric, copy.states[i.state], i.date ?? 'N/A',
          i.date ? (i.max_days != null ? `${i.age_days}/${i.max_days} ${t('天', 'days')}`
            : `${i.age_sessions}/${i.max_sessions} ${t('交易日', 'sessions')}`) : '',
          i.missing?.join(' '),
        ].filter(Boolean).join(' · ')).join('\n');
        return (
          <Link data-uqt-pillar={id} href={href} key={id} title={detail} className="terminal-card group rounded-xl px-4 py-3.5">
            <div className={row}>
              <h2 className="flex items-center gap-2 text-[15px] font-semibold">
                <Icon size={18} className={color} />{copy.titles[id]}
              </h2>
              <ArrowUpRight size={15} className="text-slate-500 group-hover:text-sky-500" />
            </div>
            <div className={`${row} mt-2 text-[11px]`}>
              <span className={`inline-flex items-center gap-1.5 rounded border border-terminal-border bg-slate-500/5 px-1.5 py-0.5 font-medium ${tones[p.state]}`}>
                <span className="h-1.5 w-1.5 rounded-full bg-current" />{copy.states[p.state]}
              </span>
              <span className={`font-mono ${muted}`}>{p.date ?? 'N/A'}</span>
            </div>
            <dl className="my-3 space-y-1.5">
              {fields[id].map(([key, label, unit]) => (
                <div className={row} key={key}>
                  <dt className={muted}>{label}</dt>
                  <dd className={`font-mono font-semibold ${p.metrics[key] == null ? muted : ''}`}>{number(p.metrics[key], unit)}</dd>
                </div>
              ))}
            </dl>
            <div className={`${row} border-t border-terminal-border pt-2 font-mono text-[11px] ${muted}`}>
              {copy.coverage}
              <div className="h-1 flex-1 overflow-hidden rounded bg-slate-200 dark:bg-slate-800">
                <div className={`h-full bg-current ${color}`} style={{ width: `${p.coverage * 100}%` }} />
              </div>
              {number(p.coverage * 100, '%', 1)}
            </div>
          </Link>
        );
      })}
    </section>
  );
}

function Pulse({ data }: { data: Overview }) {
  const { locale, t } = useLanguage();
  const copy = OVERVIEW_LABELS[locale];
  const metrics: Metric[] = [
    ['spy_atm_iv_pct', 'SPY 30D IV', '%'], ['qqq_atm_iv_pct', 'QQQ 30D IV', '%'],
    ['spy_vrp_vol', 'SPY VRP', ' vol'], ['qqq_vrp_vol', 'QQQ VRP', ' vol'],
    ['spy_term_slope_30_90', 'SPY 30D − 90D', ' vol'], ['qqq_term_slope_30_90', 'QQQ 30D − 90D', ' vol'],
    ['implied_correlation_pct', t('SPY 隐含相关性', 'SPY impl. corr.'), '%'], ['dispersion_vol_points', t('SPY 离散度', 'SPY dispersion'), ' vol'],
    ['cdx_ig_bps', 'CDX IG', ' bp'], ['cdx_hy_bps', 'CDX HY', ' bp'],
    ['fed_net_liquidity_t', t('美联储净流动性', 'Fed net liquidity'), ' T'], ['move_index', 'MOVE', ''],
    ['spx_pe', 'SPX P/E TTM', '×'], ['cta_position_pct', t('美股 CTA 仓位', 'US equity CTA'), '%'],
  ];
  const links = [
    ['tri-pillar', Compass, t('三支柱联动', 'Three pillars')], ['cross-asset', GitCompare, t('股债对比', 'Equity × CDS')],
    ['breadth', LayoutGrid, t('板块广度', 'Sector breadth')], ['compare', Layers, t('同业对比', 'Peer comparison')],
  ] as const;
  return (
    <section aria-label={copy.pulse} className={`${panel} flex min-w-0 flex-col`}>
      <h2 className={heading}><Activity className={accent} size={18} />{copy.pulse}</h2>
      <dl className="mt-2 grid flex-1 grid-cols-1 gap-x-6 sm:grid-cols-2">
        {metrics.map(([key, label, unit]) => (
          <div key={key} className={`${row} border-b border-terminal-border py-1.5`}>
            <dt>
              {label}
              {data.market_pulse_dates[key] && (
                <time className={`block font-mono text-[11px] ${muted}`}>{data.market_pulse_dates[key]}</time>
              )}
            </dt>
            <dd className={`whitespace-nowrap font-mono text-sm font-semibold ${data.market_pulse[key] == null ? muted : ''}`}>
              {number(data.market_pulse[key], unit)}
            </dd>
          </div>
        ))}
      </dl>
      <nav aria-label={copy.research} className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
        {links.map(([tab, Icon, label]) => (
          <Link key={tab} href={`/analytics?tab=${tab}`} className={`flex items-center justify-center gap-1.5 rounded-md border border-sky-500/25 bg-sky-500/5 px-1 py-2 text-center text-xs hover:bg-sky-500/15 ${accent}`}>
            <Icon size={15} />{label}
          </Link>
        ))}
      </nav>
    </section>
  );
}

function UpcomingCalendar({ data }: { data: Overview }) {
  const { locale, isZh, t } = useLanguage();
  const title = OVERVIEW_LABELS[locale].catalysts;
  return (
    <Link href="/analytics?tab=calendar" aria-label={title} className={`${panel} group`}>
      <div className={row}>
        <h2 className={`${heading} group-hover:underline`}>
          <CalendarDays className={accent} size={17} />{title}
        </h2>
        <ArrowUpRight className={accent} size={16} />
      </div>
      <ul className="mt-2 max-h-48 divide-y divide-terminal-border overflow-auto">
        {data.upcoming_catalysts.map((event, i) => (
          <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5" title={event.source}>
            <time className={`font-mono text-xs ${muted}`}>{event.event_date}</time>
            <span className={`font-mono text-xs uppercase ${accent}`}>{event.symbol || event.event_type}</span>
            <span className="min-w-32 flex-1">{isZh ? event.title_zh : event.title}</span>
            {event.scheduled && <span className={`text-[11px] ${muted}`}>
              {event.event_type === 'fomc' ? t('预定日程', 'Scheduled') : t('估算日期', 'Estimated date')}
            </span>}
          </li>
        ))}
        {!data.upcoming_catalysts.length && (
          <li className={`py-3 ${muted}`}>{t('此时间窗内暂无已收录事件', 'No recorded events in this window')}</li>
        )}
      </ul>
    </Link>
  );
}

function Freshness({ data }: { data: Overview }) {
  const { locale, t } = useLanguage();
  const copy = OVERVIEW_LABELS[locale];
  return (
    <section className={panel}>
      <Link href="/analytics?tab=health" className={`${row} group`}>
        <h2 className={`${heading} group-hover:underline`}><Database className={accent} size={17} />{copy.freshness}</h2>
        <span className={`flex items-center gap-1 text-xs ${accent}`}>{t('数据健康', 'Data health')}<ArrowUpRight size={15} /></span>
      </Link>
      <ul className="mt-2 divide-y divide-terminal-border text-xs">
        {pillarIds.map(id => {
          const info = data.data_freshness[id];
          const [href, Icon, color] = modules[id];
          const state = info.is_stale ? 'stale' : info.state;
          const current = state === 'normal' || state === 'stressed';
          const status = current ? t('未过期', 'Current') : copy.states[state];
          return (
            <li key={id}>
              <Link href={href} className="grid grid-cols-2 items-center gap-x-3 gap-y-1 rounded py-2 hover:bg-sky-500/5 sm:grid-cols-[1.25fr_5rem_1fr_5.5rem]">
                <span className="flex items-center gap-1.5 font-medium"><Icon className={color} size={14} />{copy.titles[id]}</span>
                <span className={`text-right font-mono ${muted}`}>{info.date ?? 'N/A'}</span>
                <span className="flex items-center gap-2 font-mono">
                  <progress aria-label={`${copy.titles[id]} ${copy.coverage}`} value={info.coverage} max={1}
                    className={`h-1.5 w-0 flex-1 appearance-none overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800 ${color}
                      [&::-webkit-progress-bar]:bg-transparent [&::-webkit-progress-value]:bg-current [&::-moz-progress-bar]:bg-current`} />
                  <span className="w-14 text-right">{number(info.coverage * 100, '%', 1)}</span>
                </span>
                <span className={`flex items-center justify-end gap-1 ${current ? tones.normal : tones[state]}`}>
                  {status}<ArrowUpRight size={13} />
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function Workbench({ data }: { data: Overview }) {
  return (
    <div className="grid gap-3 lg:grid-cols-[1.15fr_1fr]">
      <Pulse data={data} />
      <div className="grid min-w-0 grid-rows-[1fr_auto] gap-3">
        <UpcomingCalendar data={data} />
        <Freshness data={data} />
      </div>
    </div>
  );
}
