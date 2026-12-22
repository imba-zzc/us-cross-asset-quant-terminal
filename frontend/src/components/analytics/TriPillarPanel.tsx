'use client';

import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Area,
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
} from 'recharts';
import { Compass, Activity, Droplets, ShieldCheck, BarChart3 } from 'lucide-react';
import { TriPillarResponse } from '../../types/analytics';
import { fetchTriPillarOverview } from '../../lib/analyticsApi';
import { useTheme } from '../ThemeProvider';
import { useMarketRefresh } from '../MarketRefreshProvider';
import { useLanguage } from '../LanguageProvider';

export const TriPillarPanel: React.FC = () => {
  const { theme } = useTheme();
  const { isZh, t } = useLanguage();
  const isDark = theme === 'dark';

  const [lookback, setLookback] = useState(365);
  const [data, setData] = useState<TriPillarResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const { options, cds, liquidity } = useMarketRefresh();
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    fetchTriPillarOverview(lookback, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) setData(res);
      })
      .catch(() => { if (!controller.signal.aborted) setData(null); })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [lookback, options.revision, cds.revision, liquidity.revision]);

  const gridStroke = isDark ? '#1e293b' : '#e2e8f0';
  const axisStroke = isDark ? '#64748b' : '#475569';
  const tooltipStyle = {
    backgroundColor: isDark ? '#091122' : '#ffffff',
    borderColor: isDark ? '#1e3a5f' : '#cbd5e1',
    borderRadius: '8px',
    fontSize: '11px',
    fontFamily: 'monospace',
  };

  const clockColors: Record<string, string> = {
    risk_on_abundant: 'border-emerald-400/60 bg-emerald-50/70 dark:bg-emerald-950/30 text-emerald-800 dark:text-emerald-200',
    systemic_stress: 'border-rose-400/70 bg-rose-50/80 dark:bg-rose-950/35 text-rose-800 dark:text-rose-200',
    ...Object.fromEntries(['liquidity_leading_warning','partial_stress','divergent_transition'].map(key =>
      [key, 'border-rose-400/60 bg-rose-950/10 text-rose-600 dark:text-rose-300'])),
    partial: 'border-amber-400/60 text-amber-600 dark:text-amber-300',
    insufficient_data: 'border-amber-400/60 text-amber-600 dark:text-amber-300',
    unavailable: 'border-terminal-border bg-slate-50 dark:bg-[#0d1424] text-slate-600 dark:text-slate-400',
  };

  if (loading) {
    return (
      <div className="py-20 text-center font-mono text-xs text-slate-500">
        {t('正在对齐宏观流动性 × 期权波动率 × 5Y CDS 三支柱时间序列...', 'Aligning Macro Liquidity × Options Vol × 5Y CDS time-series...')}
      </div>
    );
  }

  if (!data) {
    return (
      <div className="py-16 text-center font-mono text-xs text-slate-500">
        {t('无法加载三支柱跨资产分析数据。', 'Unable to load tri-pillar synthesis.')}
      </div>
    );
  }

  const states = {
    stressed: [t('承压','Stressed'),'text-rose-500'], normal: [t('正常','Normal'),'text-emerald-500'],
    unavailable: [t('缺少观测','Unavailable'),'text-slate-500'], stale: [t('已过期','Stale'),'text-amber-500'],
    insufficient_data: [t('数据不足','Insufficient data'),'text-amber-500'],
  };
  const metrics: Record<string,string> = {
    high_skew_pct: t('历史高偏度 %','High skew %'), high_iv_pct: t('历史高 IV %','High IV %'),
    big_tech_cds_median_bps: t('科技 CDS bp','Tech CDS bp'), cdx_ig_bps:'CDX IG bp',
    liquidity_stress: t('综合压力','Stress score')
  };
  const clock = data.regime_clock;
  const snap = data.snapshot;

  return (
    <div className="space-y-5 font-mono">
      {/* Macro Regime Clock Banner */}
      <section className={`rounded-xl border p-5 ${clockColors[clock.regime] || clockColors.unavailable}`}>
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="text-[11px] uppercase tracking-widest opacity-80 flex items-center gap-1.5 font-bold">
              <Compass className="w-4 h-4" />
              {t('三支柱跨资产宏观状态机 (3-Pillar Macro Regime Clock)', '3-Pillar Macro Regime Clock')}
            </div>
            <h2 className="text-lg font-bold">{isZh ? clock.label_zh : clock.label_en}</h2>
            <p className="text-xs opacity-90">{isZh ? clock.summary_zh : clock.summary_en}</p>
          </div>
          <div className="flex items-center p-0.5 rounded bg-white/70 dark:bg-slate-950/80 border border-terminal-border text-xs shrink-0">
            {[
              { label: '3M', days: 90 },
              { label: '6M', days: 180 },
              { label: '1Y', days: 365 },
              { label: t('全部', 'ALL'), days: 0 },
            ].map((opt) => (
              <button
                key={opt.days}
                type="button"
                onClick={() => setLookback(opt.days)}
                className={`px-2.5 py-1 rounded ${
                  lookback === opt.days ? 'bg-purple-600 text-white font-bold' : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="text-xs mt-3">{data.evaluated_on} · {t('总覆盖率','Overall coverage')} {(100*data.overall_coverage).toFixed(1)}%
          {' · '}{t('可信度','Confidence')} {isZh ? ({high:'高',medium:'中',low:'低',unavailable:'未知'})[data.confidence] : data.confidence}</div>
        <div className="grid md:grid-cols-3 gap-3 mt-3">
          {(['liquidity','options','credit'] as const).map(k => {
            const p = data.pillars[k];
            return <div className="p-3 rounded-lg border border-terminal-border bg-white/70 dark:bg-[#070c17]/80 text-[11px]" key={k}>
              <div className={states[p.state][1]}>{isZh ? {liquidity:'流动性',options:'期权',credit:'信用'}[k] : k.toUpperCase()}
                {' · '}{states[p.state][0]} · {Math.round(100*p.coverage)}%</div>
              {p.indicators.map(m => <div key={m.metric} className="text-slate-500 mt-1">
                {metrics[m.metric]} {m.value ?? 'N/A'} · {t('预警','Alert')} ≥ {m.threshold}
                <div>{t('覆盖率','Coverage')} {Math.round(m.coverage * 100)}% · {m.date || 'N/A'} · <span className={states[m.state][1]}>{states[m.state][0]}</span></div>
                <div>{t('数据年龄 / 有效期（交易日）','Age / limit (sessions)')} {m.age_sessions ?? 'N/A'} / {m.max_sessions}</div>
              </div>)}
            </div>;
          })}
        </div>
        <p className="text-[11px] mt-2 text-slate-500">{t('任一有效指标可触发预警。过期数值仅供核对，历史不足或覆盖不足时广度为 N/A。','Any valid breach can warn. Stale values are for audit only. Insufficient history or coverage gives N/A.')}</p>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4">
          <div className="p-3 rounded-lg bg-white/80 dark:bg-[#070c17]/80 border border-terminal-border text-slate-900 dark:text-white">
            <div className="text-[10px] text-slate-500 uppercase flex items-center gap-1">
              <Droplets className="w-3 h-3 text-sky-500" />
              {t('宏观流动性压力', 'Liquidity Stress')}
            </div>
            <div className="text-xl font-bold mt-0.5">
              {snap.liquidity_stress != null ? `${snap.liquidity_stress.toFixed(1)}/100` : 'N/A'}
            </div>
            <div className="text-[10px] text-slate-500">{data.as_of_dates.liquidity || 'N/A'}</div>
          </div>

          <div className="p-3 rounded-lg bg-white/80 dark:bg-[#070c17]/80 border border-terminal-border text-slate-900 dark:text-white">
            <div className="text-[10px] text-slate-500 uppercase flex items-center gap-1">
              <BarChart3 className="w-3 h-3 text-sky-500" />
              {t('期权高偏度恐慌广度', 'High Skew Breadth')}
            </div>
            <div className="text-xl font-bold mt-0.5">
              {snap.high_skew_pct != null ? `${snap.high_skew_pct.toFixed(1)}%` : 'N/A'}
            </div>
            <div className="text-[10px] text-slate-500">
              {t('高 IV 广度','High IV breadth')} {snap.high_iv_pct != null ? `${snap.high_iv_pct.toFixed(1)}%` : 'N/A'}
            </div>
          </div>

          <div className="p-3 rounded-lg bg-white/80 dark:bg-[#070c17]/80 border border-terminal-border text-slate-900 dark:text-white">
            <div className="text-[10px] text-slate-500 uppercase flex items-center gap-1">
              <ShieldCheck className="w-3 h-3 text-rose-500" />
              {t('科技巨头 5Y CDS 中位', 'Big Tech 5Y CDS Med')}
            </div>
            <div className="text-xl font-bold mt-0.5">
              {snap.big_tech_cds_median_bps != null ? `${snap.big_tech_cds_median_bps.toFixed(1)} bp` : 'N/A'}
            </div>
            <div className="text-[10px] text-slate-500">{data.pillars.credit.indicators[0].date || 'N/A'}</div>
          </div>

          <div className="p-3 rounded-lg bg-white/80 dark:bg-[#070c17]/80 border border-terminal-border text-slate-900 dark:text-white">
            <div className="text-[10px] text-slate-500 uppercase flex items-center gap-1">
              <Activity className="w-3 h-3 text-amber-500" />
              CDX.NA.IG 5Y
            </div>
            <div className="text-xl font-bold mt-0.5">
              {snap.cdx_ig_bps != null ? `${snap.cdx_ig_bps.toFixed(1)} bp` : 'N/A'}
            </div>
            <div className="text-[10px] text-slate-500">{t('美国投资级信用基准', 'US IG Credit Benchmark')}</div>
          </div>
        </div>
      </section>

      {/* Joint Time-Series Overlay */}
      <section className="rounded-xl terminal-panel p-5">
        <div className="mb-3">
          <h3 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
            {t('三支柱联合走势：流动性压力 × 期权恐慌广度 × 科技 5Y CDS', 'Tri-Pillar Joint Trajectory: Liquidity Stress × Options Fear Breadth × Big Tech CDS')}
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            {t(
              '左轴：综合流动性压力 (0-100) 与全池高偏度占比 (%)；右轴：Big Tech 5Y CDS 中位数 (bps) 与债市波动 MOVE 指数。',
              'Left Axis: Composite Liquidity Stress (0-100) & High-Skew Breadth (%); Right Axis: Big Tech 5Y CDS Median (bps) & MOVE.'
            )}
          </p>
        </div>
        {data.series.length < 2 ? (
          <div className="h-[320px] flex items-center justify-center text-xs text-slate-500">
            {t('暂无足够三支柱重叠历史观测点。', 'Insufficient overlapping tri-pillar history yet.')}
          </div>
        ) : (
          <div className="h-[340px]">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data.series} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} />
                <XAxis dataKey="date" stroke={axisStroke} tick={{ fontSize: 10 }} minTickGap={30} />
                <YAxis yAxisId="left" stroke={axisStroke} tick={{ fontSize: 10 }} domain={[0, 100]} />
                <YAxis yAxisId="right" orientation="right" stroke={axisStroke} tick={{ fontSize: 10 }} domain={['auto', 'auto']} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Area yAxisId="left" type="monotone" dataKey="high_skew_pct" name={t('高偏度恐慌广度 (%, 左)', 'High Skew Breadth (%, L)')} stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.14} dot={false} connectNulls={false} isAnimationActive={false} />
                <Line yAxisId="left" type="monotone" dataKey="liquidity_stress" name={t('综合流动性压力 (左)', 'Liquidity Stress (L)')} stroke="#10b981" strokeWidth={2.3} dot={false} connectNulls={false} isAnimationActive={false} />
                <Line yAxisId="right" type="monotone" dataKey="big_tech_cds_bps" name={t('Big Tech 5Y CDS 中位 (bp, 右)', 'Big Tech 5Y CDS (bp, R)')} stroke="#f43f5e" strokeWidth={2.2} dot={false} connectNulls={false} isAnimationActive={false} />
                <Line yAxisId="right" type="monotone" dataKey="move_index" name={t('MOVE 债市波动 (右)', 'MOVE Index (R)')} stroke="#f59e0b" strokeWidth={1.6} strokeDasharray="4 2" dot={false} connectNulls={false} isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* Lead-Lag Cross-Correlation Matrices */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {[
          {
            key: 'liquidity_to_fear_breadth' as const,
            zh: '领先/滞后相关性：流动性压力 → 期权恐慌广度',
            en: 'Lead-Lag Corr: Liquidity Stress → Options Fear Breadth',
            hintZh: '正滞后 (+5D/+10D) 越高，代表流动性收紧领先期权偏度爆发',
            hintEn: 'Positive lag (+5D/+10D) means liquidity tightening leads options fear',
          },
          {
            key: 'liquidity_to_big_tech_cds' as const,
            zh: '领先/滞后相关性：流动性压力 → 科技 5Y CDS',
            en: 'Lead-Lag Corr: Liquidity Stress → Big Tech 5Y CDS',
            hintZh: '检验货币市场紧张对企业信用利差走阔的传导时滞',
            hintEn: 'Measures transmission lag from funding tightness to corporate CDS',
          },
          {
            key: 'move_to_spy_iv' as const,
            zh: '领先/滞后相关性：美债 MOVE → SPY 30D IV',
            en: 'Lead-Lag Corr: Treasury MOVE → SPY 30D IV',
            hintZh: '衡量债市利率波动向股市隐含波动率的跨资产传导',
            hintEn: 'Measures bond-vol to equity-vol cross-asset transmission',
          },
        ].map((item) => {
          const rows = data.lead_lag[item.key] || [];
          const hasAny = rows.some((r) => r.corr != null);
          return (
            <div key={item.key} className="rounded-xl terminal-panel p-4">
              <div className="text-xs font-bold text-slate-900 dark:text-white">{isZh ? item.zh : item.en}</div>
              <div className="text-[10px] text-slate-500 mt-0.5 mb-3">{isZh ? item.hintZh : item.hintEn}</div>
              <div className="text-[10px] text-slate-500 break-words">{t('滞后日 / 实际配对数','Lag / observed pairs')} · {rows.map(r => r.lag_days+'d/'+r.samples).join(' · ')}</div>
              {!hasAny ? (
                <div className="h-[160px] flex items-center justify-center text-[11px] text-slate-500">
                  {t('样本不足 (需 ≥10 对齐日)', 'Insufficient overlap (need ≥10 aligned days)')}
                </div>
              ) : (
                <div className="h-[160px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={rows} margin={{ top: 4, right: 6, bottom: 2, left: -18 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={gridStroke} vertical={false} />
                      <XAxis dataKey="lag_days" tick={{ fontSize: 10 }} stroke={axisStroke} tickFormatter={(v) => `${v > 0 ? `+${v}` : v}d`} />
                      <YAxis domain={[-1, 1]} tick={{ fontSize: 10 }} stroke={axisStroke} />
                      <ReferenceLine y={0} stroke="#94a3b8" />
                      <Tooltip contentStyle={tooltipStyle} />
                      <Bar dataKey="corr" name={t('皮尔逊相关系数 r', 'Pearson r')} radius={[3, 3, 0, 0]} isAnimationActive={false}>
                        {rows.map((entry, idx) => (
                          <Cell
                            key={idx}
                            fill={
                              entry.corr == null
                                ? '#64748b'
                                : entry.corr >= 0.3
                                ? '#f43f5e'
                                : entry.corr >= 0
                                ? '#38bdf8'
                                : '#10b981'
                            }
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          );
        })}
      </section>
    </div>
  );
};
