'use client';

import React, { useEffect, useState } from 'react';
import { Compass, ShieldAlert, Sparkles, AlertCircle, ArrowUpRight, History } from 'lucide-react';
import { TickerSkewRecord } from '../types/dashboard';
import { RegimeBacktestItem } from '../types/analytics';
import { fetchRegimeBacktest } from '../lib/analyticsApi';
import { useTheme } from './ThemeProvider';
import { useLanguage } from './LanguageProvider';

interface JointMatrixCardProps {
  record: TickerSkewRecord;
  skewLowMax?: number;
  skewHighMin?: number;
  ivLowMax?: number;
  ivHighMin?: number;
}

interface CellMetadata {
  id: string;
  name: string;
  enName: string;
  badge: string;
  badgeEn: string;
  color: string;
  bgLight: string;
  borderActive: string;
  sentiment: string;
  sentimentEn: string;
  tailRisk: string;
  tailRiskEn: string;
  strategy: string;
  strategyEn: string;
}

const MATRIX_CELLS: Record<string, CellMetadata> = {
  // High IV (IV Rank >= 60)
  'high_high': {
    id: 'high_high',
    name: '恐慌挤兑 / 尾部暴跌防御',
    enName: 'Panic & Tail Crash Hedging',
    badge: '极高下行溢价',
    badgeEn: 'Extreme Downside Premium',
    color: 'text-rose-700 dark:text-rose-400',
    bgLight: 'bg-rose-50/80 dark:bg-rose-950/25',
    borderActive: 'border-rose-500 shadow-rose-200/80 dark:shadow-rose-950/60 shadow-md dark:shadow-lg ring-1 ring-rose-400',
    sentiment: '市场面临剧烈波动与不确定性，机构资金正在不计成本抢购虚值看跌期权（OTM Put）进行尾部对冲，避险踩踏特征极其显著。',
    sentimentEn: 'Markets face elevated volatility and uncertainty as institutions aggressively bid up OTM puts for crash protection, exhibiting classic panic hedging flow.',
    tailRisk: '下行不对称性极度畸高，虽然市场对崩盘风险定价充分，但若未发生极端暴跌，高昂的时间价值与偏度溢价将面临快速坍缩（IV Crush）。',
    tailRiskEn: 'Downside asymmetry is heavily stretched. Crash risk is richly priced, meaning failure to realize a sharp selloff exposes outright put buyers to rapid IV & skew crush.',
    strategy: '单腿买入 Put 成本高昂且性价比极低；推荐采用熊市看跌价差（Bear Put Spread）通过卖出更深虚值的 Put 抵消畸高偏度，或关注被过度低估的虚值 Call 做多反弹赔率。',
    strategyEn: 'Outright long puts carry poor risk/reward; prefer Bear Put Spreads to finance expensive skew by selling deeper OTM puts, or consider relatively cheap upside calls for rebound convexity.',
  },
  'high_balanced': {
    id: 'high_balanced',
    name: '事件驱动 / 双向重大分歧',
    enName: 'Binary Event Shock',
    badge: '对称高波动',
    badgeEn: 'Symmetric High Vol',
    color: 'text-amber-700 dark:text-amber-400',
    bgLight: 'bg-amber-50/80 dark:bg-amber-950/25',
    borderActive: 'border-amber-500 shadow-amber-200/80 dark:shadow-amber-950/60 shadow-md dark:shadow-lg ring-1 ring-amber-400',
    sentiment: '标的面临财报发布、监管审批或行业重大重组，多空双方分歧巨大但势均力敌，两端期权均被推升，未出现单边极端偏袒。',
    sentimentEn: 'The underlying faces earnings, regulatory rulings, or major catalysts with balanced two-sided positioning lifting both call and put wings.',
    tailRisk: '平值与虚值期权权利金全面膨胀，属于典型的“双向重大事件定价”，事件一旦尘埃落定将出现对称性波动率断崖收缩。',
    tailRiskEn: 'ATM and wing premia are broadly inflated for a binary move; once the catalyst resolves, symmetric IV crush typically follows swiftly.',
    strategy: '单纯跨式（Straddle）买方要求大幅突破才能盈利；推荐利用时间周期错配构建日历价差（Calendar Spread），或等待事件落地后卖出波动率。',
    strategyEn: 'Long straddles require outsized breakouts to clear breakevens; consider Calendar Spreads to exploit term-structure kinks or selling vol post-event.',
  },
  'high_low': {
    id: 'high_low',
    name: '狂热投机 / Gamma 轧空暴涨',
    enName: 'Gamma Squeeze & Euphoria',
    badge: 'Call 波动率倒挂',
    badgeEn: 'Call Skew Inversion',
    color: 'text-purple-700 dark:text-purple-400',
    bgLight: 'bg-purple-50/80 dark:bg-purple-950/25',
    borderActive: 'border-purple-500 shadow-purple-200/80 dark:shadow-purple-950/60 shadow-md dark:shadow-lg ring-1 ring-purple-400',
    sentiment: '投机资金狂热扫货虚值看涨期权（OTM Call），诱发做市商动态对冲买盘与现货正反馈循环，市场完全抛弃了下行防备。',
    sentimentEn: 'Speculative flow is aggressively sweeping OTM calls, fueling dealer gamma-hedging feedback loops while downside protection is largely ignored.',
    tailRisk: '罕见的 Call Skew 倒挂现象（25Δ Call IV >= 25Δ Put IV）；上行动能虽强，但一旦轧空熄火或动能衰竭，高估的 Call 将遭受剧烈贬值。',
    tailRiskEn: 'Rare call-skew inversion (25Δ Call IV ≥ 25Δ Put IV). Momentum is strong, but inflated call premia collapse rapidly once squeeze momentum stalls.',
    strategy: '严禁盲目追高虚值 Call；适合持股者实施备兑看涨（Covered Call）或卖出 Call Spread 兑现暴利，亦可以极低廉的期权费买入 OTM Put 防范均值回归。',
    strategyEn: 'Avoid chasing rich OTM calls; equity holders can monetize call premia via Covered Calls or Call Spreads, or buy deeply discounted OTM puts against mean reversion.',
  },

  // Neutral IV (30 <= IV Rank < 60)
  'neutral_high': {
    id: 'neutral_high',
    name: '结构性防守 / 下行偏斜警惕',
    enName: 'Skewed Downside Bias',
    badge: '中度防御倾斜',
    badgeEn: 'Defensive Tilt',
    color: 'text-amber-700 dark:text-amber-300',
    bgLight: 'bg-amber-50/60 dark:bg-amber-950/20',
    borderActive: 'border-amber-500 dark:border-amber-400 shadow-amber-200/70 dark:shadow-amber-950/50 shadow-md dark:shadow-lg ring-1 ring-amber-400 dark:ring-amber-300',
    sentiment: '整体波动率处于历史合理中枢，但衍生品市场偏向谨慎，资金在稳步配置下行对冲，对突发下挫保持较高的风险补偿要求。',
    sentimentEn: 'Headline IV is moderate, yet options flow tilts cautious as investors steadily bid for downside protection against drawdowns.',
    tailRisk: '下行风险定价适度走阔，若现货遭遇宏观扰动，高偏度将直接转化为整体 IV 的全面上扬。',
    tailRiskEn: 'Downside risk premia are elevated; any macro spot shock can quickly convert steep skew into broad ATM IV expansion.',
    strategy: '适合构建领口策略（Collar）以卖 Call 补贴买 Put 防守，或利用比率价差（Ratio Put Spread）进行低成本防御。',
    strategyEn: 'Well suited for Collars (selling calls to finance puts) or Ratio Put Spreads to structure cost-efficient downside hedges.',
  },
  'neutral_balanced': {
    id: 'neutral_balanced',
    name: '稳健均衡 / 常态市场基准',
    enName: 'Equilibrium Baseline',
    badge: '定价公允健康',
    badgeEn: 'Fair Pricing',
    color: 'text-sky-700 dark:text-sky-400',
    bgLight: 'bg-sky-50/70 dark:bg-sky-950/20',
    borderActive: 'border-sky-500 dark:border-sky-400 shadow-sky-200/70 dark:shadow-sky-950/50 shadow-md dark:shadow-lg ring-1 ring-sky-400 dark:ring-sky-300',
    sentiment: '多空博弈力量均等，波动率与偏斜度均处于历史合理中位数区间，既无过热投机也无极端恐慌，期权定价整体公允。',
    sentimentEn: 'Balanced two-way positioning with both IV and skew near historical medians — neither euphoric nor stressed, leaving option pricing broadly fair.',
    tailRisk: '尾部不对称性温和，符合经典 Black-Scholes-Merton 波动率微笑模型，没有显著的单向挤压失衡。',
    tailRiskEn: 'Tail asymmetry is mild and consistent with a standard volatility smile, showing no acute one-sided positioning squeeze.',
    strategy: '适合标准垂直价差（Vertical Spread）、铁鹰策略（Iron Condor）或跟随现货基本面趋势进行方向性交易。',
    strategyEn: 'Suitable for standard Vertical Spreads, Iron Condors, or fundamental trend-following directional structures.',
  },
  'neutral_low': {
    id: 'neutral_low',
    name: '温和乐观 / 偏多基调通道',
    enName: 'Mild Bullish Tilt',
    badge: '下行对冲松懈',
    badgeEn: 'Light Hedging',
    color: 'text-teal-700 dark:text-teal-400',
    bgLight: 'bg-teal-50/70 dark:bg-teal-950/20',
    borderActive: 'border-teal-500 dark:border-teal-400 shadow-teal-200/70 dark:shadow-teal-950/50 shadow-md dark:shadow-lg ring-1 ring-teal-400 dark:ring-teal-300',
    sentiment: '资金对下行防守明显松懈，市场沉浸在温和的上升通道中，看涨期权更受多头青睐。',
    sentimentEn: 'Downside hedging demand is relaxed amid a constructive uptrend, with bullish participants favoring upside calls.',
    tailRisk: '下方防护缓冲薄弱，虽然短线大概率维持震荡上行，但一旦出现突发黑天鹅，下行波动率将产生剧烈跳升。',
    tailRiskEn: 'Thin downside hedge cushioning leaves the surface vulnerable to sharp spot-down / vol-up repricing on unexpected shocks.',
    strategy: '适合牛市看涨价差（Bull Call Spread），或卖出虚值看跌期权（Cash-Secured Put）以较低风险获取时间价值收益。',
    strategyEn: 'Favorable for Bull Call Spreads or Cash-Secured Puts to harvest theta while staying aligned with the constructive trend.',
  },

  // Low IV (IV Rank < 30)
  'low_high': {
    id: 'low_high',
    name: '暗流涌动 / 机构潜伏左侧防守',
    enName: 'Silent Tail Hedging & Fragility',
    badge: '尾部对冲黄金窗口',
    badgeEn: 'Prime Tail-Hedge Window',
    color: 'text-cyan-700 dark:text-cyan-400',
    bgLight: 'bg-cyan-50/80 dark:bg-cyan-950/25',
    borderActive: 'border-cyan-500 dark:border-cyan-400 shadow-cyan-200/80 dark:shadow-cyan-950/60 shadow-md dark:shadow-lg ring-1 ring-cyan-400 dark:ring-cyan-300',
    sentiment: '现货表面风平浪静，已实现波动率很低，但“聪明钱”正以低成本悄然囤积虚值 Put，市场隐藏着较强的结构性脆弱性（Fragility）。',
    sentimentEn: 'Spot looks calm with low realized vol, yet institutional money is quietly accumulating OTM puts at low absolute cost — signaling latent fragility.',
    tailRisk: '整体期权费很便宜，但下行斜率极其陡峭；一旦现货出现破位，高 Skew 会瞬间传导并引爆整体 IV 向上脉冲。',
    tailRiskEn: 'Headline option premia are cheap while downside slope is steep; a technical breakdown can trigger rapid vol expansion across the entire surface.',
    strategy: '【宏观尾部对冲黄金窗口】非常适合以低廉绝对成本买入虚值 Put 构筑防线，享受“现货下跌 + IV 暴增 + Skew 放大”的叠加 Gamma 收益。',
    strategyEn: '[Prime Tail-Hedge Window] Attractive absolute cost for owning OTM puts to capture triple convexity from spot drop + IV expansion + skew steepening.',
  },
  'low_balanced': {
    id: 'low_balanced',
    name: '良性低噪 / 蓄势休整阶段',
    enName: 'Quiet Consolidation',
    badge: '波动率筑底',
    badgeEn: 'Vol Base Building',
    color: 'text-blue-700 dark:text-blue-400',
    bgLight: 'bg-blue-50/80 dark:bg-blue-950/25',
    borderActive: 'border-blue-500 dark:border-blue-400 shadow-blue-200/80 dark:shadow-blue-950/60 shadow-md dark:shadow-lg ring-1 ring-blue-400 dark:ring-blue-300',
    sentiment: '标的处于窄幅低波动整理或健康慢牛走势中，市场秩序平稳，情绪理性，投机杂音降至最低。',
    sentimentEn: 'Underlying is consolidating in a low-noise range or steady grind higher with rational sentiment and minimal speculative excess.',
    tailRisk: '尾部风险被压制在低位，期权做空者安全边际虽在，但权利金较为微薄。',
    tailRiskEn: 'Tail pricing is subdued; short-vol carries thin premium compensation relative to eventual regime-break risk.',
    strategy: '买入期权成本低，适合采用买入日历价差（Long Calendar Spread）做多远期波动率，或平价布局长线跨式（Straddle）。',
    strategyEn: 'Low entry cost favors Long Calendar Spreads for forward-vol exposure or cheap long-dated straddles ahead of breakout cycles.',
  },
  'low_low': {
    id: 'low_low',
    name: '极度自满 / 盲目乐观死水区',
    enName: 'Complacency & Compressed Vol',
    badge: '期权绝对洼地',
    badgeEn: 'Deep Vol Discount',
    color: 'text-emerald-700 dark:text-emerald-400',
    bgLight: 'bg-emerald-50/80 dark:bg-emerald-950/25',
    borderActive: 'border-emerald-500 dark:border-emerald-400 shadow-emerald-200/80 dark:shadow-emerald-950/60 shadow-md dark:shadow-lg ring-1 ring-emerald-400 dark:ring-emerald-300',
    sentiment: '市场完全放松了对风险的防备，既无下行对冲需求，也无剧烈波动预期，期权全曲面处于极度压缩（Compressed Volatility）状态。',
    sentimentEn: 'Market complacency is elevated with neither downside hedging nor breakout volatility priced — the entire surface is heavily compressed.',
    tailRisk: '做空期权策略此时面临“赚小钱担大险”的极度不对称风险，缺乏足够的溢价缓冲。',
    tailRiskEn: 'Short-gamma strategies face severely unfavorable skew ("picking up pennies in front of a steamroller") with minimal premium cushion.',
    strategy: '绝不盲目做空期权；适合以白菜价买入宽跨式（Long Strangle）或长期虚值 Put/Call，坐等未来波动率均值回归的爆发收益。',
    strategyEn: 'Avoid naked short vol; consider deeply discounted Long Strangles or longer-dated OTM options positioned for volatility mean reversion.',
  },
};

