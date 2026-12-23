'use client';

import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from 'recharts';
import { Calculator, Loader2 } from 'lucide-react';
import { TickerSkewRecord } from '../types/dashboard';
import { StrategyEvalResponse, StrategyFailure } from '../types/analytics';
import { evaluateOptionStrategyApi, StrategyError } from '../lib/workspaceApi';
import { useTheme } from './ThemeProvider';
import { useLanguage } from './LanguageProvider';

interface StrategySandboxPanelProps {
  record: TickerSkewRecord;
}

const TEMPLATES = [
  { id: 'put_spread', zh: '熊市看跌价差 (Put Spread)', en: 'Bear Put Spread' },
  { id: 'put_backspread', zh: '看跌比率反价差 (Backspread)', en: 'Put Backspread' },
  { id: 'risk_reversal', zh: '风险逆转 (Risk Reversal)', en: 'Risk Reversal' },
  { id: 'short_strangle', zh: '卖出宽跨式 (Short Strangle)', en: 'Short Strangle' },
  { id: 'iron_condor', zh: '铁鹰卖波 (Iron Condor)', en: 'Iron Condor' },
  { id: 'calendar_spread', zh: '日历价差 (Calendar Spread)', en: 'Calendar Spread' },
];

function recommendTemplate(record: TickerSkewRecord): string {
  if (record.term_slope_30_90 != null && record.term_slope_30_90 >= 4) return 'calendar_spread';
  const rk = record.regime_key || '';
  if (rk === 'low_high' || rk === 'neutral_high') return 'put_spread';
  if (rk === 'high_high') return 'risk_reversal';
  if (rk === 'high_low') return 'put_backspread';
  if (record.vrp_vol_points != null && record.vrp_vol_points >= 5
    && record.iv_rank != null && record.iv_rank >= 60) return 'iron_condor';
  return 'put_spread';
}

function errorMessage(error: StrategyFailure, zh: boolean) {
  const messages: Record<string, [string, string]> = {
    missing_term_structure: ['缺少可核验的远月期权链，无法定价日历价差。', 'No verified far expiry for this calendar spread.'],
    no_common_strike: ['近远月没有同向且同一行权价的报价。', 'No common quoted strike on the same side across expiries.'],
    invalid_expiration: ['到期日与期限不符或超出窗口。', 'Expiry and DTE disagree or fall outside the allowed window.'],
    no_valid_quote: ['缺少合格的单张合约报价。', 'No eligible individual contract quote.'],
    delta_too_far: ['最近合约的 Delta 超出容差。', 'Nearest contract exceeds the Delta tolerance.'],
    invalid_strike_order: ['行权价重合或顺序不符合策略要求。', 'Strikes overlap or violate the strategy order.'],
    inconsistent_chain: ['同到期日的定价参数冲突。', 'Conflicting inputs for the same expiry.'],
    snapshot_mismatch: ['快照与所选标的或日期不符。', 'Snapshot symbol or date mismatch.'],
    missing_snapshot: ['缺少该日快照。', 'No snapshot for this date.'],
    missing_pricing_inputs: ['缺少有效的现价、利率或持有成本。', 'Spot, rate or carry unavailable.'],
    invalid_scenario: ['用户情景参数无效。', 'Invalid user scenario.'],
    unknown_template: ['未知策略模板。', 'Unknown strategy template.'],
  };
  const reason = messages[error.code]?.[zh ? 0 : 1] ?? (zh ? '无法估值。' : 'Evaluation failed.');
  const evidence = error.reason && !['invalid_expiration', 'inconsistent_chain'].includes(error.reason) && (zh
    ? '无法用同一行权价的看涨和看跌报价核验该到期日的持有成本。'
    : 'Cannot verify carry from a same-strike call and put for this expiry.');
  const distance = error.distance != null && error.max_distance != null
    ? `Δ ${error.distance.toFixed(5)} > ${error.max_distance}` : null;
  return [reason, evidence, error.reason, error.leg, error.field, error.expiration, distance, error.message].filter(Boolean).join(' · ');
}

