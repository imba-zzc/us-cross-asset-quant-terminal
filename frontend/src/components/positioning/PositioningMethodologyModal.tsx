'use client';

import React from 'react';
import { BookOpen, X, ShieldCheck, AlertTriangle } from 'lucide-react';
import { useLanguage } from '../LanguageProvider';

interface PositioningMethodologyModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const PositioningMethodologyModal: React.FC<PositioningMethodologyModalProps> = ({
  isOpen,
  onClose,
}) => {
  const { t } = useLanguage();
  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t('CTA 与杠杆基金仓位方法论', 'CTA & Leveraged Funds Methodology')}
      onClick={onClose}
      className="fixed inset-0 z-50 bg-slate-950/70 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-3xl max-h-[86vh] overflow-y-auto rounded-2xl bg-white dark:bg-[#091020] border border-terminal-border shadow-2xl p-6 font-sans"
      >
        <div className="flex items-center justify-between border-b border-terminal-border pb-3 mb-4">
          <div className="flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-amber-600 dark:text-amber-400" />
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
              {t('数据源透明披露与量化建模方法论', 'Data Provenance & Quantitative Methodology')}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="space-y-5 text-xs md:text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {/* Section 1: CFTC Official COT */}
          <div className="rounded-xl p-4 bg-emerald-50/50 dark:bg-emerald-950/20 border border-emerald-200 dark:border-emerald-900/50">
            <h3 className="font-mono font-bold text-emerald-800 dark:text-emerald-300 flex items-center gap-1.5 mb-2">
              <ShieldCheck className="w-4 h-4" />
              {t('1. 杠杆基金净仓位：U.S. CFTC 官方 Socrata 公共报告接口 (100% 监管原数据)', '1. Leveraged Funds Net Positioning: Official U.S. CFTC Socrata Public Reporting API')}
            </h3>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <b>{t('金融期货 (TFF 报告):', 'Financial Futures (TFF):')}</b>{' '}
                {t(
                  '直接拉取美国商品期货交易委员会 (CFTC) 官方 Traders in Financial Futures 数据集 — 仅期货 (gpe5-46if) 与 期货+期权合并 (yw9f-hn96)，精确提取「杠杆基金 (Leveraged Funds / 对冲基金、CTA 与 CPO)」及对手盘「资产管理公司 (Asset Managers)」与「做市商/银行 (Dealers)」持仓。覆盖美股指 (ES/NQ/RTY/YM/VX)、美债/SOFR (ZN/ZT/ZF/ZB/UB/SR3) 与主要外汇/BTC 共 19 个核心品种。',
                  'Directly queries official U.S. CFTC Traders in Financial Futures datasets — Futures Only (gpe5-46if) & Combined (yw9f-hn96) — reporting Leveraged Funds, Asset Managers, Dealers, and Other Reportables across 19 Equity, Rates, FX & BTC contracts.'
                )}
              </li>
              <li>
                <b>{t('大宗商品 (Disaggregated 报告):', 'Commodities (Disaggregated):')}</b>{' '}
                {t(
                  '直接拉取 CFTC 官方分项报告 — 仅期货 (72hh-3qpy) 与 合并 (kh3c-gbw2)，提取黄金 (GC)、白银 (SI)、WTI 原油 (CL)、铜 (HG)、天然气 (NG) 的「管理基金 (Managed Money，含 CTA、CPO 及商品对冲基金)」官方净仓位。',
                  'Directly queries CFTC Disaggregated datasets (72hh-3qpy / kh3c-gbw2) for Managed Money (CTAs, CPOs & commodity hedge funds) across Gold, Silver, WTI Crude, Copper, and Natural Gas.'
                )}
              </li>
              <li>
                <b>{t('披露节奏与估值口径:', 'Release Cadence & Notional Valuation:')}</b>{' '}
                {t(
                  'CFTC 每周五美东 15:30 发布截至当周二收盘的官方持仓快照。名义敞口 ($B) = 净合约张数 × 交易所合约乘数 × 当周二期货收盘价 ÷ 10^9。四大股指须同周、同报告口径齐全。单品种先取 52 / 156 周窗口，再按最新一期的单位过滤。优先使用净持仓占比，无法恢复本期占比时整段使用净合约数。分位数按并列平均秩计算。',
                  'Published every Friday at 15:30 ET reflecting Tuesday closes. Estimated Net Notional ($B) = Net Contracts × Contract Multiplier × Tuesday Close ÷ 1e9. Equity totals require all four futures on the same report date and basis. Select 52 / 156 weeks before filtering. Use net %OI throughout, or net contracts throughout when the latest %OI cannot be recovered. Ties share the average rank.'
                )}
              </li>
            </ul>
          </div>

          {/* Section 2: Systematic CTA Model + Real CTA ETF Cross-Check */}
          <div className="rounded-xl p-4 bg-amber-50/50 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-900/50">
            <h3 className="font-mono font-bold text-amber-800 dark:text-amber-300 mb-2">
              {t('2. CTA 实时仓位及历史走势：真实期货行情驱动的系统化 CTA 模型 + 实盘 ETF 交叉验证', '2. Systematic CTA Live Positioning: Real Futures Market Model + Live CTA ETF Validation')}
            </h3>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <b>{t('透明披露（重要）:', 'Transparent Disclosure:')}</b>{' '}
                {t(
                  '全球没有任何交易所或监管机构提供全市场 CTA 实时持仓直连数据；高盛 (GS)、美银 (BofA)、野村 (Nomura) 等华尔街主经纪商的每日 CTA 仓位报告同样基于「多周期趋势信号 + 波动率目标缩放」模型对真实期货行情实时推算。本终端严格遵循该机构标准并明示为「基于真实实时期货行情推算的模型仓位」。',
                  'No exchange publishes an aggregate live CTA positioning tape; Wall Street prime desks (GS, BofA, Nomura) compute daily CTA positioning using multi-horizon trend-following + volatility-targeting replication models over live futures prices. All outputs are transparently labeled model-derived.'
                )}
              </li>
              <li>
                <b>{t('多周期趋势信号 (Baltas-Kosowski / TSMOM):', 'Multi-Horizon Trend Signal:')}</b>{' '}
                {t(
                  '对 18 个全球主力期货 (Yahoo Finance 实时报价 + 5年日线 OHLCV) 同步计算三速指数均线交叉：短周期 EMA(10/30, 权重25%)、中周期 EMA(20/60, 权重40%)、长周期 EMA(50/200, 权重35%)，使用解析随机游走标准差因子归一化并通过 tanh 响应函数平滑映射至 [-100%, +100%]。',
                  'Computes 3-speed EMA crossovers across 18 global futures (Yahoo Finance live quotes + 5Y daily OHLCV): Fast 10/30 (25%), Medium 20/60 (40%), Slow 50/200 (35%), normalized by exact analytical random-walk crossover std and squashed via tanh into [-100%, +100%].'
                )}
              </li>
              <li>
                <b>{t('波动率目标缩放 (Volatility Targeting):', 'Volatility Targeting Overlay:')}</b>{' '}
                {t(
                  '采用混合快慢实现波动率 σ = max(EWMA_20d, Std_60d) × √252，缩放系数 v = clip(σ_target / σ, 0.30, 1.50)，最终 CTA 仓位 = clip(CompositeSignal × v, -100%, +100%)。当市场波动率骤升时，模型会如真实 CTA 风控引擎一样迅速机械降杠杆。',
                  'Hybrid fast/slow realized vol σ = max(EWMA_20d, Std_60d) × √252 drives risk scaling v = clip(σ_target / σ, 0.30, 1.50), yielding CTA Position = clip(CompositeSignal × v, -100%, +100%). Volatility spikes trigger immediate mechanical de-leveraging.'
                )}
              </li>
              <li>
                <b>{t('翻转触发位与 1 周五情景推演:', 'Trigger Pivots & 1-Week Scenario Flows:')}</b>{' '}
                {t(
                  '精确求解 5 个交易日内令快慢均线交叉的理论价格触发位 (Pivot Short/Med/Long)，并沿 -2σ / -1σ / 横盘 0% / +1σ / +2σ 五条未来一周价格路径动态步进重算全套均线与波动率，输出量化预期资金流 Δ%。',
                  'Solves exact 5-day convergence flip prices for each horizon and simulates 5 forward trading days along -2σ, -1σ, Flat, +1σ, +2σ paths to project exact Δ% CTA flow.'
                )}
              </li>
              <li>
                <b>{t('真实机构实盘交叉验证:', 'Real-Money Institutional Cross-Checks:')}</b>{' '}
                {t(
                  '同步拉取 Simplify 管理期货策略 ETF (CTA, ~8.7亿美元规模) 官网每日官方 EOD 持仓簿 (Excel) 展示真实真金白银期货持仓，并实时计算本模型与 DBMF (SG CTA 复制 ETF) / KMLM / CTA 的 1 年日收益实证相关系数。',
                  'Directly parses Simplify Managed Futures ETF (CTA) official daily EOD holdings workbook and computes live 1Y empirical return correlations against DBMF (SG CTA replication ETF), KMLM, and CTA.'
                )}
              </li>
            </ul>
          </div>

          {/* Section 3: Key Caveats */}
          <div className="rounded-xl p-4 bg-slate-50 dark:bg-slate-900/60 border border-terminal-border">
            <h3 className="font-mono font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1.5 mb-2">
              <AlertTriangle className="w-4 h-4 text-rose-500" />
              {t('3. 重要交易解读注意事项 (基差套利与结构性空头)', '3. Key Institutional Caveats (Basis Trades & Structural Baselines)')}
            </h3>
            <ul className="list-disc pl-5 space-y-1">
              <li>
                {t(
                  '美债期货 (ZT/ZF/ZN/ZB/UB) 与 CME 比特币期货 (BTC) 中，CFTC 杠杆基金的巨额净空头很大一部分属于「现券-期货基差套利 (Cash-Futures Basis Trade)」或现货 ETF 套利对冲，并非单纯看空方向性押注；务必同步对比「资产管理公司 (Asset Managers)」净多头及 3 年历史分位变化。',
                  'Large Leveraged Funds net shorts in UST futures (ZT/ZF/ZN/ZB/UB) and CME Bitcoin futures heavily reflect Cash-Futures Basis Trades (long cash bond / spot ETF vs short futures) rather than pure directional bearishness; always evaluate alongside Asset Manager longs and 3Y percentiles.'
                )}
              </li>
              <li>
                {t(
                  '同样地，标普500 (ES) 杠杆基金长期处于结构性净空状态（对冲个股多头组合与指数融资套利），因此即使净头寸为负值，若处于近 3 年 85% 以上分位，仍代表「空头极度回补」的相对偏多拥挤状态。',
                  'Similarly, Leveraged Funds in E-mini S&P 500 (ES) maintain a structural net-short baseline (hedging single-stock books & equity financing); a 3Y percentile ≥85% while net-negative therefore signals a Short-Covering High rather than outright net long.'
                )}
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
};
