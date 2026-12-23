import React from 'react';
import { TickerSkewRecord } from '../types/dashboard';
import { useLanguage } from './LanguageProvider';
import { Activity, Info, ChevronDown, ChevronRight, AlertTriangle, CheckCircle } from 'lucide-react';

interface AuditProps {
  activeRecord: TickerSkewRecord;
  record: TickerSkewRecord;
  termTooltip: string;
  termLabel: string;
  method: string;
  termWeights: string;
  skewSource: string;
  rangeSourceLabel: string;
  showPutSources: boolean;
  showCallSources: boolean;
  setShowPutSources: (open: boolean) => void;
  setShowCallSources: (open: boolean) => void;
}

export function DrawerAudit({
  record, activeRecord, termTooltip, termLabel, method, termWeights, skewSource, rangeSourceLabel,
  showPutSources, showCallSources, setShowPutSources, setShowCallSources,
}: AuditProps) {
  const { t } = useLanguage();
  return (
    <>
      {/* Section: Audit Calculation Pipeline */}
      <div className="space-y-3">
        <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
          <Activity className="w-4 h-4 text-sky-600 dark:text-sky-400" />
          {t('量化计算链路与审计明细', 'Calculation Pipeline & Audit Trail')}
        </div>

        <div className="divide-y divide-slate-200 dark:divide-slate-800/80 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('标的现货价格 (S):', 'Underlying Spot Price (S):')}</span>
            <span className="text-slate-900 dark:text-white font-medium">
              {record.underlying_price != null ? `$${record.underlying_price.toFixed(2)}` : 'N/A'}{' '}
              <span className="text-[13px] text-slate-500 font-normal">
                [{record.underlying_price_source || 'N/A'}]
              </span>
            </span>
          </div>

          <div title={termTooltip} className="p-3.5 space-y-1 border-l-2 border-cyan-500 bg-sky-500/5">
            <div className="text-sky-700 dark:text-cyan-300">{termLabel} · {t('本地 BSM 估计', 'Local BSM estimate')}</div>
            <div className="font-mono text-xs text-slate-500 dark:text-slate-400">{method}</div>
            <div className="font-mono text-sm tabular-nums">{termWeights}</div>
            {activeRecord.warnings?.includes('mixed_term_methods') && (
              <div className="text-amber-500">{t('历史窗口包含不同期限方法，排名不可用', 'Ranks unavailable across mixed term methods')}</div>
            )}
          </div>
          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('目标到期日与剩余天数:', 'Target Expiration & DTE:')}</span>
            <span className="text-slate-900 dark:text-white font-medium">
              {record.expiration || 'N/A'}{' '}
              <span className="text-sky-600 dark:text-sky-400 font-normal">
                ({record.dte != null ? t(`${record.dte} 个自然日`, `${record.dte} calendar days`) : 'N/A'})
              </span>
            </span>
          </div>

          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('波动率期限结构 (30D vs 90D):', 'Volatility Term Structure (30D vs 90D):')}</span>
            <span className="text-slate-900 dark:text-white font-medium">
              {record.iv_90d != null && record.term_slope_30_90 != null ? (
                <>
                  90D {(record.iv_90d * 100).toFixed(1)}% · {t('斜率', 'Slope')}{' '}
                  <span
                    className={
                      record.term_slope_30_90 > 2
                        ? 'text-rose-600 dark:text-rose-400 font-bold'
                        : record.term_slope_30_90 < -2
                        ? 'text-emerald-600 dark:text-emerald-400 font-bold'
                        : 'text-sky-600 dark:text-sky-400'
                    }
                  >
                    {record.term_slope_30_90 >= 0 ? '+' : ''}
                    {record.term_slope_30_90.toFixed(2)} vol
                  </span>{' '}
                  <span className="text-[12px] text-slate-500 font-normal">
                    [{record.term_slope_30_90 > 0 ? t('近端倒挂', 'Backwardation') : t('远期升水', 'Contango')}
                    {record.term_dte != null ? ` · ${record.term_dte}D` : ''}]
                  </span>
                </>
              ) : (
                <span className="text-slate-500">{t('N/A（执行 EOD 刷新以填充 90D 期限数据）', 'N/A (Run EOD refresh to populate 90D)')}</span>
              )}
            </span>
          </div>

          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('历史实现波动率 (HV20 / HV30) 与 VRP:', 'Realized Vol (HV20 / HV30) & VRP:')}</span>
            <span className="text-slate-900 dark:text-white font-medium">
              {record.hv20 != null ? `${(record.hv20 * 100).toFixed(1)}%` : 'N/A'} /{' '}
              {record.hv30 != null ? `${(record.hv30 * 100).toFixed(1)}%` : 'N/A'}{' '}
              <span className="text-[13px] text-slate-500 font-normal">
                [VRP:{' '}
                {record.vrp_vol_points != null
                  ? `${record.vrp_vol_points >= 0 ? '+' : ''}${record.vrp_vol_points.toFixed(1)} vol`
                  : 'N/A'}
                ]
              </span>
            </span>
          </div>

          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('IV 排名区间来源', 'IV rank range source')}</span>
            <span className="text-slate-900 dark:text-white font-medium">{rangeSourceLabel}</span>
          </div>
          <div className="p-3.5 flex justify-between items-center">
            <span>{t('偏度截面百分位 / 52周排名', 'Skew percentile / 52W rank')}</span>
            <span>{record.cross_sectional_percentile?.toFixed(1) ?? 'N/A'} / {record.skew_rank_52w?.toFixed(1) ?? 'N/A'} · {skewSource}</span>
          </div>

          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('无风险利率 (r):', 'Risk-Free Rate (r):')}</span>
            <span className="text-slate-900 dark:text-white font-medium">
              {record.risk_free_rate != null ? `${(record.risk_free_rate * 100).toFixed(3)}%` : 'N/A'}{' '}
              <span className="text-[13px] text-slate-500 font-normal">
                [{record.rate_source || 'N/A'}]
              </span>
            </span>
          </div>

          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('隐含远期价格 (F):', 'Implied Forward (F):')}</span>
            <span className="text-slate-900 dark:text-white font-medium">
              {record.implied_forward != null ? `$${record.implied_forward.toFixed(2)}` : 'N/A'}{' '}
              <span className="text-[13px] text-slate-500 font-normal">
                ({record.forward_sample_count ?? 'N/A'} {t('组配对行权价', 'paired strikes')}, σ={record.forward_dispersion != null ? record.forward_dispersion.toFixed(2) : 'N/A'})
              </span>
            </span>
          </div>

          <div className="p-3.5 flex justify-between items-center">
            <span className="text-slate-600 dark:text-slate-400">{t('隐含股息/持有率 (q):', 'Implied Carry (q):')}</span>
            <span className="text-slate-900 dark:text-white font-medium">
              {record.implied_carry != null ? `${(record.implied_carry * 100).toFixed(2)}%` : 'N/A'}{' '}
              <span className="text-[13px] text-slate-500 font-normal">[{t('看涨看跌平价反推', 'Put-Call Parity')}]</span>
            </span>
          </div>
        </div>
      </div>

      {/* Section: 25Δ Wings & Interpolation Transparency */}
      <div className="space-y-3">
        <div className="flex items-center gap-2 text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
          <Info className="w-4 h-4 text-sky-600 dark:text-sky-400" />
          {t('25 Delta 两翼合约筛选与插值明细', '25 Delta Wing Selection')}
        </div>

        {/* Put Wing */}
        <div className="rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border p-3.5 space-y-2">
          <div className="flex justify-between items-center">
            <span className="font-semibold text-rose-600 dark:text-rose-400">{t('25Δ 看跌期权合约 (PUT)', '25Δ PUT CONTRACT')}</span>
            <span className="text-[13px] px-2.5 py-0.5 rounded bg-rose-100 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800/40">
              {record.put_contract_details?.selection_method?.toUpperCase() || 'N/A'}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-sm pt-1.5 border-t border-slate-200 dark:border-slate-800/80">
            <div>
              <span className="text-slate-500">{t('解算隐波 IV: ', 'Solved IV: ')}</span>
              <span className="text-slate-900 dark:text-white font-bold">
                <span title={termTooltip}>{record.put_25d_iv != null ? `${(record.put_25d_iv * 100).toFixed(1)}%` : 'N/A'}</span>
              </span>
            </div>
            <div>
              <span className="text-slate-500">{t('有效 Delta: ', 'Effective Delta: ')}</span>
              <span className="text-slate-900 dark:text-white font-mono">
                {record.put_25d_delta != null ? record.put_25d_delta.toFixed(3) : 'N/A'}
              </span>
            </div>
          </div>

          {record.put_contract_details?.source_contracts && record.put_contract_details.source_contracts.length > 0 && (
            <div className="pt-2">
              <button
                type="button"
                data-uqt-wing="put"
                onClick={() => setShowPutSources(!showPutSources)}
                className="flex items-center gap-1 text-[13px] text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200"
              >
                {showPutSources ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                {showPutSources
                  ? t('隐藏包络原始报价', 'Hide Bracketing Quotes')
                  : t('查看包络原始报价（来源审计）', 'View Bracketing Quotes (Source Transparency)')}
              </button>
              {showPutSources && (
                <div className="mt-2 space-y-1.5 p-2.5 rounded bg-white dark:bg-[#070b14] border border-slate-200 dark:border-slate-800 text-[13px]">
                  {record.put_contract_details.source_contracts.map((c, i) => (
                    <div key={i} className="flex justify-between items-center text-slate-700 dark:text-slate-300">
                      <span>K: ${c.strike}</span>
                      <span>Δ: {c.delta.toFixed(3)}</span>
                      <span>IV: {(c.iv * 100).toFixed(1)}%</span>
                      <span className="text-slate-500">B/A: ${c.bid.toFixed(2)} / ${c.ask.toFixed(2)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Call Wing */}
        <div className="rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border p-3.5 space-y-2">
          <div className="flex justify-between items-center">
            <span className="font-semibold text-emerald-600 dark:text-emerald-400">{t('25Δ 看涨期权合约 (CALL)', '25Δ CALL CONTRACT')}</span>
            <span className="text-[13px] px-2.5 py-0.5 rounded bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800/40">
              {record.call_contract_details?.selection_method?.toUpperCase() || 'N/A'}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2 text-sm pt-1.5 border-t border-slate-200 dark:border-slate-800/80">
            <div>
              <span className="text-slate-500">{t('解算隐波 IV: ', 'Solved IV: ')}</span>
              <span className="text-slate-900 dark:text-white font-bold">
                <span title={termTooltip}>{record.call_25d_iv != null ? `${(record.call_25d_iv * 100).toFixed(1)}%` : 'N/A'}</span>
              </span>
            </div>
            <div>
              <span className="text-slate-500">{t('有效 Delta: ', 'Effective Delta: ')}</span>
              <span className="text-slate-900 dark:text-white font-mono">
                {record.call_25d_delta != null ? `+${record.call_25d_delta.toFixed(3)}` : 'N/A'}
              </span>
            </div>
          </div>

          {record.call_contract_details?.source_contracts && record.call_contract_details.source_contracts.length > 0 && (
            <div className="pt-2">
              <button
                type="button"
                data-uqt-wing="call"
                onClick={() => setShowCallSources(!showCallSources)}
                className="flex items-center gap-1 text-[13px] text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200"
              >
                {showCallSources ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                {showCallSources
                  ? t('隐藏包络原始报价', 'Hide Bracketing Quotes')
                  : t('查看包络原始报价（来源审计）', 'View Bracketing Quotes (Source Transparency)')}
              </button>
              {showCallSources && (
                <div className="mt-2 space-y-1.5 p-2.5 rounded bg-white dark:bg-[#070b14] border border-slate-200 dark:border-slate-800 text-[13px]">
                  {record.call_contract_details.source_contracts.map((c, i) => (
                    <div key={i} className="flex justify-between items-center text-slate-700 dark:text-slate-300">
                      <span>K: ${c.strike}</span>
                      <span>Δ: +{c.delta.toFixed(3)}</span>
                      <span>IV: {(c.iv * 100).toFixed(1)}%</span>
                      <span className="text-slate-500">B/A: ${c.bid.toFixed(2)} / ${c.ask.toFixed(2)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Section: Diagnostics & Warnings */}
      <div className="space-y-2">
        <div className="text-slate-600 dark:text-slate-400 text-sm font-semibold uppercase tracking-wider">
          {t('数据质量诊断与告警', 'Diagnostics & Data Warnings')}
        </div>
        <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border">
          {record.warnings.length === 0 ? (
            <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 text-sm">
              <CheckCircle className="w-4 h-4 shrink-0" />
              {t('全部报价质量过滤与定价无套利校验均已通过，无异常告警。', 'All quote quality filters and pricing checks passed with zero anomalies.')}
            </div>
          ) : (
            <ul className="space-y-1.5 text-amber-700 dark:text-amber-400 text-sm">
              {record.warnings.map((w, i) => (
                <li key={i} className="flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-500 shrink-0 mt-0.5" />
                  <span>{w}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
