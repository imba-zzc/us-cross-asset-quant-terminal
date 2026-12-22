'use client';

import React, { useCallback, useEffect, useState, useRef } from 'react';
import { Briefcase, Plus, Trash2, ShieldAlert, ShieldCheck, Loader2 } from 'lucide-react';
import { PortfolioRiskResponse } from '../../types/analytics';
import {
  createPortfolioPositionApi,
  deletePortfolioPositionApi,
  fetchPortfolioRisk,
} from '../../lib/workspaceApi';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';
import { localizeRegimeShort } from '../../lib/i18n';

interface PortfolioRiskPanelProps {
  availableTickers: string[];
}

export const PortfolioRiskPanel: React.FC<PortfolioRiskPanelProps> = ({ availableTickers }) => {
  const { locale, t } = useLanguage();
  const [strict,setStrict] = useState<boolean | undefined>();
  const [benchmark, setBenchmark] = useState<'SPY' | 'QQQ'>('SPY');
  const [data, setData] = useState<PortfolioRiskResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  // Add position form
  const [symbol, setSymbol] = useState('NVDA');
  const [assetType, setAssetType] = useState<'stock' | 'option'>('stock');
  const [optionType, setOptionType] = useState<'call' | 'put'>('put');
  const [strike, setStrike] = useState('');
  const [expiration, setExpiration] = useState('');
  const [quantity, setQuantity] = useState('100');
  const [avgCost, setAvgCost] = useState('');
  const [error, setError] = useState<string | null>(null);

  const request = useRef(0);
  const money = (n?: number | null, decimals = 0) => n == null ? 'N/A' :
    '$' + n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  const messages: Record<string, string> = {
    market_quote:t('市场报价','Market Quote'), smile_interpolation:t('同期限微笑插值','Smile Interpolation'),
    surface_interpolation:t('曲面插值','Surface Interpolation'), local_bsm_atm_proxy:t('ATM IV 代理','ATM IV Proxy'),
    underlying_eod:t('标的收盘价','Underlying EOD'), unavailable:t('不可用','Unavailable'),
    high:t('高','High'), medium:t('中','Medium'), low:t('低','Low'),
    atm_proxy:t('仅用 ATM IV 代理，置信度低','Low confidence ATM proxy'),
    no_verified_quote_or_surface: t('缺少合格的合约报价或插值依据', 'No eligible quote or supported interpolation'),
    filtered_nbbo_local_bsm: t('筛选后的合约链', 'Filtered contract chain'),
    legacy_verified_quotes: t('旧快照合约报价', 'Legacy contract quotes'),
    legacy_single_contract_wing: t('旧快照单合约翼部报价', 'Legacy single-contract wing quote'),
    local_static_calendar_checked: t('已检查局部价差与跨期方差', 'Local spread and calendar variance checks passed'),
    proxy: t('ATM IV 代理', 'ATM IV proxy'),
    missing_spot: t('缺标的价格', 'Missing EOD price'),
    missing_rate: t('缺有效利率', 'Missing observed rate'),
    missing_iv: t('缺有效 IV', 'Missing IV'),
    missing_carry: t('缺有效持有率', 'Missing carry'),
    invalid_contract: t('合约信息不全', 'Invalid contract'),
    no_snapshot: t('暂无快照', 'No snapshot'),
    expired: t('估值日已到期，未计入结算', 'Expired by EOD, settlement unknown'),
    invalid_expiration: t('到期日无效', 'Invalid expiry'),
    beta_unavailable: t('Beta 样本不足或方差为零', 'Insufficient or constant beta history'),
    correlation_unavailable: t('相关性样本不足或方差为零，VaR 不可用', 'Insufficient or constant correlation history for VaR'),
    incomplete_beta_delta: t('缺少完整的 Beta 加权敞口', 'Incomplete beta-weighted exposure'),
    missing_benchmark: t('基准缺报价', 'Benchmark not priced'),
    missing_benchmark_inputs: t('缺基准利率或持有率', 'Benchmark rate or carry unavailable'),
    no_long_beta: t('无正向 Beta 敞口', 'No positive beta exposure'),
    missing_put_quote: t('缺合格的基准看跌合约', 'No eligible benchmark put quote'),
  };
  const explain = (code: string) => messages[code] || code;

  const loadRisk = useCallback(async (bench: 'SPY' | 'QQQ') => {
    const current = ++request.current;
    setData(null);
    setError(null);
    setLoading(true);
    try {
      const res = await fetchPortfolioRisk(bench,strict);
      if (current === request.current) setData(res);
    } catch (err: any) {
      if (current === request.current) setError(err?.message || 'Failed loading portfolio risk');
    } finally {
      if (current === request.current) setLoading(false);
    }
  }, [strict]);

  const { options, cds } = useMarketRefresh();
  useEffect(() => {
    loadRisk(benchmark);
  }, [benchmark, loadRisk, options.revision, cds.revision]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!symbol.trim() || !quantity.trim()) return;
    setSaving(true);
    setError(null);
    try {
      await createPortfolioPositionApi({
        symbol: symbol.trim().toUpperCase(),
        asset_type: assetType,
        option_type: assetType === 'option' ? optionType : undefined,
        strike: assetType === 'option' && strike ? Number(strike) : undefined,
        expiration: assetType === 'option' && expiration ? expiration : undefined,
        quantity: Number(quantity),
        avg_cost: avgCost ? Number(avgCost) : undefined,
      });
      setStrike('');
      setAvgCost('');
      await loadRisk(benchmark);
    } catch (err: any) {
      setError(err?.message || 'Failed adding position');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await deletePortfolioPositionApi(id);
      await loadRisk(benchmark);
    } catch (err: any) {
      setError(err?.message || 'Failed deleting position');
    }
  };

  const totals = data?.totals;

  return (
    <div className="space-y-5 font-mono">
      {/* Add Local Portfolio Position Bar */}
      <section className="rounded-xl terminal-panel p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <Briefcase className="w-4 h-4 text-sky-500" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
                {t('本地持仓 / 模拟组合跨资产风控台', 'Local Portfolio Cross-Asset Risk & Tail-Hedge Desk')}
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              {t(
                '纯本地 SQLite 存储：聚合 Beta 加权 Delta、本地 BSM 希腊字母、3×3 象限风险分布、发行人 5Y CDS 预警、相关性调整 30D VaR 及指数 25Δ Put 尾部对冲测算。',
                'Stored locally in SQLite: aggregates Beta-weighted Delta, local BSM Greeks, 3×3 regime exposure, 5Y CDS warnings, correlation-adjusted 30D VaR, and 25Δ Put tail-hedge sizing.'
              )}
            </p>
          </div>
          <div className="flex items-center gap-1.5 text-xs">
            <label className="flex items-center gap-1"><input type="checkbox" checked={strict ?? data?.strict ?? false}
              onChange={e=>setStrict(e.target.checked)}/>{t('严格估值','Strict marks')}</label>
            <span className="text-slate-500">{t('对冲基准:', 'Hedge Benchmark:')}</span>
            {(['SPY', 'QQQ'] as const).map((b) => (
              <button
                key={b}
                type="button"
                onClick={() => setBenchmark(b)}
                className={`px-2.5 py-1 rounded border font-bold ${
                  benchmark === b
                    ? 'bg-sky-600 text-white border-sky-500'
                    : 'bg-slate-50 dark:bg-[#070b14] text-slate-600 dark:text-slate-400 border-terminal-border'
                }`}
              >
                {b}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleAdd} className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 text-xs">
          <input
            list="portfolio-tickers"
            value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())}
            placeholder="NVDA"
            required
            className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border text-slate-900 dark:text-white font-bold uppercase"
          />
          <datalist id="portfolio-tickers">
            {availableTickers.map((tk) => (
              <option key={tk} value={tk} />
            ))}
          </datalist>

          <select
            value={assetType}
            onChange={(e) => setAssetType(e.target.value as any)}
            className="px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border"
          >
            <option value="stock">{t('正股 (Shares)', 'Stock')}</option>
            <option value="option">{t('期权 (Contracts)', 'Option')}</option>
          </select>

          <input
            type="number"
            step="any"
            required
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            placeholder={assetType === 'stock' ? t('股数 (+/-)', 'Shares (+/-)') : t('张数 (+/-)', 'Contracts (+/-)')}
            className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border"
          />

          <input
            type="number"
            step="any"
            value={avgCost}
            onChange={(e) => setAvgCost(e.target.value)}
            placeholder={t('成本价 (可选)', 'Avg Cost (opt)')}
            className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border"
          />

          {assetType === 'option' && (
            <>
              <select
                value={optionType}
                onChange={(e) => setOptionType(e.target.value as any)}
                className="px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border"
              >
                <option value="put">PUT</option>
                <option value="call">CALL</option>
              </select>
              <input
                type="number"
                step="any"
                required
                value={strike}
                onChange={(e) => setStrike(e.target.value)}
                placeholder={t('行权价 Strike', 'Strike')}
                className="px-2.5 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border"
              />
              <input
                type="date"
                required
                value={expiration}
                onChange={(e) => setExpiration(e.target.value)}
                className="px-2 py-1.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border"
              />
            </>
          )}

          <button
            type="submit"
            disabled={saving}
            className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-bold flex items-center justify-center gap-1"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
            {t('录入持仓', 'Add Position')}
          </button>
        </form>
        {error && <div className="text-xs text-rose-500">{error}</div>}
      </section>

      {/* Portfolio KPI Summary */}
      {loading ? (
        <div className="py-12 text-center text-xs text-slate-500">{t('正在测算组合风险敞口...', 'Computing portfolio risk overlay...')}</div>
      ) : (
        <>
          {data && (
            <div className="text-xs rounded-xl terminal-panel p-4 leading-6">
              <p className="text-sky-600 dark:text-sky-400 font-mono">
                {data.valuation_date || 'N/A'} · {t('已估值', 'Priced')} {data.priced_count}/{data.position_count}
                {' · '}Beta {data.beta_covered_count}/{data.position_count}
                {' · '}CDS {data.cds_covered_count}/{data.position_count}
                {' · '}{data.feed} · {t('本地 BSM 估算 IV 与希腊字母。Delta-Normal VaR 忽略非线性和波动率冲击。','Local BSM IV and Greeks. Delta-normal VaR omits convexity and volatility shocks.')}
              </p>
              {data.position_count > 0 && data.priced_count < data.position_count &&
                <p className="text-amber-500">{t('持仓估值不完整，受影响的组合总额显示 N/A。', 'Some positions cannot be priced. Affected totals are N/A.')}</p>}
              <p>{t('组合市值','Market value')} {money(data.totals.market_value_usd)} · {t('未实现损益','Unrealized P&L')} {money(data.totals.unrealized_pnl_usd)}</p>
              {data.warnings.length > 0 && <p className="text-amber-500">{data.warnings.map(explain).join(' · ')}</p>}
              {(data.warnings.includes('beta_unavailable') || data.warnings.includes('correlation_unavailable')) &&
                <p className="text-slate-500">{t('最低同步日收益样本数', 'Minimum paired daily returns')} {data.min_returns} · {t('相关性样本', 'Correlation samples')} {data.correlation_samples ?? 'N/A'}</p>}
            </div>
          )}
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-3">
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">{t('总敞口 (Gross)', 'Gross Exposure')}</div>
              <div className="text-lg font-bold text-slate-900 dark:text-white mt-1">
                {money(totals?.gross_exposure_usd)}
              </div>
            </div>
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">{t(`Beta 加权 ${benchmark} Δ$`, `Beta-Wtd ${benchmark} Δ$`)}</div>
              <div className="text-lg font-bold text-sky-600 dark:text-sky-400 mt-1">
                {money(totals?.beta_weighted_delta_usd)}
              </div>
            </div>
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">{t('30D 隐含 95% VaR', '30D Implied 95% VaR')}</div>
              <div className="text-lg font-bold text-rose-600 dark:text-rose-400 mt-1">
                {totals?.implied_30d_var95_usd != null ? `-$${Math.round(totals.implied_30d_var95_usd).toLocaleString()}` : 'N/A'}
              </div>
              {totals?.implied_30d_var95_pct != null && (
                <div className="text-[10px] text-slate-500">-{totals.implied_30d_var95_pct.toFixed(1)}% Gross</div>
              )}
            </div>
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">Vega ($ / +1v)</div>
              <div className="text-lg font-bold text-purple-600 dark:text-purple-400 mt-1">
                {money(totals?.vega_usd)}
              </div>
            </div>
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">Theta ($ / day)</div>
              <div className={`text-lg font-bold mt-1 ${totals?.theta_daily_usd == null ? 'text-slate-500' : totals.theta_daily_usd >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                {money(totals?.theta_daily_usd, 1)}
              </div>
            </div>
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">{t('CDS 风险关联持仓', 'CDS Credit Alerts')}</div>
              <div className="text-lg font-bold text-amber-600 dark:text-amber-400 mt-1">
                {data && (data.cds_covered_count > 0 || data.position_count === 0) ? data.cds_warnings.length : 'N/A'}
              </div>
            </div>
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">Net Delta $</div>
              <div className="text-lg font-bold mt-1">{money(totals?.net_delta_usd)}</div>
            </div>
            <div className="p-4 rounded-xl terminal-panel">
              <div className="text-[10px] text-slate-500 uppercase">Gamma 1% $</div>
              <div className="text-lg font-bold mt-1">{money(totals?.gamma_1pct_usd, 2)}</div>
            </div>
          </div>

          {/* Tail-Hedge Sizing & 3x3 Regime Breakdown */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <section className="rounded-xl terminal-panel p-4 space-y-3">
              <div className="text-xs font-bold uppercase text-sky-700 dark:text-sky-300 flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4" />
                {t(`${benchmark} 25Δ Put 尾部对冲参考方案 (本地 BSM)`, `${benchmark} 25Δ Put Tail-Hedge Sizing (Local BSM)`)}
              </div>
              {data?.tail_hedge ? (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                  <div className="p-2.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('参考合约', 'Reference Contract')}</div>
                    <div className="font-bold text-slate-900 dark:text-white mt-0.5">
                      {data.tail_hedge.benchmark} ${data.tail_hedge.put_25d_strike}P
                    </div>
                    <div className="text-[10px] text-slate-500">{data.tail_hedge.dte}D · IV {data.tail_hedge.put_25d_iv_pct}%</div>
                  </div>
                  <div className="p-2.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('35% 尾部保护张数', '35% Tail Protection')}</div>
                    <div className="font-bold text-amber-600 dark:text-amber-400 mt-0.5">
                      {data.tail_hedge.contracts_tail_35pct} {t('张', 'cts')}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      ${Math.round(data.tail_hedge.cost_tail_35pct_usd).toLocaleString()} ({data.tail_hedge.cost_pct_of_exposure ?? 'N/A'}%)
                    </div>
                  </div>
                  <div className="p-2.5 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border">
                    <div className="text-[10px] text-slate-500">{t('-10% 暴跌对冲收益估算', 'Est. -10% Crash Gain')}</div>
                    <div className="font-bold text-emerald-600 dark:text-emerald-400 mt-0.5">
                      {money(data.tail_hedge.est_gain_on_10pct_crash_usd)}
                    </div>
                    <div className="text-[10px] text-slate-500">{t('含 +6v IV 扩张假设', 'Incl. +6v IV spike')}</div>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-slate-500 py-4">
                  {data?.position_count ? 'N/A · ' + explain(data.tail_hedge_status) : t('暂无持仓', 'No holdings')}
                </div>
              )}

              {data && data.cds_warnings.length > 0 && (
                <div className="p-2.5 rounded-lg bg-rose-50 dark:bg-rose-950/35 border border-rose-300 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300 flex flex-wrap items-center gap-2">
                  <ShieldAlert className="w-4 h-4 shrink-0" />
                  <strong>{t('持仓信用利差预警：', 'Holdings CDS Alert:')}</strong>
                  {data.cds_warnings.map((w) => (
                    <span key={w.symbol} className="px-1.5 py-0.5 rounded bg-white/70 dark:bg-black/40">
                      {w.symbol} ({w.cds_5y_bps.toFixed(0)}bp{w.cds_change_5d_bps != null ? `, 5D ${w.cds_change_5d_bps >= 0 ? '+' : ''}${w.cds_change_5d_bps.toFixed(0)}bp` : ''})
                    </span>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-xl terminal-panel p-4 space-y-2.5">
              <div className="text-xs font-bold uppercase text-purple-700 dark:text-purple-300">
                {t('组合在 3×3 偏度×波动率象限的敞口分布', 'Portfolio Exposure Across 3×3 Skew × IV Regimes')}
              </div>
              {data && Object.keys(data.regime_exposure).length > 0 ? (
                <div className="space-y-1.5 text-xs">
                  {Object.entries(data.regime_exposure).map(([rk, info]) => (
                    <div key={rk} className="flex items-center justify-between px-3 py-2 rounded bg-slate-50 dark:bg-[#070b14] border border-terminal-border">
                      <div>
                        <span className="font-bold text-slate-900 dark:text-white">{localizeRegimeShort(rk, locale)}</span>
                        <span className="ml-2 text-[10px] text-slate-500">[{info.symbols.join(', ')}]</span>
                      </div>
                      <span className="font-bold text-sky-600 dark:text-sky-400">
                        Δ ${Math.round(info.delta_usd).toLocaleString()}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-slate-500 py-4">{data?.position_count ? 'N/A' : t('暂无持仓象限分布。', 'No holdings to classify.')}</div>
              )}
            </section>
          </div>

          {/* Holdings Table */}
          <section className="rounded-xl terminal-panel p-5">
            <div className="text-xs font-bold uppercase text-slate-700 dark:text-slate-200 mb-3">
              {t(`持仓明细 (${data?.position_count || 0})`, `Positions (${data?.position_count || 0})`)}
            </div>
            {!data || data.positions.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-500">
                {t('尚未录入任何持仓。可在上方表单添加正股或期权头寸。', 'No positions yet. Use the form above to add stock or option holdings.')}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead className="bg-slate-100 dark:bg-[#091122] text-[10px] text-slate-500 uppercase">
                    <tr>
                      <th className="p-2 text-left">{t('标的', 'Symbol')}</th>
                      <th className="p-2 text-left">{t('类型', 'Type')}</th>
                      <th className="p-2 text-right">{t('数量', 'Qty')}</th>
                      <th className="p-2 text-right">{t('EOD 估价', 'Mark')}</th>
                      <th className="p-2 text-right">Delta $</th>
                      <th className="p-2 text-right">Beta</th>
                      <th className="p-2 text-right">Skew / IVR</th>
                      <th className="p-2 text-right">5Y CDS</th>
                      <th className="p-2 text-right">{t('财报', 'Earn.')}</th>
                      <th className="p-2 text-right"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {data.positions.map((p) => (
                      <tr key={p.id} className="hover:bg-slate-50 dark:hover:bg-slate-900/40">
                        <td className="p-2 font-bold text-slate-900 dark:text-white">{p.symbol}
                          <div className="font-normal text-[11px] text-sky-500" title={[
                            p.quote_source, p.quote_quality && explain(p.quote_quality),
                            ...(p.source_expirations || []).map((expiry, i) => {
                              const source = p.source_qualities?.[i];
                              return source ? `${expiry} (${explain(source)})` : expiry;
                            }),
                            p.mark_method === 'market_quote' && p.quote_bid != null && p.quote_ask != null
                              ? `Bid ${p.quote_bid} / Ask ${p.quote_ask}` : null,
                            p.asset_type === 'option' && t('IV 为本地 BSM 估算', 'IV estimated locally with BSM'),
                          ].filter(Boolean).join(' · ')}>
                            {explain(p.mark_method)} · {p.quote_date ?? 'N/A'} · {t('置信度','Confidence')} {explain(p.confidence)}
                            {p.asset_type==='option' && <div>{t('本地 IV','Local IV')} {p.iv_used == null ? 'N/A' : (p.iv_used*100).toFixed(2)+'%'}</div>}
                          </div>
                          {!!p.warnings.length && <div className="font-normal text-[11px] text-amber-500 max-w-[220px]">{p.warnings.map(explain).join(' · ')}</div>}
                        </td>
                        <td className="p-2 text-slate-500">
                          {p.asset_type === 'stock'
                            ? 'STOCK'
                            : `${p.strike}${p.option_type?.[0].toUpperCase()} ${p.expiration || ''}`}
                        </td>
                        <td className="p-2 text-right">{p.quantity}</td>
                        <td className="p-2 text-right">{p.mark_price != null ? `$${p.mark_price.toFixed(2)}` : 'N/A'}
                          <div className="text-[10px] text-slate-500">{t('市值','MV')} {money(p.market_value_usd)} · P&amp;L {money(p.unrealized_pnl_usd)}</div></td>
                        <td className="p-2 text-right font-semibold">
                          {p.delta_usd != null ? `$${Math.round(p.delta_usd).toLocaleString()}` : 'N/A'}
                        </td>
                        <td className="p-2 text-right text-slate-500">{p.beta != null ? p.beta.toFixed(2) : 'N/A'} <span className="text-[10px]">n={p.beta_samples}</span></td>
                        <td className="p-2 text-right">
                          {p.skew_score != null ? Math.round(p.skew_score) : 'N/A'} / {p.iv_rank != null ? Math.round(p.iv_rank) : 'N/A'}
                        </td>
                        <td className="p-2 text-right text-rose-600 dark:text-rose-400">
                          {p.cds_5y_bps != null ? `${p.cds_5y_bps.toFixed(0)}bp` : '—'}
                        </td>
                        <td className="p-2 text-right text-purple-600 dark:text-purple-400">
                          {p.days_to_earnings != null ? `${p.days_to_earnings}d` : '—'}
                        </td>
                        <td className="p-2 text-right">
                          <button type="button" onClick={() => handleDelete(p.id)} className="text-rose-500 hover:text-rose-400 p-1">
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
};
