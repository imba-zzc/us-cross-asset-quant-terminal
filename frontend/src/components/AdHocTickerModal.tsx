'use client';

import React, { useState } from 'react';
import { X, PlusCircle, Loader2, AlertTriangle, CheckCircle2, Search } from 'lucide-react';
import { TickerSkewRecord } from '../types/dashboard';
import { analyzeCustomTicker } from '../lib/analyticsApi';
import { useLanguage } from './LanguageProvider';
import { localizeSector } from '../lib/i18n';

interface AdHocTickerModalProps {
  isOpen: boolean;
  onClose: () => void;
  valuationDate?: string | null;
  forceMock: boolean;
  onResultReady: (record: TickerSkewRecord, addedToUniverse: boolean) => void;
}

const SECTORS = [
  { id: 'mag7', label: 'Mag 7' },
  { id: 'ai_semis', label: 'AI & Semis' },
  { id: 'cloud_tech', label: 'Cloud & Tech' },
  { id: 'crypto_fintech', label: 'Crypto & Fintech' },
  { id: 'space_defense', label: 'Space & Defense' },
  { id: 'broad_etf', label: 'ETFs & Macro' },
  { id: 'value_health', label: 'Fin & Health' },
];

export const AdHocTickerModal: React.FC<AdHocTickerModalProps> = ({
  isOpen,
  onClose,
  valuationDate,
  forceMock,
  onResultReady,
}) => {
  const { locale, t } = useLanguage();
  const [symbol, setSymbol] = useState('');
  const [addToUniverse, setAddToUniverse] = useState(false);
  const [sector, setSector] = useState('cloud_tech');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastMsg, setLastMsg] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = symbol.trim().toUpperCase();
    if (!clean) return;
    setLoading(true);
    setError(null);
    setLastMsg(null);
    try {
      const res = await analyzeCustomTicker({
        symbol: clean,
        valuation_date: valuationDate || undefined,
        add_to_universe: addToUniverse && !forceMock,
        sector,
        force_mock: forceMock,
      });
      setLastMsg(
        res.added_to_universe
          ? t(
              `${clean} 分析完成并已加入股票池（共 ${res.universe_size} 只标的）。`,
              `${clean} analyzed and added to universe (${res.universe_size} tickers).`
            )
          : t(
              `${clean} 即时分析完成（状态：${res.record.status}）。`,
              `${clean} analyzed on-demand (status: ${res.record.status}).`
            )
      );
      onResultReady(res.record, res.added_to_universe);
      setSymbol('');
      onClose();
    } catch (err: any) {
      setError(err?.message || t('标的期权曲面分析失败。', 'Failed to analyze symbol.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t('自定义美股标的即时分析器', 'On-Demand Custom Ticker Analyzer')}
      onClick={onClose}
      className="fixed inset-0 z-50 bg-slate-900/55 dark:bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-xl bg-white dark:bg-[#090e1a] border border-terminal-border shadow-2xl overflow-hidden font-mono"
      >
        <div className="px-5 py-4 border-b border-terminal-border flex items-center justify-between">
          <div className="flex items-center gap-2">
            <PlusCircle className="w-4 h-4 text-sky-600 dark:text-sky-400" />
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
              {t('自定义美股标的即时分析', 'On-Demand US Ticker Analyzer')}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded text-slate-500 hover:text-slate-900 dark:hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4 text-xs">
          <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
            {t(
              '基于本地 BSM 定价引擎，使用 ',
              'Run the local BSM 30D 25Δ IV Skew, Butterfly, Term Structure, and Smile engine on any US equity or ETF using '
            )}
            <strong className="text-sky-700 dark:text-sky-400">
              {t('THETADATA FREE EOD (1-DAY DELAYED 延迟1日)', 'ThetaData Free EOD (1-Day Delayed)')}
            </strong>
            {t(' 对任意美股或 ETF 即时解算 30D 25Δ 偏度、蝶式曲率、期限结构与波动率微笑。', '.')}
          </p>

          <div>
            <label className="block text-[11px] uppercase tracking-wider text-slate-500 mb-1.5">
              {t('股票 / ETF 代码', 'Ticker Symbol')}
            </label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={symbol}
                onChange={(e) => setSymbol(e.target.value.toUpperCase())}
                placeholder={t('例如 CRWD, ARM, PANW, SMCI, IWM...', 'e.g. CRWD, ARM, PANW, SMCI, IWM...')}
                autoFocus
                className="w-full pl-9 pr-3 py-2 rounded-lg bg-slate-50 dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white uppercase font-bold tracking-wider focus:outline-none focus:border-sky-500"
              />
            </div>
          </div>

          <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-3">
            <label className="flex items-center gap-2 cursor-pointer text-slate-800 dark:text-slate-200">
              <input
                type="checkbox"
                checked={addToUniverse}
                disabled={forceMock}
                onChange={(e) => setAddToUniverse(e.target.checked)}
                className="rounded border-slate-400"
              />
              <span>{t('永久加入监控股票池并落盘保存 EOD 快照', 'Permanently add to universe & persist EOD snapshot')}</span>
            </label>
            {addToUniverse && !forceMock && (
              <div className="flex items-center gap-2 pl-5">
                <span className="text-slate-500">{t('所属板块:', 'Sector:')}</span>
                <select
                  value={sector}
                  onChange={(e) => setSector(e.target.value)}
                  className="bg-white dark:bg-[#060b16] border border-terminal-border rounded px-2 py-1 text-slate-800 dark:text-slate-200"
                >
                  {SECTORS.map((s) => (
                    <option key={s.id} value={s.id}>
                      {localizeSector(s.id, locale, s.label)}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {forceMock && (
              <p className="text-[11px] text-amber-600 dark:text-amber-400 pl-5">
                {t(
                  '当前为演示模式（Mock）：已禁用数据库落盘，仅执行内存模拟测算。',
                  'Demo Mock Mode active: persistence disabled (in-memory mock evaluation only).'
                )}
              </p>
            )}
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/35 border border-rose-300 dark:border-rose-800 text-rose-700 dark:text-rose-300 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {lastMsg && (
            <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/35 border border-emerald-300 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{lastMsg}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-terminal-border">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-1.5 rounded bg-slate-100 dark:bg-slate-900 border border-terminal-border text-slate-700 dark:text-slate-300"
            >
              {t('取消', 'Cancel')}
            </button>
            <button
              type="submit"
              disabled={loading || !symbol.trim()}
              className="px-4 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white font-semibold flex items-center gap-1.5"
            >
              {loading && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              {loading ? t('正在解算 BSM 波动率曲面...', 'Solving BSM Surface...') : t('分析 EOD 波动率曲面', 'Analyze EOD Surface')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
