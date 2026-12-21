'use client';

import React from 'react';
import { BookOpen, Database, ShieldCheck, X } from 'lucide-react';
import { useLanguage } from '../LanguageProvider';

interface LiquidityMethodologyModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const LiquidityMethodologyModal: React.FC<LiquidityMethodologyModalProps> = ({
  isOpen,
  onClose,
}) => {
  const { isZh, t } = useLanguage();
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        className="fixed inset-0 bg-slate-950/65 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />
      <div className="relative w-full max-w-3xl max-h-[88vh] overflow-y-auto rounded-2xl bg-white dark:bg-[#080f1e] border border-terminal-border shadow-2xl p-6 z-10">
        <div className="flex items-center justify-between pb-4 border-b border-terminal-border mb-5">
          <div className="flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
              {t(
                '市场流动性监控方法论与真实数据口径说明',
                'Market Liquidity Methodology & Official Data Specification'
              )}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t('关闭方法论弹窗', 'Close methodology modal')}
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {isZh ? (
          <div className="space-y-4 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
            <div className="p-3.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/25 border border-emerald-200 dark:border-emerald-800/60">
              <div className="flex items-center gap-1.5 font-bold text-emerald-800 dark:text-emerald-300 mb-1">
                <ShieldCheck className="w-4 h-4" />
                严格零伪造与数据透明度原则
              </div>
              <p>
                本页面所有 22 项流动性指标（完整覆盖 12 项核心清单指标 + 10 项机构级补充指标）均 100% 拉取自权威官方公开接口并持久化至本地 SQLite 数据库。若上游接口暂时不可达或尚未同步，界面严格显示 <code>N/A</code> 并附带诊断提示，绝不构造模拟或伪造数值。
              </p>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-2 flex items-center gap-1.5">
                <Database className="w-4 h-4 text-sky-500" />
                五大权威公开数据源
              </h3>
              <ul className="space-y-1.5 list-disc pl-5">
                <li>
                  <strong>FRED (St. Louis Fed)</strong>：<code>SOFR</code>、<code>IORB</code>、<code>EFFR</code>、<code>BAMLH0A0HYM2</code> (HY OAS)、<code>BAMLC0A0CM</code> (IG OAS)、<code>DCPF3M</code> &amp; <code>DTB3</code> (3M 商票与国库券)、<code>WRESBAL</code> (银行准备金)、<code>WALCL</code> (联储总资产)、<code>WTREGEN</code> (TGA)、<code>RRPONTSYD</code> (ON RRP)、<code>NFCI</code> / <code>ANFCI</code>、<code>STLFSI4</code>、<code>VIXCLS</code>、<code>T10Y2Y</code>、<code>DGS2/5/10/20/30</code>。
                </li>
                <li>
                  <strong>纽约联储 (Federal Reserve Bank of New York)</strong>：官方准备金需求弹性 CSV（<code>elasticity-data.csv</code>，含 50th 主估计与 68%/95% 置信区间）、公开市场回购 API（<code>markets.newyorkfed.org/api/rp/repo</code>，汇总每日 AM/PM SRF 获配额）、一级交易商 FR 2004 API（美债交割失败 <code>PDFTD-USTET</code>、日均成交 <code>PDGSWOEXTTOT</code>、净库存 <code>PDPOSGST-TOT</code>）。
                </li>
                <li>
                  <strong>美联储理事会 (Federal Reserve Board)</strong>：每日 Svensson 理论平滑美债收益率曲线（<code>feds200628.csv</code>）。
                </li>
                <li>
                  <strong>美国财政部金融研究办公室 (OFR)</strong>：官方日频金融压力指数（<code>fsi.csv</code>），含总指数及信用、股市估值、避险资产、融资管道、波动率五大实时分项。
                </li>
                <li>
                  <strong>ICE BofA MOVE 指数</strong>：通过公开行情接口获取 <code>^MOVE</code> 每日收盘价，衡量未来 1 个月美债期权隐含利率波动率。
                </li>
              </ul>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-1.5">
                核心衍生指标公式说明
              </h3>
              <div className="space-y-2 font-mono bg-slate-50 dark:bg-[#0c1528] p-3.5 rounded-xl border border-terminal-border text-[11px]">
                <div>
                  <strong>美联储净流动性 ($T)</strong> = (WALCL − WTREGEN − RRPONTSYD × 1,000) / 1,000,000
                </div>
                <div>
                  <strong>SOFR−IORB / EFFR−IORB (bps)</strong> = (SOFR 或 EFFR − IORB) × 100
                </div>
                <div>
                  <strong>CP−T-Bill Spread (bps)</strong> = (DCPF3M − DTB3) × 100（同为美联储 H.15 3个月贴现基准）
                </div>
                <div>
                  <strong>美债市场深度代理 — 曲线拟合噪声 (bps)</strong> = RMSE(CMT_m − SVENPY_m) × 100，m ∈ {'{2Y, 5Y, 10Y, 20Y, 30Y}'}
                </div>
              </div>
              <p className="mt-2 text-slate-600 dark:text-slate-400">
                关于<strong>美债市场深度</strong>：BrokerTec / J.P. Morgan 盘口前三档挂单深度属于商业付费授权数据。本系统采用国际顶级期刊 Hu, Pan &amp; Wang (2013, <em>Journal of Finance</em>) 及彭博美债流动性指数（<code>GVLQUSD</code>）同源的<strong>收益率曲线拟合噪声</strong>（基于官方美联储 Svensson 曲线与 CMT 实际收益率的跨期限偏离 RMSE），并同步联动纽约联储一级交易商美债结算失败量（Fails）、成交量与净持仓进行交叉印证。
              </p>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-1.5">
                综合流动性压力指数 (0–100)
              </h3>
              <p>
                每个带方向性的指标依据可配置阈值（<code>config/thresholds.json</code>）映射至 0–100 压力分（0–25 充裕宽松，25–50 中性正常，50–75 边际偏紧，75–100 压力警示），按五大维度加权合成：货币市场与准备金 (25%)、美联储净流动性 (20%)、信用与短期融资 (20%)、美债深度与波动 (20%)、系统性金融压力 (15%)。维度内核心指标权重为扩展指标的 1.5 倍。
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-4 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
            <div className="p-3.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/25 border border-emerald-200 dark:border-emerald-800/60">
              <div className="flex items-center gap-1.5 font-bold text-emerald-800 dark:text-emerald-300 mb-1">
                <ShieldCheck className="w-4 h-4" />
                Zero-Fabrication &amp; Full Data Transparency Policy
              </div>
              <p>
                All 22 liquidity indicators on this page (12 core checklist indicators + 10 institutional supplemental metrics) are fetched 100% from authoritative public official APIs and persisted in local SQLite storage. If an upstream feed is unreachable or unsynced, the UI strictly displays <code>N/A</code> with diagnostic warnings—never synthetic or fabricated figures.
              </p>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-2 flex items-center gap-1.5">
                <Database className="w-4 h-4 text-sky-500" />
                Five Authoritative Official Data Sources
              </h3>
              <ul className="space-y-1.5 list-disc pl-5">
                <li>
                  <strong>FRED (St. Louis Fed)</strong>: <code>SOFR</code>, <code>IORB</code>, <code>EFFR</code>, <code>BAMLH0A0HYM2</code> (HY OAS), <code>BAMLC0A0CM</code> (IG OAS), <code>DCPF3M</code> &amp; <code>DTB3</code> (3M Financial CP &amp; T-Bill), <code>WRESBAL</code> (Bank Reserves), <code>WALCL</code> (Fed Assets), <code>WTREGEN</code> (TGA), <code>RRPONTSYD</code> (ON RRP), <code>NFCI</code> / <code>ANFCI</code>, <code>STLFSI4</code>, <code>VIXCLS</code>, <code>T10Y2Y</code>, <code>DGS2/5/10/20/30</code>.
                </li>
                <li>
                  <strong>Federal Reserve Bank of New York</strong>: Official Reserve Demand Elasticity CSV (<code>elasticity-data.csv</code> with 50th median and 68%/95% credible bands), Open Market Repo API (<code>markets.newyorkfed.org/api/rp/repo</code> aggregating daily AM/PM SRF operations), and Primary Dealer FR 2004 API (Treasury delivery fails <code>PDFTD-USTET</code>, dealer transactions <code>PDGSWOEXTTOT</code>, net positions <code>PDPOSGST-TOT</code>).
                </li>
                <li>
                  <strong>Federal Reserve Board</strong>: Daily Svensson fitted smooth Treasury yield curve parameters (<code>feds200628.csv</code>).
                </li>
                <li>
                  <strong>U.S. Treasury Office of Financial Research (OFR)</strong>: Daily Financial Stress Index (<code>fsi.csv</code>) including the composite and all 5 sub-indices (Credit, Equity Valuation, Safe Assets, Funding, Volatility).
                </li>
                <li>
                  <strong>ICE BofA MOVE Index</strong>: Daily closing quote for <code>^MOVE</code> tracking 1-month implied volatility of US Treasury options.
                </li>
              </ul>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-1.5">
                Derived Formula Definitions
              </h3>
              <div className="space-y-2 font-mono bg-slate-50 dark:bg-[#0c1528] p-3.5 rounded-xl border border-terminal-border text-[11px]">
                <div>
                  <strong>Fed Net Liquidity ($T)</strong> = (WALCL − WTREGEN − RRPONTSYD × 1,000) / 1,000,000
                </div>
                <div>
                  <strong>SOFR−IORB / EFFR−IORB (bps)</strong> = (SOFR or EFFR − IORB) × 100
                </div>
                <div>
                  <strong>CP−T-Bill Spread (bps)</strong> = (DCPF3M − DTB3) × 100 (both Fed H.15 3-month discount basis)
                </div>
                <div>
                  <strong>Treasury Depth Proxy — Curve Fitting Noise (bps)</strong> = RMSE(CMT_m − SVENPY_m) × 100, m ∈ {'{2Y, 5Y, 10Y, 20Y, 30Y}'}
                </div>
              </div>
              <p className="mt-2 text-slate-600 dark:text-slate-400">
                Regarding <strong>Treasury Market Depth</strong>: BrokerTec / J.P. Morgan top-of-book order-book depth requires commercial licensing. This dashboard implements the peer-reviewed <strong>Yield Curve Fitting Noise</strong> methodology of Hu, Pan &amp; Wang (2013, <em>Journal of Finance</em>) and the Bloomberg US Government Securities Liquidity Index (<code>GVLQUSD</code>) using official Fed Svensson vs. CMT deviations, cross-checked against NY Fed Primary Dealer fails, volumes, and inventories.
              </p>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-1.5">
                Composite Liquidity Stress Score (0–100)
              </h3>
              <p>
                Each directional indicator maps via configurable thresholds (<code>config/thresholds.json</code>) to a 0–100 stress scale (0–25 Ample/Loose, 25–50 Neutral/Normal, 50–75 Tightening/Caution, 75–100 Stress Alert), aggregated across five weighted pillars: Money Market &amp; Reserves (25%), Fed Net Liquidity (20%), Credit &amp; Short-Term Funding (20%), Treasury Depth &amp; Volatility (20%), and Systemic Stress (15%). Core indicators receive 1.5× weight relative to supplemental metrics within each pillar.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