export const JointMatrixCard: React.FC<JointMatrixCardProps> = ({
  record,
  skewLowMax = 25,
  skewHighMin = 80,
  ivLowMax = 30,
  ivHighMin = 60,
}) => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const ivRank = record.iv_rank;
  const skewScore = record.skew_score;
  const skewLabel = record.skew_score_method === 'cross_sectional_percentile'
    ? t('全池偏度截面百分位', 'Universe Skew Percentile')
    : t('52周看跌偏度排名', '52W Put Skew Rank');
  const isCalculable = ivRank != null && skewScore != null && record.status === 'valid';

  // Determine IV Zone (Y-Axis) using dynamic config thresholds
  let yKey: 'high' | 'neutral' | 'low' = 'low';
  if (ivRank != null) {
    if (ivRank >= ivHighMin) yKey = 'high';
    else if (ivRank >= ivLowMax) yKey = 'neutral';
    else yKey = 'low';
  }

  // Determine Skew Zone (X-Axis) using dynamic config thresholds
  let xKey: 'high' | 'balanced' | 'low' = 'balanced';
  if (skewScore != null) {
    if (skewScore >= skewHighMin) xKey = 'high';
    else if (skewScore > skewLowMax) xKey = 'balanced';
    else xKey = 'low';
  }

  const yHighSvg = 100 - ivHighMin;
  const yLowSvg = 100 - ivLowMax;

  const activeCellKey = `${yKey}_${xKey}`;
  const activeMeta = MATRIX_CELLS[activeCellKey] || MATRIX_CELLS['neutral_balanced'];
  const [backtestCell, setBacktestCell] = useState<RegimeBacktestItem | null>(null);

  useEffect(() => {
    if (!isCalculable) {
      setBacktestCell(null);
      return;
    }
    const controller = new AbortController();
    setBacktestCell(null);
    fetchRegimeBacktest(record.symbol, [5, 10, 20], 0, controller.signal, { asOfDate: record.valuation_date })
      .then((res) => {
        if (!controller.signal.aborted && res.skew_score_method === record.skew_score_method) {
          const found = res.regimes.find((r) => r.regime_key === activeCellKey) || null;
          setBacktestCell(found);
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, [record.symbol, record.valuation_date, record.skew_score_method, activeCellKey, isCalculable]);

  // Normalized coordinates for continuous 2D radar plane (0 to 100)
  const normX = skewScore !== null && skewScore !== undefined ? Math.max(2, Math.min(98, skewScore)) : 50;
  const normY = ivRank !== null && ivRank !== undefined ? Math.max(2, Math.min(98, ivRank)) : 50;
  // SVG Y goes top-to-bottom, so invert Y for Cartesian display (100 at top)
  const svgX = normX;
  const svgY = 100 - normY;

  return (
    <div className="space-y-4 rounded-xl bg-slate-50 dark:bg-[#0b111e] border border-terminal-border p-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800/80 pb-3">
        <div className="flex items-center gap-2">
          <Compass className="w-5 h-5 text-amber-600 dark:text-amber-400" />
          <h3 className="text-base font-bold uppercase tracking-wider text-slate-900 dark:text-white">
            {t('IV 与 Put Skew 联合信号矩阵全景图', 'IV × Put Skew Joint Signal Matrix')}
          </h3>
        </div>
        <div className="text-sm font-mono text-slate-500 dark:text-slate-400">
          {t('坐标定位:', 'Coordinates:')}{' '}
          <span className="text-slate-900 dark:text-white font-bold">{record.symbol}</span> (Skew Rank {skewScore != null ? Math.round(skewScore) : 'N/A'}, IV Rank {ivRank != null ? Math.round(ivRank) : 'N/A'})
        </div>
      </div>

      {!isCalculable ? (
        <div className="p-6 text-center text-slate-500 font-mono text-sm bg-white dark:bg-[#070b14] rounded-lg border border-slate-200 dark:border-slate-800">
          <AlertCircle className="w-5 h-5 mx-auto mb-2 text-slate-400 dark:text-slate-600" />
          {t(
            `该标的当前有效数据不足（状态: ${record.status}），暂无法完成二维信号坐标解算。`,
            `Insufficient valid data for ${record.symbol} (status: ${record.status}) to resolve 2D regime coordinates.`
          )}
        </div>
      ) : (
        <>
          {/* Top Section: 3x3 Visual Matrix Grid + 2D Scatter Coordinate Map */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* 3x3 Panorama Grid (8 cols) */}
            <div className="lg:col-span-8 space-y-2">
              {/* Top Axis Title (Put Skew) */}
              <div className="flex items-center justify-center gap-1.5 text-xs font-mono text-slate-600 dark:text-slate-400 pb-0.5">
                <span>
                  {t('横轴', 'X')} · {skewLabel}
                </span>
                <span className="text-sky-600 dark:text-sky-400 font-bold">&rarr;</span>
              </div>

              {/* 4-column Grid: 1st column is Y-axis (IV Rank), 2nd-4th are X-axis */}
              <div className="grid grid-cols-[80px_1fr_1fr_1fr] sm:grid-cols-[92px_1fr_1fr_1fr] gap-2">
                {/* Corner Cell: Top-Left Axis Label */}
                <div className="flex flex-col items-center justify-center text-center font-mono text-[13px] py-1.5 bg-slate-100 dark:bg-slate-900/50 rounded border border-slate-200 dark:border-slate-800/60">
                  <span className="text-amber-700 dark:text-amber-400/90 font-bold">
                    &uarr; {t('纵轴', 'Y-Axis')}
                  </span>
                  <span className="text-[12px] text-slate-500 mt-0.5">IV Rank</span>
                </div>

                {/* 3 Column Headers (X Axis) */}
                {[
                  { colKey: 'low' as const, label: t('低偏度 / 偏平', 'Low / Flat'), range: `(≤${skewLowMax})` },
                  { colKey: 'balanced' as const, label: t('平衡偏度', 'Balanced'), range: `(${skewLowMax}-${skewHighMin})` },
                  { colKey: 'high' as const, label: t('高偏度', 'High Skew'), range: `(≥${skewHighMin})` },
                ].map((col) => {
                  const isColActive = col.colKey === xKey;
                  return (
                    <div
                      key={col.colKey}
                      className={`text-center font-mono text-xs py-1.5 px-1 rounded border transition-colors flex flex-col justify-center ${
                        isColActive
                          ? 'border-sky-500/70 bg-sky-100/80 dark:bg-sky-950/40 text-sky-800 dark:text-sky-300 font-semibold shadow-sm'
                          : 'border-slate-200 dark:border-slate-800/60 bg-slate-100/70 dark:bg-slate-900/30 text-slate-600 dark:text-slate-400'
                      }`}
                    >
                      <div className="truncate leading-tight">{col.label}</div>
                      <div className="text-[12px] text-slate-500 leading-tight mt-0.5">{col.range}</div>
                    </div>
                  );
                })}

                {/* 3 Matrix Rows */}
                {[
                  {
                    rowKey: 'high' as const,
                    name: t('高波动', 'High IV'),
                    range: `(≥${ivHighMin})`,
                    sub: t('高溢价', 'Rich Vol'),
                    textColor: 'text-rose-700 dark:text-rose-400',
                    borderColor: 'border-rose-200 dark:border-rose-900/60',
                    bgColor: 'bg-rose-50/70 dark:bg-rose-950/20',
                    activeBg: 'bg-rose-100 dark:bg-rose-900/40 border-rose-500/80 shadow-rose-200/70 dark:shadow-rose-950/50',
                  },
                  {
                    rowKey: 'neutral' as const,
                    name: t('中性波动', 'Neutral IV'),
                    range: `(${ivLowMax}-${ivHighMin})`,
                    sub: t('常态基准', 'Baseline'),
                    textColor: 'text-amber-700 dark:text-amber-400',
                    borderColor: 'border-amber-200 dark:border-amber-900/60',
                    bgColor: 'bg-amber-50/70 dark:bg-amber-950/20',
                    activeBg: 'bg-amber-100 dark:bg-amber-900/40 border-amber-500/80 shadow-amber-200/70 dark:shadow-amber-950/50',
                  },
                  {
                    rowKey: 'low' as const,
                    name: t('低波动', 'Low IV'),
                    range: `(<${ivLowMax})`,
                    sub: t('沉寂压缩', 'Compressed'),
                    textColor: 'text-cyan-700 dark:text-cyan-400',
                    borderColor: 'border-cyan-200 dark:border-cyan-900/60',
                    bgColor: 'bg-cyan-50/70 dark:bg-cyan-950/20',
                    activeBg: 'bg-cyan-100 dark:bg-cyan-900/40 border-cyan-500/80 shadow-cyan-200/70 dark:shadow-cyan-950/50',
                  },
                ].map((row) => {
                  const isRowActive = row.rowKey === yKey;
                  return (
                    <React.Fragment key={row.rowKey}>
                      {/* Y-Axis Row Header Label */}
                      <div
                        className={`flex flex-col items-center justify-center text-center font-mono rounded border p-1.5 transition-all min-h-[94px] ${
                          isRowActive
                            ? `${row.activeBg} border shadow-sm dark:shadow-md font-bold ring-1 ring-slate-900/5 dark:ring-white/10`
                            : `${row.bgColor} ${row.borderColor} opacity-80 dark:opacity-75`
                        }`}
                      >
                        <span className={`text-xs font-bold leading-tight ${row.textColor}`}>
                          {row.name}
                        </span>
                        <span className="text-[12px] text-slate-600 dark:text-slate-400 font-mono mt-1 leading-tight">
                          {row.range}
                        </span>
                        <span className="text-[12px] text-slate-500 mt-0.5 leading-tight">
                          {row.sub}
                        </span>
                      </div>

                      {/* 3 Data Cells for this Row */}
                      {['low', 'balanced', 'high'].map((colKey) => {
                        const cellKey = `${row.rowKey}_${colKey}`;
                        const cell = MATRIX_CELLS[cellKey];
                        const isActive = cellKey === activeCellKey;
                        const cellPrimary = isZh ? cell.name.split(' / ')[0] : cell.enName;
                        const cellSub = isZh ? cell.enName : cell.badgeEn;
                        const cellBadge = isZh ? cell.badge : cell.badgeEn;

                        return (
                          <div
                            key={cellKey}
                            className={`p-2 sm:p-2.5 rounded border font-mono transition-all relative overflow-hidden flex flex-col justify-between min-h-[94px] ${
                              cell.bgLight
                            } ${
                              isActive
                                ? `${cell.borderActive} z-10 scale-[1.02]`
                                : 'border-slate-200/90 dark:border-slate-800/70 opacity-75 dark:opacity-60 hover:opacity-100 dark:hover:opacity-90'
                            }`}
                          >
                            {isActive ? (
                              <div className="flex items-start justify-between gap-1">
                                <div className={`text-xs sm:text-sm font-bold leading-tight ${cell.color}`}>
                                  {cellPrimary}
                                </div>
                                <div className="flex items-center gap-1 bg-amber-100 dark:bg-amber-400/20 text-amber-800 dark:text-amber-300 px-1.5 py-0.5 rounded text-[11px] font-bold border border-amber-400/60 dark:border-amber-400/40 shrink-0 leading-none">
                                  <span className="w-1.5 h-1.5 rounded-full bg-amber-500 dark:bg-amber-400 animate-pulse" />
                                  {record.symbol}
                                </div>
                              </div>
                            ) : (
                              <div className={`text-xs sm:text-sm font-bold leading-tight ${cell.color}`}>
                                {cellPrimary}
                              </div>
                            )}
                            <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate mt-1">
                              {cellSub}
                            </div>
                            <div className="text-[11px] font-medium text-slate-600 dark:text-slate-300/80 mt-1.5 border-t border-slate-200/80 dark:border-slate-800/60 pt-1 flex items-center justify-between gap-1">
                              <span className="truncate">{cellBadge}</span>
                              {isActive && (
                                <span className="text-[11px] text-amber-600 dark:text-amber-300 font-bold shrink-0">
                                  {t('★ 定位', '★ HERE')}
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </React.Fragment>
                  );
                })}
              </div>

              {/* Bottom Axis Explanatory Legend */}
              <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-[13px] text-slate-500 font-mono px-1 pt-2 border-t border-slate-200 dark:border-slate-800/50">
                <div className="flex items-center gap-1 whitespace-nowrap">
                  <span className="text-amber-600 dark:text-amber-400/90 font-bold shrink-0">
                    &uarr; {t('纵轴:', 'Y-Axis:')}
                  </span>
                  <span>{t('52周 IV Rank (平值波动率分位数)', '52W IV Rank (ATM IV Percentile)')}</span>
                </div>
                <div className="flex items-center gap-1 whitespace-nowrap">
                  <span className="text-sky-600 dark:text-sky-400/90 font-bold shrink-0">
                    {t('横轴:', 'X-Axis:')}
                  </span>
                  <span>{skewLabel} &rarr;</span>
                </div>
              </div>
            </div>

            {/* 2D Plane Coordinate Mini-Map (4 cols) */}
            <div className="lg:col-span-4 bg-white dark:bg-[#070d18] border border-slate-200 dark:border-slate-800 rounded-lg p-3 flex flex-col justify-between">
              <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 font-mono pb-1.5 border-b border-slate-200 dark:border-slate-800">
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  {t('连续二维坐标投影', 'Continuous 2D Projection')}
                </span>
                <span className="text-sky-600 dark:text-sky-400 font-bold">({normX.toFixed(0)}, {normY.toFixed(0)})</span>
              </div>

              {/* 2D Coordinate SVG Plane */}
              <div className="relative w-full aspect-square my-2.5 bg-slate-50 dark:bg-[#040811] rounded border border-slate-200 dark:border-slate-800/80 overflow-hidden">
                <svg viewBox="0 0 100 100" className="w-full h-full">
                  {/* Quadrant Background Zones */}
                  <rect x="0" y="0" width={skewLowMax} height={yHighSvg} fill={isDark ? 'rgba(168, 85, 247, 0.08)' : 'rgba(168, 85, 247, 0.10)'} />
                  <rect x={skewHighMin} y="0" width={100 - skewHighMin} height={yHighSvg} fill={isDark ? 'rgba(244, 63, 94, 0.10)' : 'rgba(244, 63, 94, 0.12)'} />
                  <rect x={skewHighMin} y={yLowSvg} width={100 - skewHighMin} height={100 - yLowSvg} fill={isDark ? 'rgba(6, 182, 212, 0.10)' : 'rgba(6, 182, 212, 0.12)'} />
                  <rect x="0" y={yLowSvg} width={skewLowMax} height={100 - yLowSvg} fill={isDark ? 'rgba(16, 185, 129, 0.08)' : 'rgba(16, 185, 129, 0.10)'} />

                  {/* Grid Lines */}
                  <line x1={skewLowMax} y1="0" x2={skewLowMax} y2="100" stroke={isDark ? '#1e293b' : '#cbd5e1'} strokeDasharray="2 2" strokeWidth="0.75" />
                  <line x1={skewHighMin} y1="0" x2={skewHighMin} y2="100" stroke={isDark ? '#1e293b' : '#cbd5e1'} strokeDasharray="2 2" strokeWidth="0.75" />
                  <line x1="0" y1={yHighSvg} x2="100" y2={yHighSvg} stroke={isDark ? '#1e293b' : '#cbd5e1'} strokeDasharray="2 2" strokeWidth="0.75" />
                  <line x1="0" y1={yLowSvg} x2="100" y2={yLowSvg} stroke={isDark ? '#1e293b' : '#cbd5e1'} strokeDasharray="2 2" strokeWidth="0.75" />

                  {/* Axis Crosshairs through current point */}
                  <line x1={svgX} y1="0" x2={svgX} y2="100" stroke={isDark ? '#38bdf8' : '#0284c7'} strokeOpacity="0.3" strokeWidth="0.5" />
                  <line x1="0" y1={svgY} x2="100" y2={svgY} stroke={isDark ? '#38bdf8' : '#0284c7'} strokeOpacity="0.3" strokeWidth="0.5" />

                  {/* Active Ticker Point */}
                  <circle cx={svgX} cy={svgY} r="6" fill={isDark ? '#38bdf8' : '#0284c7'} fillOpacity="0.3" className="animate-ping" />
                  <circle cx={svgX} cy={svgY} r="3" fill={isDark ? '#38bdf8' : '#0284c7'} stroke="#ffffff" strokeWidth="0.8" />
                  <text
                    x={svgX > 75 ? svgX - 5 : svgX + 4}
                    y={svgY < 20 ? svgY + 8 : svgY - 4}
                    fill={isDark ? '#ffffff' : '#0f172a'}
                    fontSize="7"
                    fontWeight="bold"
                    textAnchor={svgX > 75 ? 'end' : 'start'}
                    fontFamily="monospace"
                  >
                    {record.symbol}
                  </text>
                </svg>
              </div>

              <div className="text-[13px] font-mono text-slate-500 dark:text-slate-400 text-center leading-snug">
                X: {skewLabel} ({skewScore != null ? Math.round(skewScore) : 'N/A'}) | Y: 52w IV Rank ({ivRank != null ? Math.round(ivRank) : 'N/A'})
              </div>
            </div>
          </div>

          {/* Bottom Section: Active Signal Quantitative Diagnosis Panel */}
          <div className="rounded-lg bg-white dark:bg-[#070c17] border border-terminal-border p-5 space-y-4">
            {/* Title & Badge */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className={`w-3 h-3 rounded-full ${
                  yKey === 'high' ? 'bg-rose-500 shadow-sm shadow-rose-500/50' : yKey === 'neutral' ? 'bg-amber-500 dark:bg-amber-400 shadow-sm shadow-amber-500/40' : 'bg-cyan-500 dark:bg-cyan-400 shadow-sm shadow-cyan-500/40'
                }`} />
                <span className="text-slate-900 dark:text-white font-bold text-sm">
                  {t(`${record.symbol} 当前信号状态:`, `${record.symbol} Active Regime:`)}
                </span>
                <span className={`px-2.5 py-1 text-sm font-bold rounded ${activeMeta.color} bg-slate-100 dark:bg-slate-900 border border-slate-300 dark:border-slate-700`}>
                  {isZh ? activeMeta.name : activeMeta.enName}
                </span>
              </div>
              <span className="text-[13px] text-slate-500 dark:text-slate-400 font-mono">
                {isZh ? activeMeta.enName : activeMeta.badgeEn}
              </span>
            </div>

            {/* Structured Insights Grid */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5 leading-relaxed">
              {/* Item 1: Sentiment & Flow */}
              <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0b1222] border border-slate-200 dark:border-slate-800/80 space-y-2">
                <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300 font-semibold text-sm">
                  <Sparkles className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0" />
                  {t('微观结构与资金情绪', 'Microstructure & Flow')}
                </div>
                <p className="text-slate-700 dark:text-slate-300 text-sm leading-7">
                  {isZh ? activeMeta.sentiment : activeMeta.sentimentEn}
                </p>
              </div>

              {/* Item 2: Tail Risk */}
              <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0b1222] border border-slate-200 dark:border-slate-800/80 space-y-2">
                <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300 font-semibold text-sm">
                  <ShieldAlert className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" />
                  {t('尾部风险与定价不对称', 'Tail Risk & Asymmetry')}
                </div>
                <p className="text-slate-700 dark:text-slate-300 text-sm leading-7">
                  {isZh ? activeMeta.tailRisk : activeMeta.tailRiskEn}
                </p>
              </div>

              {/* Item 3: Strategies */}
              <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0b1222] border border-slate-200 dark:border-slate-800/80 space-y-2">
                <div className="flex items-center gap-1.5 text-slate-700 dark:text-slate-300 font-semibold text-sm">
                  <ArrowUpRight className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                  {t('期权结构建议与策略启示', 'Options Strategy Implications')}
                </div>
                <p className="text-slate-700 dark:text-slate-300 text-sm leading-7">
                  {isZh ? activeMeta.strategy : activeMeta.strategyEn}
                </p>
              </div>
            </div>

            {/* Empirical Forward-Return Backtest Strip for Active Regime */}
            {backtestCell && (
              <div className="pt-3 border-t border-slate-200 dark:border-slate-800/80 space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
                  <span className="flex items-center gap-1.5 font-bold text-slate-700 dark:text-slate-300 uppercase">
                    <History className="w-3.5 h-3.5 text-sky-500" />
                    {t(
                      `${record.symbol} 历史同象限实证统计 (${activeMeta.name.split(' / ')[0]})`,
                      `${record.symbol} Empirical Regime Backtest (${activeMeta.enName})`
                    )}
                  </span>
                  <span className="text-[11px] text-slate-500">
                    {t('截至估值日 · 下一交易日 EOD 入场 · 缺价窗口剔除', 'Through valuation date · next-session EOD entry · complete windows')}
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 font-mono text-xs">
                  {(['5d', '10d', '20d'] as const).map((hKey) => {
                    const st = backtestCell.horizons?.[hKey];
                    return (
                      <div
                        key={hKey}
                        className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#0b1222] border border-slate-200 dark:border-slate-800/80"
                      >
                        <div className="flex items-center justify-between text-[11px] text-slate-500 mb-1">
                          <span className="font-bold uppercase text-sky-700 dark:text-sky-400">
                            {t(`+${hKey.toUpperCase()} 交易日`, `+${hKey.toUpperCase()} Horizon`)}
                          </span>
                          <span>n={st?.samples ?? 0}</span>
                        </div>
                        {st && st.samples > 0 ? (
                          <div className="space-y-0.5 text-[11px]">
                            <div className="flex justify-between">
                              <span className="text-slate-500">{t('均回报:', 'Avg Spot Ret:')}</span>
                              <span
                                className={`font-bold ${
                                  (st.avg_return_pct ?? 0) >= 0
                                    ? 'text-emerald-600 dark:text-emerald-400'
                                    : 'text-rose-600 dark:text-rose-400'
                                }`}
                              >
                                {(st.avg_return_pct ?? 0) >= 0 ? '+' : ''}
                                {st.avg_return_pct?.toFixed(2)}% ({t('胜率', 'Win')} {st.win_rate_pct?.toFixed(0)}%)
                              </span>
                            </div>
                            <div className="flex justify-between">
                              <span className="text-slate-500">{t('IV 变动 / 最大回撤:', 'Avg IV / MDD:')}</span>
                              <span className="text-slate-700 dark:text-slate-300">
                                {st.avg_iv_change_vol != null
                                  ? `${st.avg_iv_change_vol >= 0 ? '+' : ''}${st.avg_iv_change_vol.toFixed(1)}v`
                                  : 'N/A'}{' '}
                                / {st.avg_max_drawdown_pct != null ? `${st.avg_max_drawdown_pct.toFixed(1)}%` : 'N/A'}
                              </span>
                            </div>
                          </div>
                        ) : (
                          <div className="text-[11px] text-slate-400 dark:text-slate-600">
                            {t('N/A (该象限暂无历史样本)', 'N/A (No prior samples in this zone)')}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
