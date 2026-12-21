import React from 'react';
import { RefreshStatus } from '../types/dashboard';
import { RefreshCw, CheckCircle, AlertTriangle, X } from 'lucide-react';
import { useLanguage } from './LanguageProvider';

interface RefreshProgressProps {
  status: RefreshStatus;
  onDismiss?: () => void;
}

export const RefreshProgress: React.FC<RefreshProgressProps> = ({ status, onDismiss }) => {
  const { t } = useLanguage();
  if (status.status === 'idle') return null;

  const pct = status.total_count > 0 ? Math.round((status.completed_count / status.total_count) * 100) : null;

  return (
    <div className="mb-6 p-4 rounded-lg bg-white dark:bg-[#0a1222] border border-sky-300 dark:border-sky-900/60 shadow-sm dark:shadow-lg font-mono text-xs text-slate-700 dark:text-slate-300">
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-2 mb-2">
        <div className="flex items-center gap-2 flex-wrap">
          {status.status === 'running' && (
            <RefreshCw className="w-4 h-4 text-sky-600 dark:text-sky-400 animate-spin" />
          )}
          {status.status === 'completed' && (
            <CheckCircle className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          )}
          {status.status === 'error' && (
            <AlertTriangle className="w-4 h-4 text-rose-600 dark:text-rose-400" />
          )}
          <span className="font-semibold text-slate-900 dark:text-white">
            {status.status === 'running'
              ? t('正在刷新收盘期权数据...', 'Refreshing EOD Options Data...')
              : status.status === 'completed'
              ? pct === null
                ? t('暂无更新的收盘数据', 'No newer EOD data published')
                : t('EOD 数据刷新完成', 'EOD Refresh Completed')
              : t('更新失败，已保留原有行情', 'Refresh failed. Cached data retained.')}
          </span>
          <span className="text-slate-500">[{status.status_message}]</span>
        </div>

        <div className="flex items-center gap-3 text-slate-600 dark:text-slate-400 text-[13px]">
          {pct !== null && (
            <span>{status.completed_count} / {status.total_count} {t('个标的', 'symbols')} ({pct}%)</span>
          )}
          {status.status !== 'running' && onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label={t('关闭刷新状态条', 'Dismiss refresh status')}
              className="p-0.5 rounded text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Progress Bar */}
      {pct !== null && <div className="w-full bg-slate-200 dark:bg-slate-900 rounded-full h-1.5 overflow-hidden border border-slate-300 dark:border-slate-800">
        <div
          className={`h-full transition-all duration-300 ${
            status.status === 'error'
              ? 'bg-rose-500'
              : status.status === 'completed'
              ? 'bg-emerald-500'
              : 'bg-sky-500'
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>}
    </div>
  );
};
