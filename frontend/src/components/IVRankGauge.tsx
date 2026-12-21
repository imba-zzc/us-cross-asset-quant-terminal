import React, { useState } from 'react';
import { Star } from 'lucide-react';
import { TickerSkewRecord } from '../types/dashboard';
import { useTheme } from './ThemeProvider';
import { useLanguage } from './LanguageProvider';
import { localizeIvClass } from '../lib/i18n';
import { RadialGauge } from './RadialGauge';

interface IVRankGaugeProps {
  record: TickerSkewRecord;
  onClick: (record: TickerSkewRecord) => void;
  lowMax?: number;
  highMin?: number;
  isWatchlisted?: boolean;
  onToggleWatchlist?: (symbol: string) => void;
  tooltipBelow?: boolean;
}

export const IVRankGauge: React.FC<IVRankGaugeProps> = ({
  record,
  onClick,
  lowMax = 30,
  highMin = 60,
  isWatchlisted = false,
  onToggleWatchlist,
  tooltipBelow = false,
}) => {
  const [showTooltip, setShowTooltip] = useState(false);
  const { theme } = useTheme();
  const { locale, t } = useLanguage();
  const isDark = theme === 'dark';

  const isUnavailable = record.status !== 'valid' || record.iv_rank == null;
  const rank = record.iv_rank ?? null;

  let zoneColor = '#64748b';
  let glowColor = isDark ? 'rgba(100, 116, 139, 0.2)' : 'rgba(100, 116, 139, 0.15)';
  let borderColor = isDark ? '#162238' : '#cbd5e1';

  if (!isUnavailable && rank !== null) {
    if (rank >= highMin) {
      zoneColor = isDark ? '#ef4444' : '#dc2626';
      glowColor = isDark ? 'rgba(239, 68, 68, 0.35)' : 'rgba(220, 38, 38, 0.18)';
      borderColor = isDark ? 'rgba(239, 68, 68, 0.45)' : 'rgba(220, 38, 38, 0.5)';
    } else if (rank >= lowMax) {
      zoneColor = isDark ? '#eab308' : '#d97706';
      glowColor = isDark ? 'rgba(234, 179, 8, 0.35)' : 'rgba(217, 119, 6, 0.18)';
      borderColor = isDark ? 'rgba(234, 179, 8, 0.45)' : 'rgba(217, 119, 6, 0.5)';
    } else {
      zoneColor = isDark ? '#06b6d4' : '#0891b2';
      glowColor = isDark ? 'rgba(6, 182, 212, 0.35)' : 'rgba(8, 145, 178, 0.18)';
      borderColor = isDark ? 'rgba(6, 182, 212, 0.45)' : 'rgba(8, 145, 178, 0.5)';
    }
  }

  const atmIvStr = record.atm_iv != null ? `${(record.atm_iv * 100).toFixed(1)}% IV` : 'N/A';

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={`${record.symbol} IV Rank ${isUnavailable ? 'N/A' : Math.round(rank!)}`}
      onClick={() => onClick(record)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onClick(record);
        }
      }}
      onMouseEnter={() => setShowTooltip(true)}
      onMouseLeave={() => setShowTooltip(false)}
      className="relative flex flex-col items-center justify-between p-3.5 rounded-xl cursor-pointer transition-all duration-200 bg-white dark:bg-[#070c18] hover:bg-slate-50/80 dark:hover:bg-[#0c1426] border hover:scale-[1.02] shadow-sm dark:shadow-lg group focus:outline-none focus:ring-2 focus:ring-amber-500"
      style={{
        borderColor: showTooltip ? borderColor : (isDark ? '#131e33' : '#cbd5e1'),
        boxShadow: showTooltip ? `0 0 16px ${glowColor}` : undefined,
      }}
    >
      {record.regime_shifted && (
        <span
          title={t(
            `3×3 象限状态跃迁：${record.prev_regime_key} → ${record.regime_key}`,
            `3×3 Regime shifted from ${record.prev_regime_key} → ${record.regime_key}`
          )}
          className="absolute top-2 left-2 z-10 px-1.5 py-0.5 rounded text-[9px] font-mono font-bold uppercase bg-amber-100 dark:bg-amber-950/80 text-amber-700 dark:text-amber-300 border border-amber-300 dark:border-amber-700/60"
        >
          {t('跃迁', 'SHIFT')}
        </span>
      )}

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
        idPrefix="ivrank"
        symbol={record.symbol}
        label={t('IV 分位', 'IV Rank')}
        value={rank}
        isUnavailable={isUnavailable}
        color={zoneColor}
        glowColor={glowColor}
        isDark={isDark}
        majorTickIndices={[0, 4, 8, 12]}
        valueFontClass="text-2xl font-black"
      />

      <div className="w-full text-center mt-1 border-t border-slate-200 dark:border-slate-800/60 pt-2 flex flex-wrap items-center justify-center gap-1.5">
        <span className="font-mono text-xs font-semibold text-slate-700 dark:text-slate-300">
          {atmIvStr}
        </span>
        {record.vrp_vol_points != null ? (
          <span
            className={`font-mono text-[10px] px-1 rounded ${
              record.vrp_vol_points >= 3
                ? 'bg-emerald-100 dark:bg-emerald-950/70 text-emerald-700 dark:text-emerald-300'
                : record.vrp_vol_points <= -3
                ? 'bg-rose-100 dark:bg-rose-950/70 text-rose-700 dark:text-rose-300'
                : 'bg-slate-100 dark:bg-slate-900 text-slate-500'
            }`}
            title={t(
              `VRP = 30D 平值隐波 减 20D 历史波动率 (${record.hv20 != null ? (record.hv20 * 100).toFixed(1) : 'N/A'}%)`,
              `VRP = 30D ATM IV minus 20D HV (${record.hv20 != null ? (record.hv20 * 100).toFixed(1) : 'N/A'}%)`
            )}
          >
            VRP {record.vrp_vol_points >= 0 ? '+' : ''}
            {record.vrp_vol_points.toFixed(1)}v
          </span>
        ) : (
          record.iv_90d != null && (
            <span className="font-mono text-[11px] text-slate-500">
              / 90D {(record.iv_90d * 100).toFixed(0)}%
            </span>
          )
        )}
      </div>

      {showTooltip && (
        <div
          className={`absolute left-1/2 -translate-x-1/2 z-40 p-3 rounded-lg bg-white/95 dark:bg-[#0a1120] border border-cyan-500/60 dark:border-cyan-800/80 shadow-xl dark:shadow-2xl font-mono text-[12px] text-slate-700 dark:text-slate-300 pointer-events-none w-64 space-y-1 backdrop-blur-md ${
            tooltipBelow ? 'top-full mt-2.5' : 'bottom-full mb-2.5'
          }`}
        >
          <div className="flex justify-between font-bold text-slate-900 dark:text-white border-b border-slate-200 dark:border-slate-700/60 pb-1">
            <span>{record.symbol}</span>
            <span style={{ color: zoneColor }} className="uppercase text-[11px]">
              {localizeIvClass(record.iv_classification, locale)}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500 dark:text-slate-400">30D ATM IV:</span>
            <span className="text-slate-900 dark:text-white font-medium">{atmIvStr}</span>
          </div>
          {record.iv_90d != null && (
            <div className="flex justify-between">
              <span className="text-slate-500 dark:text-slate-400">90D ATM IV:</span>
              <span className="text-slate-800 dark:text-slate-200">
                {(record.iv_90d * 100).toFixed(1)}%
              </span>
            </div>
          )}
          <div className="flex justify-between">
            <span className="text-slate-500 dark:text-slate-400">{t('52周区间:', '52W Range:')}</span>
            <span className="text-slate-700 dark:text-slate-300">
              {record.iv_52w_low != null ? `${(record.iv_52w_low * 100).toFixed(0)}%` : 'N/A'} -{' '}
              {record.iv_52w_high != null ? `${(record.iv_52w_high * 100).toFixed(0)}%` : 'N/A'}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500 dark:text-slate-400">{t('标的现价:', 'Spot:')}</span>
            <span className="text-slate-800 dark:text-slate-200">
              {record.underlying_price != null ? `$${record.underlying_price.toFixed(2)}` : 'N/A'}
            </span>
          </div>
          {record.hv20 != null && record.vrp_vol_points != null && (
            <div className="flex justify-between">
              <span className="text-slate-500 dark:text-slate-400">HV20 / VRP:</span>
              <span className="text-emerald-600 dark:text-emerald-400">
                {(record.hv20 * 100).toFixed(1)}% ({record.vrp_vol_points >= 0 ? '+' : ''}{record.vrp_vol_points.toFixed(1)}v)
              </span>
            </div>
          )}
          {record.implied_move_pct != null && (
            <div className="flex justify-between">
              <span className="text-slate-500 dark:text-slate-400">{t('30D 1σ 预期波幅:', '30D 1σ Move:')}</span>
              <span className="text-sky-600 dark:text-sky-400">
                ±{record.implied_move_pct.toFixed(1)}%
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