export const StrategySandboxPanel: React.FC<StrategySandboxPanelProps> = ({ record }) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const price = (v: number) => '$' + v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 8 });
  const [templateId, setTemplateId] = useState<string>(() => recommendTemplate(record));
  const isDemo = record.provider?.toLowerCase().startsWith('mock');
  const [daysElapsed, setDaysElapsed] = useState<number>(7);
  const [loading, setLoading] = useState(false);
  const requestKey = JSON.stringify([record.symbol, record.valuation_date, record.status, record.provider, templateId, daysElapsed]);
  const [response, setResponse] = useState<{ key: string; data?: StrategyEvalResponse; failure?: StrategyFailure } | null>(null);
  const current = response?.key === requestKey ? response : null;
  const result = current?.data;
  const error = current?.failure;
  const canEvaluate = ['valid', 'missing_25d_call', 'missing_25d_put', 'delta_too_far'].includes(record.status);

  useEffect(() => {
    setTemplateId(recommendTemplate(record));
    // Preserve the user's template when a same-session detail fetch replaces the record.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [record.symbol, record.valuation_date, record.regime_key, record.provider]);

  useEffect(() => {
    setResponse(null);
    if (!canEvaluate) return;
    let active = true;
    setLoading(true);
    evaluateOptionStrategyApi(record.symbol, {
      template_id: templateId,
      days_elapsed: daysElapsed,
      valuation_date: record.valuation_date,
      force_mock: isDemo,
    })
      .then((res) => {
        if (active) setResponse({ key: requestKey, data: res });
      })
      .catch((err) => {
        if (active) setResponse({ key: requestKey, failure: err instanceof StrategyError
          ? err.detail : { code: 'evaluation_failed', message: err?.message } });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [record.symbol, record.valuation_date, record.status, record.provider, isDemo, templateId, daysElapsed, requestKey, canEvaluate]);

  if (!canEvaluate) {
    return (
      <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#0b111e] border border-terminal-border text-xs text-slate-500">
        {record.status === 'missing_carry'
          ? t('缺少可核验的近月看涨看跌平价，无法估算持有成本。', 'Cannot verify front carry from call-put parity.')
          : t('该标的当前无有效 EOD 期权报价，无法推演策略损益。', 'No valid EOD option snapshot available to run strategy sandbox.')}
      </div>
    );
  }

  return (
    <div className="p-4 rounded-xl bg-slate-50 dark:bg-[#0b111e] border border-terminal-border space-y-4 text-xs font-mono">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="text-xs font-bold uppercase tracking-wider text-sky-700 dark:text-sky-300 flex items-center gap-1.5">
            <Calculator className="w-3.5 h-3.5" />
            {t('期权策略结构与二维损益沙盒 (本地 BSM 推演)', 'Option Strategy Payoff & 2D Scenario Sandbox (Local BSM)')}
          </div>
          <div className="text-[11px] text-slate-500 mt-0.5">
            {isDemo ? 'DEMO DATA · Local BSM' : t(
              '基于 THETADATA FREE EOD · 1-DAY DELAYED与本地 BSM 定价，按当前 3×3 象限自动推荐结构。',
              'THETADATA FREE EOD · 1-DAY DELAYED · Local BSM scenario based on the current regime.'
            )}
          </div>
        </div>
        {loading && <Loader2 className="w-4 h-4 animate-spin text-sky-500 shrink-0" />}
      </div>

      {/* Template Pills & Days Elapsed Slider */}
      <div className="flex flex-wrap gap-1.5">
        {TEMPLATES.map((tpl) => (
          <button
            key={tpl.id}
            type="button"
            onClick={() => setTemplateId(tpl.id)}
            className={`px-2.5 py-1 rounded text-[11px] border transition-colors ${
              templateId === tpl.id
                ? 'bg-sky-600 text-white border-sky-500 font-bold'
                : 'bg-white dark:bg-[#070b14] text-slate-600 dark:text-slate-400 border-terminal-border hover:border-sky-500/60'
            }`}
          >
            {isZh ? tpl.zh : tpl.en}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-4 bg-white dark:bg-[#070b14] px-3 py-2 rounded-lg border border-terminal-border">
        <label className="flex items-center gap-2 text-[11px] text-slate-600 dark:text-slate-300">
          <span>{t('模拟持有天数 (T+N):', 'Holding Days (T+N):')}</span>
          <input
            type="range"
            min={0}
            max={Math.max(1, (record.dte ?? 1) - 1)}
            value={daysElapsed}
            onChange={(e) => setDaysElapsed(Number(e.target.value))}
            className="w-28 accent-sky-500"
          />
          <strong className="text-sky-600 dark:text-sky-400">T+{daysElapsed}d</strong>
        </label>
        {result && (
          <div className="flex flex-wrap items-center gap-3 text-[11px] ml-auto">
            <span>
              {result.is_credit ? t('净权利金收入:', 'Net Credit:') : t('净权利金支出:', 'Net Debit:')}{' '}
              <strong className={result.is_credit ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'}>
                ${Math.abs(result.net_entry_usd).toFixed(2)}
              </strong>
            </span>
            {result.zero_intervals?.map(([a, b]) => (
              <span key={a}>{t('零损益区间', 'Zero P&L interval')} {price(a)} – {price(b)}</span>
            ))}
            {result.breakevens.length > 0 && (
              <span>
                {t('盈亏平衡点:', 'Breakeven:')}{' '}
                <strong className="text-slate-900 dark:text-white">
                  {(result.breakevens_exact ?? result.breakevens).map(price).join(' / ')}
                </strong>
              </span>
            )}
          </div>
        )}
      </div>

      {error && <div role="alert" className="text-rose-600 dark:text-rose-400">{errorMessage(error, isZh)}</div>}

      {result && (
        <>
          {/* Legs & Aggregated Position Greeks */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="p-2.5 rounded-lg bg-white dark:bg-[#070b14] border border-terminal-border space-y-1">
              <div className="text-[10px] uppercase text-slate-500 font-bold">{t('组合腿明细', 'Strategy Legs')}{' × '}{result.contract_multiplier ?? 'N/A'}</div>
              {result.mode === 'user_scenario' && <div className="text-amber-500">{t('用户输入情景', 'User scenario')}</div>}
              {result.legs.map((lg, idx) => {
                const delta = lg.actual_delta ?? lg.greeks?.delta;
                const source = lg.price_source === 'quote_midpoint' ? t('中间价', 'Mid')
                  : lg.price_source === 'user_scenario' ? t('用户入场价', 'User entry')
                  : lg.price_source === 'theoretical_bsm' ? t('BSM 理论价', 'BSM theoretical') : t('入场价', 'Entry');
                return (
                  <div key={idx} className="border-t border-terminal-border pt-1 text-[11px] text-slate-600 dark:text-slate-400">
                    <div className={lg.quantity > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}>
                      {lg.quantity > 0 ? `+${lg.quantity}` : lg.quantity}x {lg.label} · ${lg.strike} · {lg.expiration} ({lg.dte}D)
                    </div>
                    <div>{source} ${lg.entry_price.toFixed(3)} · Bid/Ask {lg.bid != null && lg.ask != null ? `${lg.bid} / ${lg.ask}` : 'N/A'}</div>
                    <div>{lg.iv_source === 'user_scenario' ? t('用户 IV', 'User IV') : t('本地 BSM IV', 'Local BSM IV')} {(lg.iv * 100).toFixed(2)}%
                      {lg.model_price != null && <> · {t('理论价', 'Model')} ${lg.model_price.toFixed(3)}</>}
                    </div>
                    <div>Δ {t('目标 / 实际', 'Target / actual')} {lg.target_delta?.toFixed(3) ?? (lg.mark_method === 'market_quote' ? 'ATM' : 'N/A')} / {delta?.toFixed(4) ?? 'N/A'}</div>
                    {lg.forward_sample_count != null && (
                      <div>{t('平价配对数', 'Parity pairs')} {lg.forward_sample_count}</div>
                    )}
                    {lg.warnings?.includes('term_from_verified_chain') && <div>{t('远月来自已核验期权链', 'Far expiry recovered from verified chain')}</div>}
                    {lg.quote_quality?.startsWith('legacy_') && <div>{t('旧快照单张报价', 'Legacy single-contract quote')}</div>}
                  </div>
                );
              })}
            </div>

            <div className="p-2.5 rounded-lg bg-white dark:bg-[#070b14] border border-terminal-border grid grid-cols-3 gap-2 text-center">
              <div>
                <div className="text-[10px] text-slate-500">Delta $</div>
                <div className="font-bold text-slate-900 dark:text-white">${result.greeks_position.delta_dollars.toFixed(0)}</div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">Vega $/1v</div>
                <div className="font-bold text-purple-600 dark:text-purple-400">${result.greeks_position.vega_usd.toFixed(0)}</div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">Theta $/d</div>
                <div className={`font-bold ${result.greeks_position.theta_daily_usd >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                  ${result.greeks_position.theta_daily_usd.toFixed(1)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">Gamma</div>
                <div className="text-slate-700 dark:text-slate-300">{result.greeks.gamma.toFixed(4)}</div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">Vanna</div>
                <div className="text-slate-700 dark:text-slate-300">{result.greeks.vanna.toFixed(4)}</div>
              </div>
              <div>
                <div className="text-[10px] text-slate-500">Volga</div>
                <div className="text-slate-700 dark:text-slate-300">{result.greeks.volga.toFixed(4)}</div>
              </div>
            </div>
          </div>

          <div className="text-xs text-slate-600 dark:text-slate-300">
            {t('展示区间内到期损益（最低 / 最高）', 'Expiry P&L within displayed range (min / max)')}{' '}
            {result.max_loss_grid_usd == null ? 'N/A' : price(result.max_loss_grid_usd)} /{' '}
            {result.max_profit_grid_usd == null ? 'N/A' : price(result.max_profit_grid_usd)}
          </div>
          {/* Payoff Curve Chart */}
          <div className="h-[190px] w-full bg-white dark:bg-[#070b14] p-2 rounded-lg border border-terminal-border">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={result.payoff_curve} margin={{ top: 6, right: 12, bottom: 2, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#1e293b' : '#e2e8f0'} />
                <XAxis dataKey="spot" type="number" scale="linear" domain={['dataMin', 'dataMax']}
                       stroke="#64748b" tick={{ fontSize: 10 }} tickFormatter={price} />
                <YAxis stroke="#64748b" tick={{ fontSize: 10 }} tickFormatter={(v) => `$${v}`} />
                <Tooltip
                  labelFormatter={(_, entries) => entries[0]?.payload?.spot == null ? 'N/A' : price(entries[0].payload.spot)}
                  formatter={(v: number) => v == null ? 'N/A' : price(v)}
                  contentStyle={{
                    backgroundColor: isDark ? '#091122' : '#fff',
                    borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
                    fontSize: '11px',
                  }}
                />
                <ReferenceLine y={0} stroke="#94a3b8" strokeDasharray="3 3" />
                <ReferenceLine x={result.spot} stroke="#f59e0b" strokeDasharray="3 3" />
                <Line type="linear" dataKey="pnl_expiry_usd" name={t('到期损益 ($)', 'Expiry P&L ($)')} stroke="#38bdf8" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line type="linear" dataKey="pnl_t_usd" name={`T+${daysElapsed}d P&L ($)`} stroke="#a855f7" strokeWidth={1.8} strokeDasharray="4 2" dot={false} isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          {/* 2D Spot Shock x IV Shock P&L Heatmap */}
          <div className="overflow-x-auto">
            <div className="text-[10px] uppercase text-slate-500 font-bold mb-1.5">
              {t(`二维情景盈亏矩阵 (T+${daysElapsed}天 · 单位 USD/组)`, `2D Scenario P&L Matrix (T+${daysElapsed}d · USD/unit)`)}
            </div>
            <table className="w-full text-[10px] border-collapse">
              <thead>
                <tr>
                  <th className="p-1.5 border border-terminal-border bg-white dark:bg-[#070b14] text-slate-500">
                    IV \ Spot
                  </th>
                  {result.spot_shocks_pct.map((s) => (
                    <th key={s} className="p-1.5 border border-terminal-border bg-white dark:bg-[#070b14] text-slate-600 dark:text-slate-300">
                      {s > 0 ? `+${s}%` : `${s}%`}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.pnl_matrix.map((row) => (
                  <tr key={row.iv_shock_vol}>
                    <td className="p-1.5 border border-terminal-border bg-white dark:bg-[#070b14] font-bold text-slate-600 dark:text-slate-300 text-center">
                      {row.iv_shock_vol > 0 ? `+${row.iv_shock_vol}v` : `${row.iv_shock_vol}v`}
                    </td>
                    {row.cells.map((cell) => {
                      const pnl = cell.pnl_usd;
                      const bg =
                        pnl >= 400
                          ? 'bg-emerald-500/30 text-emerald-800 dark:text-emerald-200 font-bold'
                          : pnl > 0
                          ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                          : pnl <= -400
                          ? 'bg-rose-500/30 text-rose-800 dark:text-rose-200 font-bold'
                          : pnl < 0
                          ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300'
                          : 'bg-slate-100 dark:bg-slate-900 text-slate-500';
                      return (
                        <td
                          key={cell.spot_shock_pct}
                          title={`Spot $${cell.spot_price} | IV ${row.iv_shock_vol >= 0 ? '+' : ''}${row.iv_shock_vol}v`}
                          className={`p-1.5 border border-terminal-border text-center ${bg}`}
                        >
                          {pnl >= 0 ? '+' : ''}
                          {Math.round(pnl)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
};
