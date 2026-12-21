'use client';

import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import { fetchRefreshStatus } from '../lib/api';
import { fetchCdsRefreshStatus } from '../lib/cdsApi';
import { fetchLiquidityRefreshStatus } from '../lib/liquidityApi';
import { fetchPositioningRefreshStatus } from '../lib/positioningApi';
import { fetchValuationRefreshStatus } from '../lib/valuationApi';
import { fetchEarningsRefreshStatus } from '../lib/workspaceApi';
import { useLanguage } from './LanguageProvider';

const readers = {
  options: fetchRefreshStatus,
  cds: fetchCdsRefreshStatus,
  liquidity: fetchLiquidityRefreshStatus,
  positioning: fetchPositioningRefreshStatus,
  valuation: fetchValuationRefreshStatus,
  earnings: fetchEarningsRefreshStatus,
};

type Market = keyof typeof readers;
type Progress<M extends Market> = Awaited<ReturnType<typeof readers[M]>>;
type OpenResult = {
  [M in Market]: { status: string; progress?: Progress<M> };
};

async function checkOnOpen(): Promise<OpenResult> {
  const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || ''}/api/refresh/on-open`, {
    method: 'POST',
    cache: 'no-store',
  });
  if (!response.ok) throw new Error(`Open sync failed (${response.status})`);
  return response.json();
}

function useJob<M extends Market>(name: M, initial: Progress<M>, result?: OpenResult[M]) {
  const [refreshStatus, setRefreshStatus] = useState<Progress<M>>(initial);
  const [revision, setRevision] = useState(0);
  const { status, started_at, finished_at } = refreshStatus;

  useEffect(() => {
    const progress = result?.progress;
    if (!progress || (result.status === 'cooldown' && progress.status !== 'error')) return;
    // A manual refresh may have started while the opening request was in flight.
    setRefreshStatus((current) =>
      current.started_at && current.started_at >= (progress.started_at || '') ? current : progress
    );
  }, [result]);

  useEffect(() => {
    if (status !== 'running') return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await readers[name]() as Progress<M>;
        if (!active) return;
        setRefreshStatus(next);
        if (next.status !== 'running') return;
      } catch {
        // A temporary connection loss must not stop tracking the job.
      }
      if (active) timer = setTimeout(poll, 2000);
    };
    timer = setTimeout(poll, 2000);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [name, status, started_at]);

  useEffect(() => {
    if (status === 'completed' || status === 'error') setRevision((previous) => previous + 1);
  }, [status, finished_at]);

  return { refreshStatus, setRefreshStatus, revision };
}

function useJobs(result?: OpenResult) {
  const options = useJob('options', {
    status: 'idle', completed_count: 0, total_count: 0, valid_count: 0, unavailable_count: 0,
    status_message: 'Idle',
  }, result?.options);
  const cds = useJob('cds', {
    status: 'idle', completed_days: 0, total_days: 0, observations_saved: 0,
    trade_prints_processed: 0, status_message: 'Idle',
  }, result?.cds);
  const liquidity = useJob('liquidity', {
    status: 'idle', completed_sources: 0, total_sources: 0, observations_saved: 0,
    warnings: [], status_message: 'Idle',
  }, result?.liquidity);
  const positioning = useJob('positioning', {
    status: 'idle', phase: 'idle', completed_steps: 0, total_steps: 0, cta_rows_saved: 0,
    cftc_rows_saved: 0, warnings: [], status_message: '空闲', status_message_en: 'Idle',
  }, result?.positioning);
  const valuation = useJob('valuation', {
    status: 'idle', phase: 'idle', completed_items: 0, total_items: 0, series_points_saved: 0,
    constituents_saved: 0, warnings: [], status_message: '空闲', status_message_en: 'Idle',
  }, result?.valuation);
  const earnings = useJob('earnings', { status: 'idle' }, result?.earnings);
  return { options, cds, liquidity, positioning, valuation, earnings };
}

const MarketRefreshContext = createContext<ReturnType<typeof useJobs> | null>(null);

export function MarketRefreshProvider({ children }: { children: React.ReactNode }) {
  const { t } = useLanguage();
  const [result, setResult] = useState<OpenResult>();
  const [failed, setFailed] = useState(false);
  const request = useRef<Promise<OpenResult> | null>(null);
  const jobs = useJobs(result);

  useEffect(() => {
    let active = true;
    // Share the request across Strict Mode's effect replay. The root layout
    // stays mounted during navigation, so switching tabs never starts a new job.
    request.current ??= checkOnOpen();
    request.current.then((response) => {
      if (!active) return;
      setResult(response);
      setFailed(Object.values(response).some((job) => job.status === 'error'));
    }).catch(() => {
      if (active) setFailed(true);
    });
    return () => { active = false; };
  }, []);

  return (
    <MarketRefreshContext.Provider value={jobs}>
      {failed && (
        <div role="alert" className="bg-amber-950 text-amber-200 text-xs text-center p-2 font-mono">
          {t('部分自动更新未能启动，已保留缓存。可使用各页面的刷新按钮重试。',
            'Some automatic updates could not start. Cached data is retained. Retry from the relevant dashboard.')}
        </div>
      )}
      {children}
    </MarketRefreshContext.Provider>
  );
}

export function useMarketRefresh() {
  const jobs = useContext(MarketRefreshContext);
  if (!jobs) throw new Error('Missing MarketRefreshProvider');
  return jobs;
}
