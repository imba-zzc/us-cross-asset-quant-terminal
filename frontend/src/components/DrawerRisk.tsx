import React from 'react';
import { TickerSkewRecord } from '../types/dashboard';
import { useLanguage } from './LanguageProvider';
import Link from 'next/link';
import { ShieldAlert, ExternalLink } from 'lucide-react';
import { ResponsiveContainer, ComposedChart, Area, ReferenceLine, XAxis, YAxis, Tooltip } from 'recharts';

interface Props {
  activeRecord: TickerSkewRecord;
  record: TickerSkewRecord;
}

export function DrawerRisk({ activeRecord, isDark }: Pick<Props, 'activeRecord'> & { isDark: boolean }) {
  const { t } = useLanguage();
  return (
    <>
      {/* Local BSM Second-Order Greeks & Breeden-Litzenberger Risk-Neutral Tail Probabilities */}
      {(activeRecord.local_greeks || activeRecord.tail_probs) && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
          {activeRecord.local_greeks && (
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#0b111e] border border-terminal-border space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-bold uppercase text-slate-700 dark:text-slate-200">
                  {t('本地 BSM 一阶与二阶希腊字母', 'Local BSM 1st & 2nd-Order Greeks')}
                </span>
                <span className="text-[10px] text-slate-500">{t('本地模型推算', 'Model-Derived')}</span>
              </div>
              <table className="w-full text-[11px] border-collapse">
                <thead>
                  <tr className="text-slate-500 border-b border-terminal-border">
                    <th className="py-1 text-left">{t('锚点', 'Anchor')}</th>
                    <th className="py-1 text-right">Δ</th>
                    <th className="py-1 text-right">Γ</th>
                    <th className="py-1 text-right">Vega</th>
                    <th className="py-1 text-right">Θ/d</th>
                    <th className="py-1 text-right">Vanna</th>
                    <th className="py-1 text-right">Volga</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    { lbl: '25Δ Put', g: activeRecord.local_greeks.put_25d },
                    { lbl: 'ATM Call', g: activeRecord.local_greeks.atm_call },
                    { lbl: '25Δ Call', g: activeRecord.local_greeks.call_25d },
                  ]
                    .filter((row) => row.g)
                    .map((row) => (
                      <tr key={row.lbl} className="border-b border-slate-200/60 dark:border-slate-800/60">
                        <td className="py-1.5 font-semibold text-slate-800 dark:text-slate-200">{row.lbl}</td>
                        <td className="py-1.5 text-right">{row.g!.delta.toFixed(2)}</td>
                        <td className="py-1.5 text-right">{row.g!.gamma.toFixed(4)}</td>
                        <td className="py-1.5 text-right text-purple-600 dark:text-purple-400">{row.g!.vega.toFixed(2)}</td>
                        <td className="py-1.5 text-right text-rose-500">{row.g!.theta.toFixed(2)}</td>
                        <td className="py-1.5 text-right">{row.g!.vanna.toFixed(4)}</td>
                        <td className="py-1.5 text-right">{row.g!.volga.toFixed(4)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}

          {activeRecord.tail_probs && !activeRecord.tail_probs.valid && (
            <div className="p-4 rounded-xl border border-terminal-border text-xs text-amber-500">
              {t('风险中性尾部概率', 'Risk-neutral tails')} · N/A · {
                ['non_convex_smile', 'invalid_probability_mass'].includes(activeRecord.tail_probs.diagnostic ?? '')
                  ? t('拟合曲面非凸或概率质量异常', 'Non-convex fitted smile or invalid probability mass')
                  : t('合格行权价不足或定价输入无效', 'Insufficient verified strikes or invalid pricing inputs')}
            </div>
          )}
          {activeRecord.tail_probs?.valid && (
            <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#0b111e] border border-terminal-border space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-bold uppercase text-slate-700 dark:text-slate-200">
                  {t('风险中性尾部概率分布 (Breeden-Litzenberger)', 'Risk-Neutral Tail Probabilities & Implied PDF')}
                </span>
                <span className="text-[10px] text-slate-500">{activeRecord.dte}D Local BSM</span>
              </div>
              <div className="grid grid-cols-4 gap-1.5 text-center">
                <div className="p-1.5 rounded bg-rose-50 dark:bg-rose-950/35 border border-rose-200 dark:border-rose-900/60">
                  <div className="text-[10px] text-slate-500">P(≤ -20%)</div>
                  <div className="font-bold text-rose-600 dark:text-rose-400">
                    {activeRecord.tail_probs.prob_down_20pct != null ? `${activeRecord.tail_probs.prob_down_20pct.toFixed(1)}%` : 'N/A'}
                  </div>
                </div>
                <div className="p-1.5 rounded bg-amber-50 dark:bg-amber-950/35 border border-amber-200 dark:border-amber-900/60">
                  <div className="text-[10px] text-slate-500">P(≤ -10%)</div>
                  <div className="font-bold text-amber-600 dark:text-amber-400">
                    {activeRecord.tail_probs.prob_down_10pct != null ? `${activeRecord.tail_probs.prob_down_10pct.toFixed(1)}%` : 'N/A'}
                  </div>
                </div>
                <div className="p-1.5 rounded bg-emerald-50 dark:bg-emerald-950/35 border border-emerald-200 dark:border-emerald-900/60">
                  <div className="text-[10px] text-slate-500">P(≥ +10%)</div>
                  <div className="font-bold text-emerald-600 dark:text-emerald-400">
                    {activeRecord.tail_probs.prob_up_10pct != null ? `${activeRecord.tail_probs.prob_up_10pct.toFixed(1)}%` : 'N/A'}
                  </div>
                </div>
                <div className="p-1.5 rounded bg-sky-50 dark:bg-sky-950/35 border border-sky-200 dark:border-sky-900/60">
                  <div className="text-[10px] text-slate-500">P(≥ +20%)</div>
                  <div className="font-bold text-sky-600 dark:text-sky-400">
                    {activeRecord.tail_probs.prob_up_20pct != null ? `${activeRecord.tail_probs.prob_up_20pct.toFixed(1)}%` : 'N/A'}
                  </div>
                </div>
              </div>
              {activeRecord.tail_probs.pdf_points.length > 4 && (
                <div className="h-[105px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={activeRecord.tail_probs.pdf_points} margin={{ top: 4, right: 6, bottom: 0, left: -24 }}>
                      <XAxis dataKey="return_pct" tick={{ fontSize: 9 }} stroke="#64748b" tickFormatter={(v) => `${v}%`} />
                      <YAxis tick={false} axisLine={false} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: isDark ? '#091122' : '#fff',
                          borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
                          fontSize: '10px',
                        }}
                      />
                      <ReferenceLine x={0} stroke="#94a3b8" strokeDasharray="2 2" />
                      <Area type="monotone" dataKey="density" name={t('每 1% 收益区间概率（小数）', 'Probability per 1% return bin (fraction)')} stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.22} isAnimationActive={false} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </>
  );
}

export function DrawerCredit({ record }: Pick<Props, 'record'>) {
  const { t } = useLanguage();
  return (
    <>
      {/* Cross-Asset 5Y CDS Linkage Card (shown when overlapping with DTCC CDS universe) */}
      {record.cds_5y_bps != null && (
        <div className="p-4 rounded-xl bg-gradient-to-r from-rose-50/90 to-sky-50/70 dark:from-rose-950/30 dark:to-sky-950/25 border border-rose-300/70 dark:border-rose-800/60 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <ShieldAlert className="w-5 h-5 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
            <div>
              <div className="text-xs font-bold uppercase tracking-wider text-rose-700 dark:text-rose-300">
                {t(
                  `跨资产 5Y CDS 信用联动 (${record.cds_symbol})`,
                  `Cross-Asset 5Y CDS Credit Monitor Linkage (${record.cds_symbol})`
                )}
              </div>
              <div className="text-sm text-slate-800 dark:text-slate-200 mt-0.5">
                {t('5Y 平价利差：', '5Y Par Spread:')}{' '}
                <strong className="text-slate-950 dark:text-white">
                  {record.cds_5y_bps.toFixed(1)} bps
                </strong>
                {record.cds_change_5d_bps != null && (
                  <span
                    className={`ml-2 text-xs font-bold ${
                      record.cds_change_5d_bps > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'
                    }`}
                  >
                    5D {record.cds_change_5d_bps >= 0 ? '+' : ''}
                    {record.cds_change_5d_bps.toFixed(1)}bp
                  </span>
                )}
                {record.cds_change_30d_bps != null && (
                  <span className="ml-2 text-xs text-slate-500">
                    30D {record.cds_change_30d_bps >= 0 ? '+' : ''}
                    {record.cds_change_30d_bps.toFixed(1)}bp
                  </span>
                )}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <Link
              href={`/cds?inspect=${encodeURIComponent(record.cds_symbol || record.symbol)}`}
              className="px-2.5 py-1.5 rounded bg-white dark:bg-[#090e1a] border border-rose-300 dark:border-rose-700 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/50 text-xs font-semibold flex items-center gap-1"
            >
              {t('5Y CDS 详情', '5Y CDS Detail')}
              <ExternalLink className="w-3 h-3" />
            </Link>
            <Link
              href={`/analytics?tab=cross-asset&symbol=${encodeURIComponent(record.symbol)}`}
              className="px-2.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white text-xs font-semibold flex items-center gap-1"
            >
              {t('股债背离分析', 'Divergence Lab')}
              <ExternalLink className="w-3 h-3" />
            </Link>
          </div>
        </div>
      )}
    </>
  );
}
