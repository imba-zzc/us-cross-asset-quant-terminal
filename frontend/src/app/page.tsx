'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowRight, ArrowUpRight, CircleAlert, Database, Play, Radar, RefreshCw } from 'lucide-react';
import { useLanguage } from '../components/LanguageProvider';
import { useMarketRefresh } from '../components/MarketRefreshProvider';
import { useConfigRevision } from '../components/TerminalNav';
import { accent, heading, muted, number, PillarGrid, Workbench } from '../components/OverviewPanels';
import { APP_BRAND, OVERVIEW_LABELS } from '../lib/i18n';
import { fetchOverview, Overview, pillarIds, Severity } from '../lib/overviewApi';

const severityColors = {
  critical: 'text-rose-700 dark:text-rose-300',
  warning: 'text-amber-700 dark:text-amber-300',
  info: accent,
};
const severityIds: Severity[] = ['critical', 'warning', 'info'];

function Regime({ data }: { data: Overview }) {
  const { locale, isZh, t } = useLanguage();
  const copy = OVERVIEW_LABELS[locale];
  const clock = data.regime_clock;
  const count = data.valid_pillar_count;
  const empty = pillarIds.every(id => !data.data_freshness[id].date);
  const tone = data.stressed_pillars.length ? severityColors.critical
    : clock.regime === 'broad_risk_on' ? 'text-emerald-700 dark:text-emerald-300' : accent;
  return (
    <section className="overflow-hidden rounded-xl border border-sky-500/30 bg-gradient-to-r from-sky-100 via-white to-white dark:from-[#09243b] dark:via-[#0b192c] dark:to-[#0b1322]">
      <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-4 md:px-6">
        <div className="flex items-center gap-4">
          <div className={`relative grid h-[74px] w-[74px] shrink-0 place-items-center font-mono ${tone}`}>
            <svg viewBox="0 0 80 80" className="absolute inset-0 h-full w-full" aria-hidden="true">
              <circle cx="40" cy="40" r="38" fill="none" stroke="currentColor" opacity=".23" strokeDasharray="1 3" />
              {pillarIds.map((id, i) => (
                <circle key={id} cx="40" cy="40" r="32" fill="none" stroke="currentColor" strokeWidth="4"
                  strokeLinecap="round" strokeDasharray="33 169" transform={`rotate(${-84 + i * 72} 40 40)`}
                  opacity={data.missing_pillars.includes(id) ? .19 : 1} />
              ))}
            </svg>
            <Radar size={28} strokeWidth={1.5} />
          </div>
          <div>
            <div className={`mb-1 flex flex-wrap gap-x-3 font-mono text-xs ${muted}`}>
              <span>{copy.clock}</span><time>{data.evaluated_on} ET</time>
            </div>
            <h2 className={`text-xl font-bold tracking-tight sm:text-2xl ${tone}`}>{isZh ? clock.label_zh : clock.label_en}</h2>
            <p className={`mt-1 ${muted}`}>{count ? (isZh ? clock.summary_zh : clock.summary_en) : empty ? copy.cold : copy.partial}</p>
          </div>
        </div>
        <dl className="flex w-full items-center justify-between divide-x divide-sky-500/20 text-center sm:w-auto">
          {[[copy.valid, `${count}/5`], [copy.coverage, number(data.overall_coverage * 100, '%', 1)], [copy.confidence, copy.confidenceLevel[data.confidence]]].map(([label, value]) => (
            <div key={label} className="flex-1 whitespace-nowrap px-4 sm:px-6">
              <dt className={`mb-1 text-[12px] ${muted}`}>{label}</dt>
              <dd className="font-mono text-lg font-semibold">
                {label === copy.confidence ? <span className={`rounded border border-current bg-terminal-surface/50 px-2 py-0.5 text-[13px] ${data.confidence === 'low' ? muted : accent}`}>{value}</span> : value}
              </dd>
            </div>
          ))}
        </dl>
      </div>
      {!count && (
        <div className="flex flex-wrap items-center gap-3 border-t border-sky-500/15 bg-sky-500/[.035] px-4 py-2.5 md:px-6">
          <Link href="/options?demo=1" className="inline-flex items-center gap-2 rounded-md bg-sky-700 px-3 py-2 font-semibold text-white hover:bg-sky-600 dark:bg-cyan-300 dark:text-slate-950 dark:hover:bg-cyan-200">
            <Play size={14} />{copy.demo}
          </Link>
          <Link href="/analytics?tab=health" className={`inline-flex items-center gap-2 px-1 py-1 font-medium hover:underline ${accent}`}>
            <Database size={14} />{copy.health}<ArrowRight size={14} />
          </Link>
          <span className={`text-xs sm:ml-auto ${muted}`}>{t('Demo 仅在期权页展示，不参与支柱评估。', 'Demo quotes stay in Options and are excluded from market status.')}</span>
        </div>
      )}
    </section>
  );
}

