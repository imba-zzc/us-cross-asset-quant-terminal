'use client';

import React from 'react';
import { BookOpen, Database, ShieldCheck, X } from 'lucide-react';
import { useLanguage } from '../LanguageProvider';

interface ValuationMethodologyModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const ValuationMethodologyModal: React.FC<ValuationMethodologyModalProps> = ({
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
            <BookOpen className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
              {t(
                '美股三大指数基本面估值方法论与真实数据源披露',
                'US Major Index Valuation Methodology & Authoritative Sources'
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
                100% 官方公开真实数据源 · 严禁伪造
              </div>
              <p>
                本页面覆盖<strong>纳斯达克 100 (NDX)</strong>、<strong>标普 500 (SPX)</strong> 与<strong>道琼斯 30 (DJI)</strong> 的历史 <strong>PE、PS、PB、PCF、P/FCF、FCF Yield 及合计 FCF ($B)</strong> 走势。所有财务指标均直接拉取自<strong>美国证监会 SEC EDGAR 官方 XBRL 财报库</strong>，所有成分股名单取自<strong>官方指数 ETF 每日持仓披露</strong>，并持久化至本地 SQLite。当某项指标分母为负或缺失时严格输出 <code>N/A</code>，绝不以 0 或拟合值替代。
              </p>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-2 flex items-center gap-1.5">
                <Database className="w-4 h-4 text-sky-500" />
                四大官方数据来源
              </h3>
              <ul className="space-y-1.5 list-disc pl-5">
                <li>
                  <strong>U.S. SEC EDGAR Official XBRL API</strong>（<code>data.sec.gov/api/xbrl/companyfacts</code> &amp; <code>company_tickers.json</code>）：逐家解析 10-K、10-Q、20-F、40-F 官方财务报表，兼容 <code>us-gaap</code> 与 <code>ifrs-full</code> 会计准则，按报告期优先级无缝衔接会计科目更迭（如 ASC-606 营收标签切换及 <code>PaymentsToAcquireProductiveAssets</code> 资本开支标签）。
                </li>
                <li>
                  <strong>State Street SPDR 官方持仓</strong>：实时获取 <code>SPY</code>（标普500）与 <code>DIA</code>（道琼斯30）每日官方持仓 XLSX。
                </li>
                <li>
                  <strong>BlackRock iShares 官方持仓</strong>：实时获取 <code>XQQ</code>（纳斯达克100）每日官方持仓 CSV。对双类股发行人（如 <code>GOOGL+GOOG</code>、<code>FOXA+FOX</code>、<code>NWSA+NWS</code>）严格按唯一 SEC CIK 归并，杜绝任何重复计算。
                </li>
                <li>
                  <strong>历史行情、拆股复原与汇率</strong>：通过公开市场接口获取三大基准指数点位（<code>^NDX / ^GSPC / ^DJI</code>）、近 10 年周频收盘价、历史拆股事件（用于还原未复权名义股价以匹配各期原始申报股本）及外币财报历史汇率（<code>EURUSD / GBPUSD / CADUSD / CNYUSD</code>）。
                </li>
              </ul>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-1.5">
                核心计算公式与指数加权口径
              </h3>
              <div className="space-y-2 font-mono bg-slate-50 dark:bg-[#0c1528] p-3.5 rounded-xl border border-terminal-border text-[11px]">
                <div>
                  <strong>滚动12个月 (TTM) 精确还原：</strong> TTM(Q<sub>k</sub>, FY<sub>y</sub>) = YTD(Q<sub>k</sub>, FY<sub>y</sub>) + Annual(FY<sub>y−1</sub>) − YTD(Q<sub>k</sub>, FY<sub>y−1</sub>)
                </div>
                <div>
                  <strong>自由现金流 (FCF)：</strong> TTM FCF = TTM 经营活动现金流净额 (OCF) − TTM 资本开支 (CapEx)
                </div>
                <div>
                  <strong>纳斯达克100 &amp; 标普500（市值加权聚合）：</strong> 估值倍数 = ∑ 历史市值<sub>i</sub>(t) ÷ ∑ 对应基本面<sub>i</sub>(t)
                </div>
                <div>
                  <strong>道琼斯30（DJIA 官方价格加权）：</strong> 估值倍数 = ∑ 名义股价<sub>i</sub>(t) ÷ ∑ 每股基本面<sub>i</sub>(t)
                </div>
                <div>
                  <strong>FCF 收益率 (%)：</strong> FCF Yield = (聚合 TTM FCF ÷ 聚合市值) × 100%（道指为 ∑ 每股 FCF ÷ ∑ 股价）
                </div>
              </div>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-1.5">
                重要机构口径说明（透明披露）
              </h3>
              <ul className="space-y-1.5 list-disc pl-5 text-slate-600 dark:text-slate-400">
                <li>
                  <strong>PCF / FCF 剔除金融口径（默认推荐）：</strong>银行、券商与保险机构的 GAAP 经营现金流包含客户存款、信贷投放与交易性金融资产的巨幅变动（如大型银行单季 OCF 可达 −$80B），会严重扭曲指数级市现率与自由现金流估值。系统直接通过 SEC 银行/保险专属 XBRL 科目识别金融机构，在 <code>剔除金融</code> 口径下仅对 PCF 与 FCF 排除金融机构（PE / PS / PB 始终包含全成分），并支持一键切换 <code>全成分口径</code> 对比。
                </li>
                <li>
                  财报按美东收盘时已披露的版本计入。只有申报日期时延至下一交易日，TTM 取最晚组成项披露时间。股本异常值仅与此前样本比较，不用当前 ETF 权重推算历史 ADR 比例。固定当前成分股有幸存者偏差。
                </li>
                <li>
                  <strong>固定当前成分回溯口径：</strong>历史 1–10 年曲线基于当前官方成分股篮子自下而上回溯重建（Constant-Basket Bottom-Up Reconstruction），反映当下指数核心资产群体的长期估值演变；历史成分变更可能造成显著偏差。
                </li>
              </ul>
            </div>
          </div>
        ) : (
          <div className="space-y-4 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
            <div className="p-3.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/25 border border-emerald-200 dark:border-emerald-800/60">
              <div className="flex items-center gap-1.5 font-bold text-emerald-800 dark:text-emerald-300 mb-1">
                <ShieldCheck className="w-4 h-4" />
                100% Official Real Data Sources · Strict Zero-Fabrication Policy
              </div>
              <p>
                Tracks weekly historical <strong>PE, PS, PB, PCF, P/FCF, FCF Yield, and Aggregate TTM FCF ($B)</strong> across <strong>Nasdaq 100 (NDX)</strong>, <strong>S&amp;P 500 (SPX)</strong>, and <strong>Dow Jones 30 (DJI)</strong>. Every corporate financial series is extracted directly from <strong>U.S. SEC EDGAR Official XBRL CompanyFacts</strong> and matched against official daily ETF holdings and historical market closes. Non-positive denominators or missing data strictly render as <code>N/A</code>.
              </p>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-2 flex items-center gap-1.5">
                <Database className="w-4 h-4 text-sky-500" />
                Authoritative Public Feeds
              </h3>
              <ul className="space-y-1.5 list-disc pl-5">
                <li>
                  <strong>U.S. SEC EDGAR XBRL CompanyFacts</strong> (10-K / 10-Q / 20-F / 40-F): Supports both <code>us-gaap</code> and <code>ifrs-full</code> taxonomies with period-level tag stitching across accounting taxonomy transitions.
                </li>
                <li>
                  <strong>State Street SPDR Official Holdings</strong>: Daily <code>SPY</code> (S&amp;P 500) and <code>DIA</code> (Dow 30) rosters.
                </li>
                <li>
                  <strong>BlackRock iShares Official Holdings</strong>: Daily <code>XQQ</code> (Nasdaq 100) roster. Dual share classes (<code>GOOGL+GOOG</code>, <code>FOXA+FOX</code>, <code>NWSA+NWS</code>) are grouped by unique SEC CIK so issuers are never double-counted.
                </li>
                <li>
                  <strong>Market Prices, Split Un-Adjustment &amp; FX</strong>: 10-year weekly closes, benchmark levels (<code>^NDX / ^GSPC / ^DJI</code>), exact stock-split events to reconstruct nominal prices aligned with as-filed SEC share counts, and real FX history for non-USD foreign private issuers.
                </li>
              </ul>
            </div>

            <div>
              <h3 className="font-mono font-bold text-slate-900 dark:text-slate-100 mb-1.5">
                Formulation &amp; Weighting Conventions
              </h3>
              <div className="space-y-2 font-mono bg-slate-50 dark:bg-[#0c1528] p-3.5 rounded-xl border border-terminal-border text-[11px]">
                <div>
                  <strong>Exact YTD-to-TTM Identity:</strong> TTM(Q<sub>k</sub>, FY<sub>y</sub>) = YTD(Q<sub>k</sub>, FY<sub>y</sub>) + Annual(FY<sub>y−1</sub>) − YTD(Q<sub>k</sub>, FY<sub>y−1</sub>)
                </div>
                <div>
                  <strong>Free Cash Flow (FCF):</strong> TTM FCF = TTM Operating Cash Flow (OCF) − TTM CapEx
                </div>
                <div>
                  <strong>NDX &amp; SPX (Cap-Weighted Harmonic):</strong> Multiple(t) = ∑ MarketCap<sub>i</sub>(t) ÷ ∑ Fundamental<sub>i</sub>(t)
                </div>
                <div>
                  <strong>DJI (Official Price-Weighted):</strong> Multiple(t) = ∑ NominalPrice<sub>i</sub>(t) ÷ ∑ PerShareFundamental<sub>i</sub>(t)
                </div>
              </div>
              <p className="mt-2 text-slate-600 dark:text-slate-400">
                <strong>Cash-Flow Basis &amp; Historical Roster Disclosure:</strong> Under default <code>Ex-Financials</code> mode, GAAP financial institutions (banks, broker-dealers, insurers identified directly from SEC XBRL financial reporting concepts) are excluded from PCF and FCF aggregation while remaining included in PE, PS, and PB. Current constituents introduce survivorship bias. Point-in-time uses the last release known at the Eastern close. Date-only filings enter next session. TTM waits for all inputs. No current ETF weight is used for historical ADR calibration. Restated history is retrospective only.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
