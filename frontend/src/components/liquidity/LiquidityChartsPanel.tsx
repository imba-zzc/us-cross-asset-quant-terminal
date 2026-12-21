'use client';

import React, { useState } from 'react';
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, BarChart2, Layers, ShieldAlert, TrendingUp } from 'lucide-react';
import { LiquidityStructuralSnapshots } from '../../types/liquidity';
import { useTheme } from '../ThemeProvider';
import { useLanguage } from '../LanguageProvider';

interface LiquidityChartsPanelProps {
  structural: LiquidityStructuralSnapshots;
}

type ChartTab = 'net_liquidity' | 'money_market_rde' | 'treasury_depth' | 'ofr_fsi' | 'yield_curve';

const TABS: {
  id: ChartTab;
  labelZh: string;
  labelEn: string;
  subZh: string;
  subEn: string;
  icon: React.ReactNode;
}[] = [
  {
    id: 'net_liquidity',
    labelZh: '美联储净流动性拆解',
    labelEn: 'Fed Net Liquidity Breakdown',
    subZh: 'WALCL / TGA / ON RRP / 准备金',
    subEn: 'WALCL / TGA / ON RRP / Reserves',
    icon: <Layers className="w-3.5 h-3.5" />,
  },
  {
    id: 'money_market_rde',
    labelZh: '货币市场管道与 RDE 弹性',
    labelEn: 'Money Market & RDE',
    subZh: 'SOFR-IORB / EFFR-IORB / SRF / RDE',
    subEn: 'SOFR-IORB / EFFR-IORB / SRF / RDE',
    icon: <Activity className="w-3.5 h-3.5" />,
  },
  {
    id: 'treasury_depth',
    labelZh: '美债市场深度与利率波动',
    labelEn: 'Treasury Depth & Rate Vol',
    subZh: '拟合噪声 RMSE / MOVE / 结算失败',
    subEn: 'Curve Noise RMSE / MOVE / Fails',
    icon: <BarChart2 className="w-3.5 h-3.5" />,
  },
  {
    id: 'ofr_fsi',
    labelZh: 'OFR FSI 五维压力拆解',
    labelEn: 'OFR FSI 5-Factor Stress',
    subZh: '信用 / 股市 / 避险 / 融资 / 波动',
    subEn: 'Credit / Equity / Safe Assets / Funding / Vol',
    icon: <ShieldAlert className="w-3.5 h-3.5" />,
  },
  {
    id: 'yield_curve',
    labelZh: '美债曲线形态与实际利率',
    labelEn: 'Yield Curve & Real Rates',
    subZh: '3M-30Y 曲线演变 / TIPS / 通胀预期 / SOFR 尾部',
    subEn: '3M-30Y Curve / TIPS / Breakeven / SOFR Tail',
    icon: <TrendingUp className="w-3.5 h-3.5" />,
  },
];

