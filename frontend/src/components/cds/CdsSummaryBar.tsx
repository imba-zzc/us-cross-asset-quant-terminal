'use client';

import React from 'react';
import { Server, Cpu, TrendingUp, Activity } from 'lucide-react';
import { CdsDashboardSummary, CdsEntityOverview } from '../../types/cds';
import { useLanguage } from '../LanguageProvider';

interface CdsSummaryBarProps {
  summary: CdsDashboardSummary;
  entities?: CdsEntityOverview[];
  onSelectCategory?: (category: string) => void;
}

export const CdsSummaryBar: React.FC<CdsSummaryBarProps> = ({
  summary,
  entities = [],
  onSelectCategory,
}) => {
  const { t } = useLanguage();
  const moverSign =
    summary.widest_mover_30d_bps != null && summary.widest_mover_30d_bps >= 0 ? '+' : '';
  const leaderEnt = summary.neocloud_leader_symbol
    ? entities.find((e) => e.symbol === summary.neocloud_leader_symbol)
    : undefined;
  const leaderCpnLabel = leaderEnt
    ? `${leaderEnt.standard_coupon_bps >= 500 ? 'HY' : 'IG'} ${Math.round(leaderEnt.standard_coupon_bps)}bp Cpn`
    : '5Y SNAC';

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
      {/* Card 1: Big Tech Median */}
      <button
        type="button"
        onClick={() => onSelectCategory?.('big_tech')}
        className="text-left p-4 rounded-xl terminal-panel hover:border-sky-500/60 transition-all group"
      >
        <div className="flex items-center justify-between mb-2">
          <span className="text-[13px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400">
            {t('科技巨头 5Y 中位数', 'Big Tech 5Y Median')}
          </span>
          <Cpu className="w-4 h-4 text-sky-600 dark:text-sky-400 group-hover:scale-110 transition-transform" />
        </div>
        <div className="flex items-baseline gap-2 font-mono">
          <span className="text-2xl font-bold text-sky-700 dark:text-sky-300">
            {summary.big_tech_median_bps != null
              ? `${summary.big_tech_median_bps.toFixed(1)}`
              : 'N/A'}
          </span>
          {summary.big_tech_median_bps != null && (
            <span className="text-xs text-slate-500">bps</span>
          )}
        </div>
        <div className="mt-2 flex items-center justify-between text-[13px] font-mono text-slate-500">
          <span>
            {t('活跃发行人:', 'Active Issuers:')}{' '}
            <strong className="text-slate-800 dark:text-slate-300">
              {summary.big_tech_active_count}/{summary.big_tech_total_count}
            </strong>
          </span>
          {summary.cdx_ig_bps != null && summary.big_tech_median_bps != null && (
            <span
              className={
                summary.big_tech_median_bps > summary.cdx_ig_bps
                  ? 'text-amber-700 dark:text-amber-400'
                  : 'text-emerald-700 dark:text-emerald-400'
              }
            >
              {summary.big_tech_median_bps - summary.cdx_ig_bps >= 0 ? '+' : ''}
              {(summary.big_tech_median_bps - summary.cdx_ig_bps).toFixed(0)} vs IG
            </span>
          )}
        </div>
      </button>

      {/* Card 2: Neocloud Stress Leader */}
      <button
        type="button"
        onClick={() => onSelectCategory?.('neocloud')}
        className="text-left p-4 rounded-xl terminal-panel hover:border-rose-500/60 transition-all group"
      >
        <div className="flex items-center justify-between mb-2">
          <span className="text-[13px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400">
            {t('新云 / 算力最高利差', 'Neocloud Peak Spread')}
          </span>
          <Server className="w-4 h-4 text-rose-600 dark:text-rose-400 group-hover:scale-110 transition-transform" />
        </div>
        <div className="flex items-baseline gap-2 font-mono">
          <span className="text-2xl font-bold text-rose-600 dark:text-rose-400">
            {summary.neocloud_leader_bps != null
              ? `${summary.neocloud_leader_bps.toFixed(0)}`
              : 'N/A'}
          </span>
          {summary.neocloud_leader_bps != null && (
            <span className="text-xs text-slate-500">bps</span>
          )}
          {summary.neocloud_leader_symbol && (
            <span className="ml-auto px-2 py-0.5 text-[12px] rounded bg-rose-50 dark:bg-rose-950/80 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800/70">
              {summary.neocloud_leader_symbol}
            </span>
          )}
        </div>
        <div className="mt-2 flex items-center justify-between gap-2 text-[13px] font-mono text-slate-500">
          <span className="truncate">
            {t('活跃新云 / 数据中心:', 'Active Neocloud / DC:')}{' '}
            <strong className="text-slate-800 dark:text-slate-300">
              {summary.neocloud_active_count}/{summary.neocloud_total_count}
            </strong>
          </span>
          <span className="text-rose-600/90 dark:text-rose-400/80 whitespace-nowrap shrink-0">
            {leaderCpnLabel}
          </span>
        </div>
      </button>

      {/* Card 3: 30D Widest Mover */}
      <div className="p-4 rounded-xl terminal-panel">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[13px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400">
            {t('30日最大走阔标的', '30D Widest Mover')}
          </span>
          <TrendingUp className="w-4 h-4 text-amber-600 dark:text-amber-400" />
        </div>
        <div className="flex items-baseline gap-2 font-mono">
          <span
            className={`text-2xl font-bold ${
              summary.widest_mover_30d_bps != null && summary.widest_mover_30d_bps > 0
                ? 'text-amber-600 dark:text-amber-400'
                : summary.widest_mover_30d_bps != null
                ? 'text-emerald-600 dark:text-emerald-400'
                : 'text-slate-500 dark:text-slate-400'
            }`}
          >
            {summary.widest_mover_30d_bps != null
              ? `${moverSign}${summary.widest_mover_30d_bps.toFixed(1)}`
              : 'N/A'}
          </span>
          {summary.widest_mover_30d_bps != null && (
            <span className="text-xs text-slate-500">bps</span>
          )}
          {summary.widest_mover_symbol && (
            <span className="ml-auto px-2 py-0.5 text-[12px] rounded bg-amber-50 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800/70">
              {summary.widest_mover_symbol}
            </span>
          )}
        </div>
        <div className="mt-2 text-[13px] font-mono text-slate-500">
          {t('滚动 30 日平价利差走阔幅度', 'Rolling 30-day par spread widening')}
        </div>
      </div>

      {/* Card 4: DTCC Index Benchmarks & Trade Prints */}
      <div className="p-4 rounded-xl terminal-panel">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[13px] font-mono uppercase tracking-wider text-slate-500 dark:text-slate-400">
            {t('CDX 基准与成交量', 'CDX Benchmarks & Tape')}
          </span>
          <Activity className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
        </div>
        <div className="flex items-center gap-4 font-mono">
          <div>
            <div className="text-[12px] text-slate-500">CDX.NA.IG</div>
            <div className="text-lg font-bold text-slate-900 dark:text-slate-100">
              {summary.cdx_ig_bps != null ? `${summary.cdx_ig_bps.toFixed(1)}` : 'N/A'}
              {summary.cdx_ig_bps != null && (
                <span className="text-[12px] text-slate-500 ml-0.5">bp</span>
              )}
            </div>
          </div>
          <div className="border-l border-slate-200 dark:border-slate-800 pl-4">
            <div className="text-[12px] text-slate-500">CDX.NA.HY</div>
            <div className="text-lg font-bold text-rose-700 dark:text-rose-300">
              {summary.cdx_hy_bps != null ? `${summary.cdx_hy_bps.toFixed(0)}` : 'N/A'}
              {summary.cdx_hy_bps != null && (
                <span className="text-[12px] text-slate-500 ml-0.5">bp</span>
              )}
            </div>
          </div>
        </div>
        <div className="mt-1.5 text-[13px] font-mono text-slate-500">
          {t('已校验 DTCC 成交笔数:', 'Verified DTCC Prints:')}{' '}
          <strong className="text-emerald-700 dark:text-emerald-400">
            {summary.total_trade_prints.toLocaleString()}
          </strong>
        </div>
      </div>
    </div>
  );
};
