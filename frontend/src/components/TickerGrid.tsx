import React from 'react';
import { TickerSkewRecord } from '../types/dashboard';
import { SkewGauge } from './SkewGauge';
import { IVRankGauge } from './IVRankGauge';
import { useLanguage } from './LanguageProvider';

interface TickerGridProps {
  records: TickerSkewRecord[];
  onSelectTicker: (record: TickerSkewRecord) => void;
  viewMode?: 'skew' | 'iv_rank';
  scoreMethod?: '52w_rank' | 'cross_sectional_percentile';
  ivLowMax?: number;
  ivHighMin?: number;
  watchlist?: Set<string>;
  onToggleWatchlist?: (symbol: string) => void;
}

export const TickerGrid: React.FC<TickerGridProps> = ({
  records,
  onSelectTicker,
  viewMode = 'skew',
  scoreMethod = '52w_rank',
  ivLowMax = 30,
  ivHighMin = 60,
  watchlist,
  onToggleWatchlist,
}) => {
  const { t } = useLanguage();
  if (records.length === 0) {
    return (
      <div className="py-20 text-center text-slate-500 font-mono text-sm bg-terminal-surface rounded-lg border border-terminal-border">
        {t('没有符合当前搜索与筛选条件的标的。', 'No tickers match your current search and filter criteria.')}
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3.5">
      {records.map((record, idx) =>
        viewMode === 'iv_rank' ? (
          <IVRankGauge
            key={record.symbol}
            record={record}
            onClick={onSelectTicker}
            lowMax={ivLowMax}
            highMin={ivHighMin}
            isWatchlisted={watchlist?.has(record.symbol) ?? false}
            onToggleWatchlist={onToggleWatchlist}
            tooltipBelow={idx < 5}
          />
        ) : (
          <SkewGauge
            key={record.symbol}
            record={record}
            onClick={onSelectTicker}
            scoreMethod={scoreMethod}
            isWatchlisted={watchlist?.has(record.symbol) ?? false}
            onToggleWatchlist={onToggleWatchlist}
            tooltipBelow={idx < 5}
          />
        )
      )}
    </div>
  );
};
