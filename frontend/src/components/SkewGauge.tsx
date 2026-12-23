import React, { useState } from 'react';
import { Star } from 'lucide-react';
import { TickerSkewRecord } from '../types/dashboard';
import { useTheme } from './ThemeProvider';
import { useLanguage } from './LanguageProvider';
import { localizeSkewClass } from '../lib/i18n';
import { RadialGauge } from './RadialGauge';

interface SkewGaugeProps {
  record: TickerSkewRecord;
  onClick: (record: TickerSkewRecord) => void;
  scoreMethod?: '52w_rank' | 'cross_sectional_percentile';
  isWatchlisted?: boolean;
  onToggleWatchlist?: (symbol: string) => void;
  tooltipBelow?: boolean;
}

export const SkewGauge: React.FC<SkewGaugeProps> = ({
  record,
  onClick,
  scoreMethod = '52w_rank',
  isWatchlisted = false,
  onToggleWatchlist,
  tooltipBelow = false,
}) => {
  const [showTooltip, setShowTooltip] = useState(false);
  const { theme } = useTheme();
  const { locale, t } = useLanguage();
  const isDark = theme === 'dark';

  const isUnavailable = record.status !== 'valid' || record.skew_score == null;
  const score = record.skew_score ?? null;

  let color = '#64748b';
  let glowColor = isDark ? 'rgba(100, 116, 139, 0.2)' : 'rgba(100, 116, 139, 0.14)';
  let badgeBg = isDark ? 'rgba(100, 116, 139, 0.2)' : 'rgba(100, 116, 139, 0.12)';
  let borderColor = isDark ? '#162238' : '#cbd5e1';

  if (!isUnavailable && score !== null) {
    if (record.classification === 'high') {
      color = isDark ? '#f97316' : '#ea580c';
      glowColor = isDark ? 'rgba(249, 115, 22, 0.3)' : 'rgba(234, 88, 12, 0.18)';
      badgeBg = isDark ? 'rgba(249, 115, 22, 0.25)' : 'rgba(234, 88, 12, 0.12)';
      borderColor = isDark ? 'rgba(249, 115, 22, 0.45)' : 'rgba(234, 88, 12, 0.45)';
    } else if (record.classification === 'low') {
      color = isDark ? '#22c55e' : '#16a34a';
      glowColor = isDark ? 'rgba(34, 197, 94, 0.3)' : 'rgba(22, 163, 74, 0.18)';
      badgeBg = isDark ? 'rgba(34, 197, 94, 0.25)' : 'rgba(22, 163, 74, 0.12)';
      borderColor = isDark ? 'rgba(34, 197, 94, 0.45)' : 'rgba(22, 163, 74, 0.45)';
    } else {
      color = isDark ? '#38bdf8' : '#0284c7';
      glowColor = isDark ? 'rgba(56, 189, 248, 0.3)' : 'rgba(2, 132, 199, 0.18)';
      badgeBg = isDark ? 'rgba(56, 189, 248, 0.25)' : 'rgba(2, 132, 199, 0.12)';
      borderColor = isDark ? 'rgba(56, 189, 248, 0.45)' : 'rgba(2, 132, 199, 0.45)';
    }
  }

  const rawVolStr =
    record.raw_put_skew_vol_points != null
      ? `${record.raw_put_skew_vol_points >= 0 ? '+' : ''}${record.raw_put_skew_vol_points.toFixed(1)} vol`
      : 'N/A';

  const isCrossSectional = (record.skew_score_method ?? scoreMethod) === 'cross_sectional_percentile';
  const scoreLabel = isCrossSectional
    ? t('截面分位', 'Universe Pct')
    : record.skew_range_source === 'config_baseline'
      ? t('基准排名', 'Baseline Rank')
      : t('52 周排名', '52W Rank');
  const tooltipScoreLabel = isCrossSectional
    ? t('全池截面百分位', 'Universe Percentile')
    : record.skew_range_source === 'config_baseline'
      ? t('冷启动基准排名', 'Cold-start baseline rank')
      : t('52 周偏度排名', '52W Skew Rank');

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={`${record.symbol} ${scoreLabel} ${isUnavailable ? 'N/A' : Math.round(score!)}`}
      data-uqt-symbol={record.symbol}
      onClick={() => onClick(record)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onClick(record);
        }
      }}
      onMouseEnter={() => setShowTooltip(true)}
      onMouseLeave={() => setShowTooltip(false)}
      className="relative flex flex-col items-center justify-center p-3 rounded-lg cursor-pointer bg-white dark:bg-[#0a0f1d] border border-terminal-border shadow-sm dark:shadow-none transition-all duration-200 hover:border-sky-500 hover:shadow-md dark:hover:shadow-lg hover:shadow-sky-200/60 dark:hover:shadow-sky-950/40 hover:-translate-y-1 focus:outline-none focus:ring-2 focus:ring-sky-500"
      style={{
        boxShadow: showTooltip ? `0 0 16px ${glowColor}` : undefined,
      }}
    >
      {/* Regime Shift & Upcoming Earnings Micro-Badges */}
      <div className="absolute top-2 left-2 z-10 flex flex-col gap-1">
        {record.regime_shifted && (
          <span
            title={t(
              `3×3 象限状态跃迁：${record.prev_regime_key} → ${record.regime_key}`,
              `3×3 Regime shifted from ${record.prev_regime_key} → ${record.regime_key}`
            )}
            className="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold uppercase bg-amber-100 dark:bg-amber-950/80 text-amber-700 dark:text-amber-300 border border-amber-300 dark:border-amber-700/60"
          >
            {t('跃迁', 'SHIFT')}
          </span>
        )}
        {record.days_to_earnings != null && record.days_to_earnings >= 0 && record.days_to_earnings <= 14 && (
          <span
            title={t(
              `财报日 ${record.next_earnings_date}（${record.days_to_earnings}天后）`,
              `Earnings on ${record.next_earnings_date} (in ${record.days_to_earnings}d)`
            )}
            className="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold uppercase bg-purple-100 dark:bg-purple-950/80 text-purple-700 dark:text-purple-300 border border-purple-300 dark:border-purple-700/60"
          >
            E {record.days_to_earnings}d
          </span>
        )}
      </div>

      {/* Watchlist Star Button */}
      {onToggleWatchlist && (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onToggleWatchlist(record.symbol);
          }}
          aria-label={
            isWatchlisted
              ? t(`将 ${record.symbol} 移出自选`, `Remove ${record.symbol} from watchlist`)
              : t(`将 ${record.symbol} 加入自选`, `Add ${record.symbol} to watchlist`)
          }
          title={isWatchlisted ? t('移出自选股', 'Remove from Watchlist') : t('加入自选股', 'Add to Watchlist')}
          className={`absolute top-2 right-2 z-10 p-1 rounded transition-colors ${
            isWatchlisted
              ? 'text-amber-500 hover:text-amber-400'
              : 'text-slate-300 dark:text-slate-700 hover:text-amber-400'
          }`}
        >
          <Star className={`w-3.5 h-3.5 ${isWatchlisted ? 'fill-current' : ''}`} />
        </button>
      )}

      <RadialGauge
        idPrefix="skew"
        symbol={record.symbol}
        label={scoreLabel}
        value={score}
        isUnavailable={isUnavailable}
        color={color}
        glowColor={glowColor}
        isDark={isDark}
        majorTickIndices={[0, 6, 12]}
        valueFontClass="text-lg font-bold"
      />

      {/* Bottom Raw Vol Metric, 1D Delta & Optional Term Slope */}
      <div className="mt-1 text-center w-full flex flex-wrap items-center justify-center gap-1">
        <span
          className={`text-xs font-mono font-medium ${
            isUnavailable ? 'text-slate-400 dark:text-slate-500' : 'text-slate-700 dark:text-slate-300'
          }`}
        >
          {rawVolStr}
        </span>
        {record.skew_score_chg_1d != null && Math.abs(record.skew_score_chg_1d) >= 1 && (
          <span
            className={`text-[10px] font-mono font-bold px-1 rounded ${
              record.skew_score_chg_1d > 0
                ? 'bg-rose-100/80 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300'
                : 'bg-emerald-100/80 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
            }`}
            title={t('单日偏度评分变动', '1-Day Skew Score Change')}
          >
            {record.skew_score_chg_1d > 0 ? '+' : ''}
            {record.skew_score_chg_1d.toFixed(0)}
          </span>
        )}
        {record.term_slope_30_90 != null && (
          <span
            className={`text-[10px] font-mono px-1 rounded ${
              record.term_slope_30_90 > 2
                ? 'bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300'
                : 'bg-slate-100 dark:bg-slate-900 text-slate-500'
            }`}
            title={t('30D 减 90D ATM IV 期限斜率（vol 点；>0 为近端倒挂）', '30D minus 90D ATM IV slope (vol pts; >0 = Backwardation)')}
          >
            {record.term_slope_30_90 > 0 ? '+' : ''}
            {record.term_slope_30_90.toFixed(1)}t
          </span>
        )}
      </div>

      {/* Hover Tooltip Breakdown (flips below on top row to prevent header clipping) */}
      {showTooltip && (
        <div
          className={`absolute z-40 left-1/2 -translate-x-1/2 w-72 sm:w-80 p-3.5 rounded-lg bg-white/95 dark:bg-[#070d1a] border border-sky-400 dark:border-sky-500/60 shadow-xl dark:shadow-2xl text-left pointer-events-none text-xs font-mono backdrop-blur-md ${
            tooltipBelow ? 'top-full mt-2.5' : 'bottom-full mb-3'
          }`}
        >
          <div className="flex justify-between items-center border-b border-slate-200 dark:border-slate-800 pb-1.5 mb-2">
            <span className="text-sm font-bold text-slate-900 dark:text-white tracking-wider">{record.symbol}</span>
            <span
              className="px-1.5 py-0.5 text-[12px] rounded uppercase font-semibold border"
              style={{
                borderColor: borderColor,
                color: color,
                backgroundColor: badgeBg,
              }}
            >
              {localizeSkewClass(record.classification, locale)}
            </span>
          </div>

          <div className="space-y-1 text-slate-700 dark:text-slate-300">
            <div className="flex justify-between">
              <span className="text-slate-500">{t('估值日期:', 'Valuation:')}</span>
              <span>{record.valuation_date}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">{t('标的现价:', 'Underlying:')}</span>
              <span>
                {record.underlying_price != null ? `$${record.underlying_price.toFixed(2)}` : 'N/A'}{' '}
                {record.underlying_price_source && (
                  <span className="text-[11px] text-slate-500">({record.underlying_price_source})</span>
                )}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">{t('目标到期日:', 'Target Expiration:')}</span>
              <span>
                {record.expiration ?? 'N/A'} ({record.dte != null ? `${record.dte}D` : 'N/A'})
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">25Δ Put IV:</span>
              <span className="text-rose-600 dark:text-rose-400">
                {record.put_25d_iv != null ? `${(record.put_25d_iv * 100).toFixed(1)}%` : 'N/A'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">ATM IV:</span>
              <span className="text-slate-900 dark:text-slate-200">
                {record.atm_iv != null ? `${(record.atm_iv * 100).toFixed(1)}%` : 'N/A'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">25Δ Call IV:</span>
              <span className="text-emerald-600 dark:text-emerald-400">
                {record.call_25d_iv != null ? `${(record.call_25d_iv * 100).toFixed(1)}%` : 'N/A'}
              </span>
            </div>
            <div className="flex justify-between border-t border-slate-200 dark:border-slate-800 pt-1 font-semibold">
              <span className="text-slate-600 dark:text-slate-400">{t('原始看跌偏度:', 'Raw Put Skew:')}</span>
              <span style={{ color }}>{rawVolStr}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-600 dark:text-slate-400">{tooltipScoreLabel}</span>
              <span style={{ color }}>
                {score !== null
                  ? isCrossSectional
                    ? t(`第 ${Math.round(score)} 分位`, `${Math.round(score)}th pct`)
                    : `${Math.round(score)} / 100`
                  : 'N/A'}
              </span>
            </div>
            {record.vrp_vol_points != null && (
              <div className="flex justify-between">
                <span className="text-slate-500">VRP (IV30−HV20):</span>
                <span className={record.vrp_vol_points >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}>
                  {record.vrp_vol_points >= 0 ? '+' : ''}{record.vrp_vol_points.toFixed(1)} vol
                </span>
              </div>
            )}
            {record.butterfly_25d_vol_points != null && (
              <div className="flex justify-between">
                <span className="text-slate-500">{t('25Δ 蝶式 / 标准化:', '25Δ Butterfly / Norm:')}</span>
                <span>
                  {record.butterfly_25d_vol_points >= 0 ? '+' : ''}{record.butterfly_25d_vol_points.toFixed(1)}v
                  {record.normalized_skew != null ? ` · ${(record.normalized_skew * 100).toFixed(0)}%` : ''}
                </span>
              </div>
            )}
            {record.cds_5y_bps != null && (
              <div className="flex justify-between text-rose-700 dark:text-rose-300">
                <span>5Y CDS ({record.cds_symbol}):</span>
                <span className="font-bold">
                  {record.cds_5y_bps.toFixed(0)} bp
                  {record.cds_change_5d_bps != null
                    ? ` (${record.cds_change_5d_bps >= 0 ? '+' : ''}${record.cds_change_5d_bps.toFixed(0)})`
                    : ''}
                </span>
              </div>
            )}
          </div>

          <div className="mt-2 pt-1.5 border-t border-slate-200 dark:border-slate-800/80 text-[11px] text-slate-500 leading-tight">
            {t(
              `本地 BSM 模型推算 IV（${record.range_source === 'db_rolling_52w' ? '滚动52周实证库' : '校准基准'}）。点击打开审计抽屉。`,
              `Locally derived BSM IV (${record.range_source === 'db_rolling_52w' ? 'Rolling 52W DB' : 'Baseline'}). Click for audit drawer.`
            )}
          </div>
        </div>
      )}
    </div>
  );
};