function Movers({ data, pillar, severity, setPillar, setSeverity, loading }: {
  data: Overview; pillar: string; severity: string; loading: boolean;
  setPillar: (value: string) => void; setSeverity: (value: string) => void;
}) {
  const { locale, isZh, t } = useLanguage();
  const copy = OVERVIEW_LABELS[locale];
  const columns = [
    t('模块', 'Domain'), t('标的 / 指标', 'Symbol / metric'), t('异动 / 极值说明', 'Move / extreme'), t('观测值', 'Reading'),
    t('参考基准', 'Reference'), t('观测日', 'As of'), t('数据源', 'Source'), t('查看', 'View'),
  ];
  return (
    <section className="terminal-panel overflow-hidden rounded-xl">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
        <h2 className={heading}><Radar size={18} className={accent} />{copy.radar}</h2>
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label={columns[0]} className="flex flex-wrap gap-0.5 rounded-lg border border-terminal-border bg-terminal-bg p-0.5">
            {(['', ...pillarIds] as const).map(id => (
              <button type="button" key={id} aria-pressed={pillar === id} onClick={() => setPillar(id)}
                className={`rounded-md px-2.5 py-1 text-[12px] font-medium ${pillar === id
                  ? 'bg-sky-700 text-white dark:bg-sky-400/20 dark:text-cyan-200' : muted + ' hover:bg-sky-500/10'}`}>
                {id ? copy.titles[id] : t('全部', 'All')}
              </button>
            ))}
          </div>
          <select value={severity} aria-label={t('严重度', 'Severity')} onChange={e => setSeverity(e.target.value)}
            className="rounded-md border border-terminal-border bg-terminal-bg px-2 py-1.5 text-[12px]">
            <option value="">{t('全部级别', 'All levels')}</option>
            {severityIds.map(id => <option key={id} value={id}>{copy.severity[id]}</option>)}
          </select>
        </div>
      </div>
      <div className="max-h-[390px] overflow-auto">
        <table className="w-full min-w-[930px] text-left text-[12px]">
          <thead className={`sticky top-0 bg-terminal-card ${muted}`}>
            <tr>{columns.map(col => <th key={col} scope="col" className="border-y border-terminal-border px-4 py-2 font-medium">{col}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-terminal-border">
            {!loading && data.signals.map(s => (
              <tr key={s.id} className="hover:bg-sky-500/5 [&>td]:px-4 [&>td]:py-2">
                <td className={accent}>{copy.titles[s.pillar]}</td>
                <td className="font-mono font-bold">{s.symbol}</td>
                <td><span className={`mr-2 font-medium ${severityColors[s.severity]}`}>● {copy.severity[s.severity]}</span>{isZh ? s.title_zh : s.title_en}</td>
                <td className="font-mono"><b>{number(s.metric_value, '', 4)}</b> <span className={muted}>{s.metric_label}</span></td>
                <td className={muted}>{s.reference_note}</td>
                <td className="whitespace-nowrap font-mono">{s.as_of_date}</td>
                <td className={`max-w-52 text-[11px] ${muted}`}>{s.source_label}</td>
                <td><Link className={`inline-flex rounded border border-sky-500/25 p-1 hover:bg-sky-400/15 ${accent}`}
                  aria-label={`${columns[7]} ${s.symbol} · ${isZh ? s.title_zh : s.title_en}`} href={s.href}><ArrowUpRight size={15} /></Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(loading || !data.signals.length) && (
        <div className={`flex items-center justify-center gap-2 px-4 py-5 ${muted}`} role="status">
          <Radar size={16} />{loading ? t('读取快照中…', 'Reading snapshots…') : !data.valid_pillar_count && !pillar && !severity
            ? t('暂无有效观测，等待数据同步。', 'Waiting for valid observations to sync.')
            : t('当前筛选下没有符合条件的数据异动。', 'No notable readings match these filters.')}
        </div>
      )}
    </section>
  );
}

export default function DataOverview() {
  const { locale, t } = useLanguage();
  const copy = OVERVIEW_LABELS[locale];
  const [data, setData] = useState<Overview | null>(null);
  const [days, setDays] = useState(180);
  const [pillar, setPillar] = useState('');
  const [severity, setSeverity] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(true);
  const [failed, setFailed] = useState(false);
  const jobs = useMarketRefresh();
  const revision = useConfigRevision() + Object.values(jobs).reduce((n, job) => n + job.revision, 0);

  useEffect(() => {
    document.title = `${copy.title} · ${APP_BRAND[locale].name}`;
  }, [copy, locale]);

  useEffect(() => {
    const controller = new AbortController();
    setBusy(true);
    setFailed(false);
    fetchOverview(days, pillar, severity, controller.signal)
      .then(result => { if (!controller.signal.aborted) setData(result); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [days, pillar, severity, refresh, revision]);

  return (
    <main data-uqt-overview aria-busy={busy} className="mx-auto max-w-[1600px] space-y-3 px-3 pb-16 pt-4 text-[13px] sm:px-5">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-1">
        <div>
          <div className={`mb-1 font-mono text-[11px] font-semibold uppercase tracking-[.15em] ${accent}`}>{APP_BRAND[locale].name}</div>
          <h1 className="text-2xl font-bold tracking-tight">{copy.title}</h1>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <span className={muted}>{copy.window}</span>
          <div className="flex rounded-lg border border-terminal-border bg-terminal-surface p-0.5 font-mono">
            {[[90, '3M'], [180, '6M'], [365, '1Y']].map(([value, label]) => (
              <button type="button" key={value} onClick={() => setDays(Number(value))} aria-pressed={days === value}
                className={`rounded-md px-3 py-1.5 ${days === value ? 'bg-sky-700 text-white dark:bg-sky-400/20 dark:text-cyan-200' : muted}`}>{label}</button>
            ))}
          </div>
          <button type="button" disabled={busy} onClick={() => setRefresh(r => r + 1)} className={`inline-flex items-center gap-2 rounded-lg border border-sky-500/30 bg-sky-500/10 px-3 py-2 font-semibold hover:bg-sky-500/20 disabled:opacity-60 ${accent}`}>
            <RefreshCw size={14} className={busy ? 'animate-spin' : ''} />{copy.refresh}
          </button>
        </div>
      </div>
      {failed ? (
        <div className="terminal-panel flex gap-2 rounded-lg p-5 text-amber-700 dark:text-amber-300" role="alert"><CircleAlert size={16} />{copy.error}</div>
      ) : data ? (
        <>
          <Regime data={data} />
          <PillarGrid data={data} />
          <div className={`flex flex-wrap items-center justify-between gap-1 font-mono text-[11px] ${muted}`}>
            <span>{t('期权数据', 'OPTIONS')} · {data.option_source.replace('Local BSM IV / Δ', t('本地 BSM 估算 IV / Δ', 'LOCAL BSM IV / Δ ESTIMATES'))}</span>
            <span>{t('各模块独立计时', 'Independent as-of dates')} · T = USD 10¹² · B = USD 10⁹</span>
          </div>
          <Movers data={data} pillar={pillar} setPillar={setPillar} severity={severity} setSeverity={setSeverity} loading={busy} />
          <Workbench data={data} />
        </>
      ) : <div className={`terminal-panel rounded-lg py-12 text-center ${muted}`} role="status">{t('正在读取本地五支柱观测…', 'Reading local pillar snapshots…')}</div>}
    </main>
  );
}
