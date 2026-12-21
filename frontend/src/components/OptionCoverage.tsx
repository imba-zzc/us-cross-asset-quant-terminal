'use client';

import Link from 'next/link';
import { Activity, ChevronRight } from 'lucide-react';
import { useLanguage } from './LanguageProvider';
import type { OptionCoverageData } from '../types/analytics';

export function OptionCoverage({ stats: s, detailed = false, replay = false }: {
  stats: OptionCoverageData; detailed?: boolean; replay?: boolean;
}) {
  const { t } = useLanguage();
  const percent = (x: number | null) => x == null ? 'N/A' : x.toFixed(2) + '%';
  const frac = (n: number, d: number) => d > 0 ? n + ' / ' + d : 'N/A';
  const cards = [
    [t('有效标的', 'Valid tickers'), frac(s.latest_valid, s.universe_size), percent(s.latest_valid_pct)],
    [t('90D 期限结构', '90D term'), frac(s.latest_term, s.latest_valid), t('历史', 'History') + ' ' + percent(s.term_90d_coverage_pct)],
    [t('完整微笑', 'Two-wing smile'), frac(s.latest_smile, s.latest_valid), t('历史', 'History') + ' ' + percent(s.smile_coverage_pct)],
    [t('历史整日缺口', 'Missing sessions'), s.latest_date ? s.missing_sessions.length : 'N/A', t('异常记录', 'Anomalies') + ' ' + s.anomalous_rows],
  ];
  const job = s.repair;
  const stale = Boolean(!replay && s.lag_sessions);
  return (
    <section aria-label={t('期权数据覆盖', 'Option coverage')} className="terminal-panel rounded-xl mb-4 border border-sky-500/25">
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-[1.3fr_repeat(4,1fr)_auto] items-center gap-3 p-3.5">
        <div className="col-span-2 md:col-span-3 xl:col-span-1">
          <div className="flex items-center gap-2 text-xs font-semibold text-sky-600 dark:text-sky-400">
            <Activity className="w-4 h-4" />{t('期权数据覆盖', 'Option coverage')} · {s.latest_date || 'N/A'}
          </div>
          <div className={'text-[11px] mt-1 ' + (stale ? 'text-amber-500' : 'text-slate-500')}>
            {replay ? t('历史回放', 'Historical replay') : t('应有估值日', 'Expected EOD') + ' ' + s.expected_date}
            {stale && ' · ' + t('滞后 ' + s.lag_sessions + ' 个交易日', s.lag_sessions + ' sessions behind')}
          </div>
        </div>
        {cards.map(([name, value, detail]) => (
          <div key={name} className="border-l border-terminal-border pl-3">
            <div className="text-[11px] text-slate-500">{name}</div>
            <div className="flex items-baseline flex-wrap gap-x-2 font-mono tabular-nums">
              <b className="text-sm text-slate-900 dark:text-slate-100">{value}</b>
              <span className="text-[11px] text-slate-500">{detail}</span>
            </div>
          </div>
        ))}
        {!detailed && <Link href="/analytics/?tab=health" className="text-xs text-sky-600 dark:text-sky-400 inline-flex items-center">
          {t('查看诊断', 'Diagnostics')}<ChevronRight className="w-4 h-4" />
        </Link>}
      </div>
      {(detailed || s.latest_missing.length > 0 || s.latest_anomalies > 0 || job) &&
        <div className="border-t border-terminal-border px-4 py-2 text-xs text-slate-600 dark:text-slate-400 leading-6">
          {s.latest_missing.length > 0 && <div className="text-amber-600 dark:text-amber-400">{t('当日缺记录', 'Missing rows')} · {s.latest_missing.join(', ')}</div>}
          {s.latest_anomalies > 0 && <div className="text-amber-600 dark:text-amber-400">{t('当日异常', 'Snapshot anomalies')} · {s.latest_anomalies}</div>}
          {job && <div className="font-mono text-sky-600 dark:text-sky-400">
            {t('历史补录', 'History repair')} · {job.status} · {job.completed} / {job.windows} {t('批次', 'batches')} · {t('失败', 'Errors')} {job.errors}
          </div>}
          {detailed && <>
            <div>{t('历史有效记录', 'Valid history')} {s.valid_rows.toLocaleString()} · 90D {s.term_90d_rows.toLocaleString()} ({s.term_days}D) · {t('完整微笑', 'Full smile')} {s.full_smile_rows.toLocaleString()} ({s.smile_days}D)</div>
            <div>{t('历史覆盖率按有效记录计算。完整微笑要求带报价的 ATM 及两翼，未纳入三点近似。', 'Coverage uses valid records. A full smile requires quoted ATM and both wings. Reconstructed points are excluded.')}</div>
            {Object.keys(s.latest_failures).length > 0 && <div>{t('当日无效原因', 'Snapshot rejections')} · {Object.entries(s.latest_failures).map(([k,v]) => k + ' × ' + v).join(' · ')}</div>}
            {Object.keys(s.anomalies).length > 0 && <div>{t('历史异常', 'History issues')} · {Object.entries(s.anomalies).map(([k,v]) => k + ' × ' + v).join(' · ')}</div>}
            {!!s.quote_mismatches.length && <div className="text-amber-600 dark:text-amber-400">
              {t('来源合约复价偏差', 'Source quote repricing error')} &gt; ${s.reprice_tolerance_usd} · {s.quote_mismatches.map(x => x.symbol + ' ' + x.date + ' × ' + x.contracts).join(' · ')}
            </div>}
            {!!s.missing_sessions.length && <div>{t('缺失交易日', 'Missing sessions')} · {s.missing_sessions.join(', ')}</div>}
          </>}
        </div>}
    </section>
  );
}