export const LiquidityChartsPanel: React.FC<LiquidityChartsPanelProps> = ({ structural }) => {
  const [activeTab, setActiveTab] = useState<ChartTab>('net_liquidity');
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const gridStroke = isDark ? '#1e293b' : '#e2e8f0';
  const axisStroke = isDark ? '#64748b' : '#475569';
  const tooltipStyle = {
    backgroundColor: isDark ? '#091122' : '#ffffff',
    borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
    borderRadius: '10px',
    fontSize: '12px',
    fontFamily: 'monospace',
  };

  return (
    <section className="terminal-panel rounded-2xl p-5 mb-8">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-4">
        <div>
          <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
            {t('流动性传导链路结构图谱', 'Structural Liquidity Analytics')}
          </h2>
          <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-0.5">
            {t(
              '覆盖央行资产负债表 → 准备金弹性与回购管道 → 美债市场深度与波动 → 全球五维系统压力',
              'Fed Balance Sheet → Reserve Elasticity & Repo Plumbing → Treasury Depth & Vol → Global 5-Factor Systemic Stress'
            )}
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {TABS.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-mono transition-all flex items-center gap-1.5 border ${
                  active
                    ? 'bg-sky-600 text-white border-sky-500 font-bold shadow-md shadow-sky-600/25'
                    : 'bg-terminal-surface border-terminal-border text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {tab.icon}
                <span>{isZh ? tab.labelZh : tab.labelEn}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab 1: Fed Net Liquidity & Reserves Decomposition */}
      {activeTab === 'net_liquidity' && (
        <div>
          <div className="text-xs text-slate-600 dark:text-slate-400 mb-3 bg-slate-50 dark:bg-[#081020] rounded-lg px-3 py-2 border border-slate-200 dark:border-slate-800/80">
            <strong className="text-sky-700 dark:text-sky-400">{t('传导解读：', 'Transmission Note: ')}</strong>
            {t(
              '美联储净流动性 = 总资产 (WALCL) − 财政部一般账户 (TGA) − 隔夜逆回购 (ON RRP)。左轴展示净流动性与银行准备金（$T），右轴展示 TGA 与 ON RRP（$B）。当 ON RRP 贴近 $0B 后，TGA 的每次拉升（财政抽水）几乎 1:1 消耗银行准备金。',
              'Fed Net Liquidity = Total Assets (WALCL) − Treasury General Account (TGA) − Overnight Reverse Repo (ON RRP). Left axis plots Net Liquidity & Bank Reserves ($T); right axis plots TGA & ON RRP ($B). Once ON RRP nears $0B, TGA rebuilds drain bank reserves almost 1:1.'
            )}
          </div>
          {structural.net_liquidity_series.length < 2 ? (
            <div className="h-[340px] flex items-center justify-center font-mono text-xs text-slate-500">
              {t('暂无净流动性历史数据，请先同步实时数据。', 'No Fed Net Liquidity history available. Please sync official data first.')}
            </div>
          ) : (
            <div className="h-[360px]">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={structural.net_liquidity_series} margin={{ top: 10, right: 16, bottom: 5, left: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                  <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={36} />
                  <YAxis
                    yAxisId="left"
                    stroke={axisStroke}
                    tick={{ fontSize: 11 }}
                    domain={['auto', 'auto']}
                    tickFormatter={(v) => `$${Number(v).toFixed(1)}T`}
                  />
                  <YAxis
                    yAxisId="right"
                    orientation="right"
                    stroke={axisStroke}
                    tick={{ fontSize: 11 }}
                    domain={['auto', 'auto']}
                    tickFormatter={(v) => `$${Math.round(Number(v))}B`}
                  />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: '12px', fontFamily: 'monospace' }} />
                  <ReferenceLine
                    yAxisId="left"
                    y={3.0}
                    stroke="#f59e0b"
                    strokeDasharray="4 4"
                    label={{
                      value: t('准备金 $3.0T LCLoR参考', 'Reserves $3.0T LCLoR Ref'),
                      fill: '#f59e0b',
                      fontSize: 10,
                      position: 'insideBottomLeft',
                    }}
                  />
                  <Area
                    yAxisId="right"
                    type="monotone"
                    dataKey="tga_b"
                    name={t('TGA 余额 ($B, 右轴)', 'TGA Balance ($B, Right)')}
                    stroke="#f59e0b"
                    fill="#f59e0b"
                    fillOpacity={0.14}
                    strokeWidth={1.6}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Area
                    yAxisId="right"
                    type="monotone"
                    dataKey="rrp_b"
                    name={t('ON RRP ($B, 右轴)', 'ON RRP ($B, Right)')}
                    stroke="#a855f7"
                    fill="#a855f7"
                    fillOpacity={0.14}
                    strokeWidth={1.6}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    yAxisId="left"
                    type="monotone"
                    dataKey="net_liquidity_t"
                    name={t('美联储净流动性 ($T, 左轴)', 'Fed Net Liquidity ($T, Left)')}
                    stroke="#38bdf8"
                    strokeWidth={2.5}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    yAxisId="left"
                    type="monotone"
                    dataKey="bank_reserves_t"
                    name={t('银行准备金余额 ($T, 左轴)', 'Bank Reserves ($T, Left)')}
                    stroke="#34d399"
                    strokeWidth={2.2}
                    dot={false}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Money Market Plumbing + NY Fed RDE Credible Band */}
      {activeTab === 'money_market_rde' && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
          {/* Left: SOFR-IORB, EFFR-IORB & SRF Usage */}
          <div>
            <div className="text-xs font-mono font-bold text-slate-800 dark:text-slate-200 mb-2">
              {t(
                '1) 隔夜利率利差 (SOFR−IORB / EFFR−IORB, bps) & SRF 使用量 ($B)',
                '1) Overnight Spreads (SOFR−IORB / EFFR−IORB, bps) & SRF Usage ($B)'
              )}
            </div>
            {structural.money_market_series.length < 2 ? (
              <div className="h-[320px] flex items-center justify-center font-mono text-xs text-slate-500">
                {t('暂无货币市场序列数据', 'No money market series available')}
              </div>
            ) : (
              <div className="h-[330px]">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={structural.money_market_series} margin={{ top: 10, right: 12, bottom: 5, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={36} />
                    <YAxis
                      yAxisId="left"
                      stroke={axisStroke}
                      tick={{ fontSize: 11 }}
                      tickFormatter={(v) => `${v}bp`}
                    />
                    <YAxis
                      yAxisId="right"
                      orientation="right"
                      stroke={axisStroke}
                      tick={{ fontSize: 11 }}
                      tickFormatter={(v) => `$${v}B`}
                    />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                    <ReferenceLine yAxisId="left" y={0} stroke="#f59e0b" strokeDasharray="4 4" />
                    <Bar
                      yAxisId="right"
                      dataKey="srf_usage"
                      name={t('SRF 使用量 ($B, 右轴)', 'SRF Usage ($B, Right)')}
                      fill="#fb7185"
                      fillOpacity={0.65}
                      isAnimationActive={false}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="sofr_iorb"
                      name="SOFR − IORB (bps)"
                      stroke="#38bdf8"
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                      isAnimationActive={false}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="effr_iorb"
                      name="EFFR − IORB (bps)"
                      stroke="#34d399"
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                      isAnimationActive={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Right: NY Fed Reserve Demand Elasticity (RDE) with 68% & 95% bands */}
          <div>
            <div className="text-xs font-mono font-bold text-slate-800 dark:text-slate-200 mb-2">
              {t(
                '2) 纽约联储准备金需求弹性 RDE (中位数 + 68% / 95% 置信区间)',
                '2) NY Fed Reserve Demand Elasticity (RDE Median + 68% / 95% Bands)'
              )}
            </div>
            {structural.rde_band_series.length < 2 ? (
              <div className="h-[320px] flex items-center justify-center font-mono text-xs text-slate-500">
                {t('暂无 NY Fed RDE 序列数据', 'No NY Fed RDE series available')}
              </div>
            ) : (
              <div className="h-[330px]">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={structural.rde_band_series} margin={{ top: 10, right: 12, bottom: 5, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                    <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={30} />
                    <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                    <ReferenceLine y={0} stroke="#94a3b8" strokeDasharray="3 3" />
                    <ReferenceLine
                      y={-0.25}
                      stroke="#f59e0b"
                      strokeDasharray="4 4"
                      label={{
                        value: t('趋紧关注 (-0.25)', 'Tightening Watch (-0.25)'),
                        fill: '#f59e0b',
                        fontSize: 10,
                        position: 'insideBottomLeft',
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="p975"
                      name={t('97.5% 上界', '97.5% Upper')}
                      stroke="#64748b"
                      strokeDasharray="3 3"
                      strokeWidth={1}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="p025"
                      name={t('2.5% 下界', '2.5% Lower')}
                      stroke="#64748b"
                      strokeDasharray="3 3"
                      strokeWidth={1}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="p84"
                      name={t('84% (68%上界)', '84% (68% Upper)')}
                      stroke="#38bdf8"
                      strokeOpacity={0.55}
                      strokeWidth={1.3}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="p16"
                      name={t('16% (68%下界)', '16% (68% Lower)')}
                      stroke="#38bdf8"
                      strokeOpacity={0.55}
                      strokeWidth={1.3}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="p50"
                      name={t('RDE 主估计 (50th)', 'RDE Median (50th)')}
                      stroke="#fbbf24"
                      strokeWidth={2.6}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 3: Treasury Market Depth Proxy (Curve Noise) vs MOVE vs Primary Dealer Fails */}
      {activeTab === 'treasury_depth' && (
        <div>
          <div className="text-xs text-slate-600 dark:text-slate-400 mb-3 bg-slate-50 dark:bg-[#081020] rounded-lg px-3 py-2 border border-slate-200 dark:border-slate-800/80">
            <strong className="text-sky-700 dark:text-sky-400">{t('传导解读：', 'Transmission Note: ')}</strong>
            {t(
              'MOVE 指数（右轴）衡量美债隐含利率波动，曲线拟合噪声 RMSE（左轴，基于美联储 Svensson 曲线与 CMT 偏离，类似 Bloomberg GVLQ 口径）衡量做市套利摩擦与美债市场深度，二者同步飙升并伴随一级交易商结算失败量放大，意味着美债流动性出现显著恶化。',
              'The MOVE Index (right axis) tracks implied Treasury rate volatility, while Yield Curve Fitting Noise RMSE (left axis, Fed Svensson curve vs. CMT deviations, analogous to Bloomberg GVLQ) proxies dealer arbitrage friction and market depth. Simultaneous spikes alongside elevated Primary Dealer delivery fails signal acute Treasury market illiquidity.'
            )}
          </div>
          {structural.treasury_depth_series.length < 2 ? (
            <div className="h-[340px] flex items-center justify-center font-mono text-xs text-slate-500">
              {t('暂无美债市场深度与 MOVE 历史数据', 'No Treasury depth or MOVE history available')}
            </div>
          ) : (
            <div className="h-[360px]">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={structural.treasury_depth_series} margin={{ top: 10, right: 16, bottom: 5, left: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                  <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={36} />
                  <YAxis
                    yAxisId="left"
                    stroke={axisStroke}
                    tick={{ fontSize: 11 }}
                    domain={['auto', 'auto']}
                    tickFormatter={(v) => `${Number(v).toFixed(1)}bp`}
                  />
                  <YAxis
                    yAxisId="right"
                    orientation="right"
                    stroke={axisStroke}
                    tick={{ fontSize: 11 }}
                    domain={['auto', 'auto']}
                  />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: '12px', fontFamily: 'monospace' }} />
                  <ReferenceLine
                    yAxisId="left"
                    y={4.8}
                    stroke="#f59e0b"
                    strokeDasharray="4 4"
                    label={{
                      value: t('深度趋浅线 (4.8bp)', 'Thinning Depth (4.8bp)'),
                      fill: '#f59e0b',
                      fontSize: 10,
                      position: 'insideTopLeft',
                    }}
                  />
                  <Area
                    yAxisId="right"
                    type="monotone"
                    dataKey="treasury_fails_b"
                    name={t('美债结算失败 ($B, 右轴)', 'Treasury Fails ($B, Right)')}
                    stroke="#a855f7"
                    fill="#a855f7"
                    fillOpacity={0.14}
                    strokeWidth={1.5}
                    dot={false}
                    connectNulls
                    isAnimationActive={false}
                  />
                  <Line
                    yAxisId="left"
                    type="monotone"
                    dataKey="curve_noise_bps"
                    name={t('美债曲线拟合噪声 RMSE (bps, 左轴)', 'Curve Noise RMSE (bps, Left)')}
                    stroke="#38bdf8"
                    strokeWidth={2.4}
                    dot={false}
                    connectNulls
                    isAnimationActive={false}
                  />
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="move_index"
                    name={t('MOVE 指数 (右轴)', 'MOVE Index (Right)')}
                    stroke="#fb7185"
                    strokeWidth={2.1}
                    dot={false}
                    connectNulls
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}

      {/* Tab 4: OFR FSI 5-Factor Decomposition */}
      {activeTab === 'ofr_fsi' && (
        <div>
          <div className="text-xs text-slate-600 dark:text-slate-400 mb-3 bg-slate-50 dark:bg-[#081020] rounded-lg px-3 py-2 border border-slate-200 dark:border-slate-800/80">
            <strong className="text-sky-700 dark:text-sky-400">{t('传导解读：', 'Transmission Note: ')}</strong>
            {t(
              'OFR FSI 等于“信用 + 股市估值 + 避险资产 + 融资管道 + 波动率”五大分项的加总（0 = 历史平均压力）。通过分项拆解可精准辨别压力源自信用利差、权益估值、国债避险还是货币市场融资。',
              'OFR FSI is the exact sum of five sub-indices: Credit, Equity Valuation, Safe Assets, Funding, and Volatility (0 = historical average stress). Factor attribution isolates whether stress stems from credit spreads, equity drawdowns, flight-to-safety, or funding plumbing.'
            )}
          </div>
          {structural.ofr_components_series.length < 2 ? (
            <div className="h-[340px] flex items-center justify-center font-mono text-xs text-slate-500">
              {t('暂无 OFR FSI 分项历史数据', 'No OFR FSI component history available')}
            </div>
          ) : (
            <div className="h-[360px]">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={structural.ofr_components_series} margin={{ top: 10, right: 16, bottom: 5, left: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                  <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 11 }} minTickGap={36} />
                  <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} tickFormatter={(v) => `${v}σ`} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: '12px', fontFamily: 'monospace' }} />
                  <ReferenceLine
                    y={0}
                    stroke="#f59e0b"
                    strokeDasharray="4 4"
                    label={{ value: t('历史均值 0σ', 'Hist Avg 0σ'), fill: '#f59e0b', fontSize: 10 }}
                  />
                  <Line type="monotone" dataKey="credit" name={t('信用 (Credit)', 'Credit')} stroke="#fb7185" strokeWidth={1.6} dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="funding" name={t('融资 (Funding)', 'Funding')} stroke="#fbbf24" strokeWidth={1.6} dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="volatility" name={t('波动率 (Volatility)', 'Volatility')} stroke="#a855f7" strokeWidth={1.6} dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="safe_assets" name={t('避险资产 (Safe Assets)', 'Safe Assets')} stroke="#34d399" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="equity_valuation" name={t('股市估值 (Equity)', 'Equity Valuation')} stroke="#60a5fa" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  <Line type="monotone" dataKey="ofr_fsi" name={t('OFR FSI 综合指数', 'OFR FSI Composite')} stroke={isDark ? '#f8fafc' : '#0f172a'} strokeWidth={2.8} dot={false} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}

      {/* Tab 5: US Treasury Yield Curve Evolution & Real Rates / SOFR Tail Dispersion */}
      {activeTab === 'yield_curve' && (
        <div className="space-y-4">
          <div className="text-xs text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-[#081020] rounded-lg px-3 py-2 border border-slate-200 dark:border-slate-800/80">
            <strong className="text-sky-700 dark:text-sky-400">{t('曲线与折现率解读：', 'Curve & Discount-Rate Note: ')}</strong>
            {t(
              '左图对比美债 3M–30Y 收益率曲线相对 1M / 3M / 1Y 前的平移与陡峭化；右图拆解 10Y 实际利率 (DFII10)、10Y 通胀预期 (T10YIE) 与 NY Fed SOFR 99%−1% 尾部分散度（回购边缘挤兑先行指标）。',
              'Left panel compares the 3M–30Y U.S. Treasury curve vs 1M, 3M, and 1Y ago; right panel decomposes 10Y TIPS Real Yield (DFII10), 10Y Breakeven Inflation (T10YIE), and NY Fed SOFR 99th−1st Tail Dispersion.'
            )}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="p-3 rounded-xl bg-slate-50/70 dark:bg-[#081020] border border-slate-200 dark:border-slate-800/80">
              <div className="text-xs font-mono font-bold text-slate-800 dark:text-slate-200 mb-2">
                {t('美债收益率曲线演变 (3M–30Y)', 'US Treasury Yield Curve Evolution (3M–30Y)')}
              </div>
              {(!structural.yield_curve_snapshots || structural.yield_curve_snapshots.length < 2) ? (
                <div className="h-[300px] flex items-center justify-center font-mono text-xs text-slate-500">
                  {t('暂无收益率曲线快照，请同步实时数据。', 'No yield curve snapshot yet — sync live data.')}
                </div>
              ) : (
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={structural.yield_curve_snapshots} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                      <XAxis dataKey="tenor" stroke={axisStroke} tick={{ fontSize: 11 }} />
                      <YAxis stroke={axisStroke} tick={{ fontSize: 11 }} domain={['auto', 'auto']} tickFormatter={(v) => `${Number(v).toFixed(1)}%`} />
                      <Tooltip contentStyle={tooltipStyle} />
                      <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                      <Line type="monotone" dataKey="latest" name={t('最新曲线', 'Latest')} stroke="#38bdf8" strokeWidth={2.6} dot={{ r: 3.5 }} isAnimationActive={false} />
                      <Line type="monotone" dataKey="ago_1m" name={t('1个月前', '1M Ago')} stroke="#a855f7" strokeWidth={1.8} strokeDasharray="4 3" dot={{ r: 2.5 }} isAnimationActive={false} />
                      <Line type="monotone" dataKey="ago_3m" name={t('3个月前', '3M Ago')} stroke="#f59e0b" strokeWidth={1.6} strokeDasharray="3 3" dot={false} isAnimationActive={false} />
                      <Line type="monotone" dataKey="ago_1y" name={t('1年前', '1Y Ago')} stroke="#64748b" strokeWidth={1.4} strokeDasharray="2 3" dot={false} isAnimationActive={false} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="p-3 rounded-xl bg-slate-50/70 dark:bg-[#081020] border border-slate-200 dark:border-slate-800/80">
              <div className="text-xs font-mono font-bold text-slate-800 dark:text-slate-200 mb-2">
                {t('10Y 实际利率 / 通胀预期 & SOFR 尾部离散度', '10Y Real Yield / Breakeven & SOFR Tail Dispersion')}
              </div>
              {(!structural.real_rates_series || structural.real_rates_series.length < 2) ? (
                <div className="h-[300px] flex items-center justify-center font-mono text-xs text-slate-500">
                  {t('暂无实际利率与 SOFR 尾部序列，请点击【同步实时数据】更新。', 'No real-yield / SOFR dispersion series yet — click Sync Live Data.')}
                </div>
              ) : (
                <div className="h-[300px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={structural.real_rates_series} margin={{ top: 8, right: 12, bottom: 4, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                      <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 10 }} minTickGap={30} />
                      <YAxis yAxisId="left" stroke={axisStroke} tick={{ fontSize: 10 }} domain={['auto', 'auto']} tickFormatter={(v) => `${Number(v).toFixed(1)}%`} />
                      <YAxis yAxisId="right" orientation="right" stroke={axisStroke} tick={{ fontSize: 10 }} tickFormatter={(v) => `${v}bp`} />
                      <Tooltip contentStyle={tooltipStyle} />
                      <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                      <Bar yAxisId="right" dataKey="sofr_dispersion_bps" name={t('SOFR 99-1% 离散度 (bp, 右)', 'SOFR 99-1 Disp (bp, R)')} fill="#f43f5e" fillOpacity={0.35} isAnimationActive={false} />
                      <Line yAxisId="left" type="monotone" dataKey="real_yield_10y" name={t('10Y 实际利率 (%, 左)', '10Y Real Yield (%, L)')} stroke="#38bdf8" strokeWidth={2.2} dot={false} connectNulls isAnimationActive={false} />
                      <Line yAxisId="left" type="monotone" dataKey="breakeven_10y" name={t('10Y 通胀预期 (%, 左)', '10Y Breakeven (%, L)')} stroke="#f59e0b" strokeWidth={1.8} dot={false} connectNulls isAnimationActive={false} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
};
