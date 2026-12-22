'use client';

import React, { useEffect } from 'react';
import { X, ShieldCheck, Database, Calculator, AlertTriangle } from 'lucide-react';
import { useLanguage } from '../LanguageProvider';

interface CdsMethodologyModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const CdsMethodologyModal: React.FC<CdsMethodologyModalProps> = ({
  isOpen,
  onClose,
}) => {
  const { isZh, t } = useLanguage();
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t('CDS 数据溯源与 ISDA 定价方法论', 'CDS Data Provenance & ISDA Pricing Methodology')}
      onClick={onClose}
      className="fixed inset-0 z-50 bg-slate-900/50 dark:bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-3xl max-h-[88vh] overflow-y-auto rounded-xl bg-white dark:bg-[#090e1a] border border-terminal-border shadow-2xl"
      >
        {/* Header */}
        <div className="p-5 border-b border-terminal-border flex items-center justify-between sticky top-0 bg-white/95 dark:bg-[#090e1a]/95 backdrop-blur">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-sky-600 dark:text-sky-400" />
            <h2 className="text-base font-mono font-bold uppercase tracking-wider text-slate-900 dark:text-white">
              {t('CDS 数据溯源与 ISDA 定价方法论', 'CDS Data Provenance & ISDA Pricing Methodology')}
            </h2>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-5 font-mono text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          {/* Section 1: Authoritative Data Source */}
          <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2">
            <div className="flex items-center gap-2 text-sky-700 dark:text-sky-400 font-bold uppercase">
              <Database className="w-4 h-4" />
              {t('1. 权威监管披露数据源', '1. Authoritative Regulatory Data Sources')}
            </div>
            {isZh ? (
              <>
                <p>
                  本页面全部企业 CDS 利差均直接源自美国多德-弗兰克法案强制披露的{' '}
                  <strong className="text-slate-900 dark:text-white">
                    DTCC 公开价格披露数据库 (PPD)
                  </strong>
                  ：
                </p>
                <ul className="list-disc pl-5 space-y-1 text-slate-600 dark:text-slate-400">
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">单名企业 CDS</strong>：SEC
                    Regulation SBSR 每日汇总成交报告（
                    <code className="text-sky-700 dark:text-sky-300">SEC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip</code>）。
                    严格筛选新达成市场交易（<code>NEWT / TRAD</code>）、美元高级无担保单名企业 CDS（<code>NA/CDS Corp SN Sr</code>），锁定基准 5Y IMM 到期窗口（3.75–5.75 年）。
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">信用指数基准</strong>：CFTC
                    每日汇总报告（
                    <code className="text-sky-700 dark:text-sky-300">CFTC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip</code>），提取 <code>CDX.NA.IG</code> 与 <code>CDX.NA.HY</code> 5Y 主力合约。
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">折现利率曲线</strong>：美国财政部官方 5 年期平价收益率曲线（<code>home.treasury.gov</code>）。
                  </li>
                </ul>
              </>
            ) : (
              <>
                <p>
                  All corporate CDS spreads on this page are sourced directly from official{' '}
                  <strong className="text-slate-900 dark:text-white">
                    DTCC Public Price Dissemination (PPD)
                  </strong>{' '}
                  trade repositories mandated under Dodd-Frank:
                </p>
                <ul className="list-disc pl-5 space-y-1 text-slate-600 dark:text-slate-400">
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">Single-Name Corporate CDS</strong>: SEC
                    Regulation SBSR cumulative daily reports (
                    <code className="text-sky-700 dark:text-sky-300">SEC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip</code>).
                    Filtered strictly to new market trades (<code>NEWT / TRAD</code>), senior
                    unsecured single-name USD corporate CDS (<code>NA/CDS Corp SN Sr</code>),
                    benchmark 5Y IMM maturity window (3.75–5.75Y).
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">Credit Index Benchmarks</strong>: CFTC
                    daily cumulative reports (
                    <code className="text-sky-700 dark:text-sky-300">CFTC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip</code>)
                    for <code>CDX.NA.IG</code> and <code>CDX.NA.HY</code> 5Y on-the-run contracts.
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">Discount Curve</strong>: Official U.S.
                    Department of the Treasury 5-Year Par Yield Curve (
                    <code>home.treasury.gov</code>).
                  </li>
                </ul>
              </>
            )}
          </div>

          {/* Section 2: ISDA Standard Model Conversion */}
          <div className="p-4 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2">
            <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400 font-bold uppercase">
              <Calculator className="w-4 h-4" />
              {t('2. ISDA 标准模型平价利差反演', '2. ISDA Standard Model Par Spread Derivation')}
            </div>
            {isZh ? (
              <>
                <p>
                  标准北美企业（SNAC）CDS 合约按固定票息（投资级 100 bps，高收益如 CoreWeave 为 500 bps）叠加前期现金交割（<code>UFRO</code>）交易。
                </p>
                <ul className="list-disc pl-5 space-y-1 text-slate-600 dark:text-slate-400">
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">直接利差报价</strong>：当交易商直接披露运行利差（<code>Spread-Leg 1</code>）时直接采信并作为方向校准锚。
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">UFRO 反推平价利差</strong>：针对仅报前期费用的成交（含 DTCC 对 <code>$5,000,000+</code> 大宗封顶按同比例缩放的记录），采用 ISDA 恒定违约强度模型（季度 IMM 日历、ACT/360 应计、T+1 生效、T+3 结算、40% 高级回收率）反演平价利差。方向不明时只用当日或此前未过期的直接利差锚点。缺少可用锚点且双向均可行时保留候选，结果为 N/A。
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">5 年期隐含违约概率</strong>：{' '}
                    <code>PD(5Y) = 1 - exp(-(s / (1 - R)) * 5)</code>，其中回收率 <code>R = 40%</code>。
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">日频聚合</strong>：对当日全部有效 5Y 成交取去极值中位数，过滤单笔错报噪音。
                  </li>
                </ul>
              </>
            ) : (
              <>
                <p>
                  Standard North American Corporate (SNAC) CDS contracts trade with fixed running
                  coupons (100 bps for Investment Grade, 500 bps for High Yield such as CoreWeave)
                  plus an upfront cash exchange (<code>UFRO</code>).
                </p>
                <ul className="list-disc pl-5 space-y-1 text-slate-600 dark:text-slate-400">
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">Direct Spread Prints</strong>: When dealers
                    report running spread directly (<code>Spread-Leg 1</code>), it is captured
                    verbatim and used as a temporal sign anchor.
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">UFRO-to-Par-Spread Inversion</strong>: For
                    upfront-only prints, dirty upfront (scaled consistently by DTCC even on{' '}
                    <code>$5,000,000+</code> capped blocks) is inverted using the ISDA flat-hazard-rate
                    model (quarterly IMM schedule, ACT/360 accrued from previous IMM date, T+1 step-in,
                    T+3 cash settlement, 40% senior recovery). Unsigned amounts use only same-day or earlier unexpired direct anchors. Ambiguous pairs without an anchor remain N/A.
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">5Y Implied Default Probability</strong>:{' '}
                    <code>PD(5Y) = 1 - exp(-(s / (1 - R)) * 5)</code> with recovery{' '}
                    <code>R = 40%</code>.
                  </li>
                  <li>
                    <strong className="text-slate-900 dark:text-slate-200">Daily Aggregation</strong>: Median across
                    qualifying 5Y trades with outlier trimming to reject single misreported prints.
                  </li>
                </ul>
              </>
            )}
          </div>

          {/* Section 3: Neocloud Coverage Transparency */}
          <div className="p-4 rounded-lg bg-amber-50 dark:bg-amber-950/25 border border-amber-300 dark:border-amber-800/60 space-y-2">
            <div className="flex items-center gap-2 text-amber-700 dark:text-amber-400 font-bold uppercase">
              <AlertTriangle className="w-4 h-4" />
              {t('3. 新云标的覆盖透明度与严格零伪造原则', '3. Neocloud Coverage & Strict Zero-Fabrication Policy')}
            </div>
            {isZh ? (
              <>
                <p className="text-amber-900 dark:text-amber-100/85">
                  在机构 OTC 信用市场中，{' '}
                  <strong className="text-amber-950 dark:text-white">CoreWeave (CRWV)</strong> 与{' '}
                  <strong className="text-amber-950 dark:text-white">Oracle (ORCL)</strong> 以及大型云巨头（MSFT、GOOGL、AMZN、META、NVDA、AVGO、AMD、INTC、DELL、IBM、AAPL）和数据中心 REIT（EQIX、IRM、DLR）均具备活跃的日频 5Y 单名 CDS 成交。
                </p>
                <p className="text-amber-900 dark:text-amber-100/85">
                  尚未发行大规模机构级高级无担保债券的新兴纯算力云厂商（如{' '}
                  <strong className="text-amber-950 dark:text-white">Nebius (NBIS)</strong>、{' '}
                  <strong className="text-amber-950 dark:text-white">IREN</strong> 及{' '}
                  <strong className="text-amber-950 dark:text-white">Applied Digital (APLD)</strong>）目前在 DTCC SEC SBSDR 中暂无活跃 5Y SNAC 单名 CDS 市场。系统会自动持续监测，在无真实成交前严格显示 <code>N/A</code>，绝不臆造或合成估算。
                </p>
              </>
            ) : (
              <>
                <p className="text-amber-900 dark:text-amber-100/85">
                  In the institutional OTC credit market,{' '}
                  <strong className="text-amber-950 dark:text-white">CoreWeave (CRWV)</strong> and{' '}
                  <strong className="text-amber-950 dark:text-white">Oracle (ORCL)</strong> have highly liquid daily
                  5Y single-name CDS markets alongside hyperscalers (MSFT, GOOGL, AMZN, META, NVDA,
                  AVGO, AMD, INTC, DELL, IBM, AAPL) and AI data center REITs (EQIX, IRM, DLR).
                </p>
                <p className="text-amber-900 dark:text-amber-100/85">
                  Newer pure-play Neoclouds without large institutional senior unsecured bond stacks
                  (such as <strong className="text-amber-950 dark:text-white">Nebius (NBIS)</strong>,{' '}
                  <strong className="text-amber-950 dark:text-white">IREN</strong>, and{' '}
                  <strong className="text-amber-950 dark:text-white">Applied Digital (APLD)</strong>) do not currently
                  have active 5Y SNAC single-name CDS markets in DTCC SEC SBSDR. They are monitored
                  automatically and displayed strictly as <code>N/A</code> — never estimated or
                  synthesized.
                </p>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
