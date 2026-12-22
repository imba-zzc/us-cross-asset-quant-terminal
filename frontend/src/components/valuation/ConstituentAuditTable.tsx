'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  ExternalLink,
  Landmark,
  Search,
  Building2,
} from 'lucide-react';
import {
  ConstituentSnapshot,
  ValuationBasis,
  ValuationConstituentsResponse,
  ValuationIndexId,
} from '../../types/valuation';
import { fetchIndexConstituents } from '../../lib/valuationApi';
import { useLanguage } from '../LanguageProvider';

interface ConstituentAuditTableProps {
  activeIndex: ValuationIndexId;
  onIndexChange: (idx: ValuationIndexId) => void;
  basis: ValuationBasis;
  refreshToken: number;
}

type SortKey =
  | 'etf_weight_pct'
  | 'market_cap_b'
  | 'pe'
  | 'ps'
  | 'pb'
  | 'pcf'
  | 'p_fcf'
  | 'fcf_yield_pct'
  | 'ttm_fcf_b'
  | 'ttm_capex_b';

function fmtNum(v: number | null | undefined, digits: number = 2, prefix: string = '', suffix: string = ''): string {
  if (v === null || v === undefined || Number.isNaN(v)) return 'N/A';
  return `${prefix}${v.toFixed(digits)}${suffix}`;
}

export const ConstituentAuditTable: React.FC<ConstituentAuditTableProps> = ({
  activeIndex,
  onIndexChange,
  basis,
  refreshToken,
}) => {
  const { isZh, t } = useLanguage();
  const [payload, setPayload] = useState<ValuationConstituentsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [onlyNonFin, setOnlyNonFin] = useState(false);
  const [sortKey, setSortKey] = useState<SortKey>('etf_weight_pct');
  const [sortAsc, setSortAsc] = useState(false);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    fetchIndexConstituents(activeIndex, ctrl.signal)
      .then((res) => {
        setPayload(res);
      })
      .catch((err) => {
        if (err?.name !== 'AbortError') {
          console.error('Failed to fetch constituent audit table:', err);
        }
      })
      .finally(() => setLoading(false));
    return () => ctrl.abort();
  }, [activeIndex, refreshToken]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortAsc((v) => !v);
    } else {
      setSortKey(key);
      setSortAsc(false);
    }
  };

  const filtered = useMemo(() => {
    const list = payload?.constituents || [];
    const q = search.trim().toLowerCase();
    const out = list.filter((c) => {
      if (onlyNonFin && c.is_financial) return false;
      if (!q) return true;
      return (
        c.ticker.toLowerCase().includes(q) ||
        c.company_name.toLowerCase().includes(q) ||
        c.cik.includes(q) ||
        (c.sector || '').toLowerCase().includes(q)
      );
    });
    out.sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      return sortAsc ? av - bv : bv - av;
    });
    return out;
  }, [payload, search, onlyNonFin, sortKey, sortAsc]);

  const visibleRows = showAll ? filtered : filtered.slice(0, 30);

  const SortHeader: React.FC<{ k: SortKey; label: string }> = ({ k, label }) => (
    <th className="py-2.5 px-2.5 text-right whitespace-nowrap">
      <button
        type="button"
        onClick={() => handleSort(k)}
        className={`inline-flex items-center gap-0.5 hover:text-sky-600 dark:hover:text-sky-300 transition-colors ${
          sortKey === k ? 'text-sky-700 dark:text-sky-400 font-bold' : ''
        }`}
      >
        <span>{label}</span>
        {sortKey === k && (sortAsc ? <ArrowUp className="w-3 h-3" /> : <ArrowDown className="w-3 h-3" />)}
      </button>
    </th>
  );

  return (
    <section id="constituent-audit-section" className="terminal-panel rounded-2xl p-5">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2">
            <Landmark className="w-4 h-4 text-indigo-500" />
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {t('成分股 SEC EDGAR 财报原始明细与估值审计表', 'Constituent SEC EDGAR Fundamentals & Valuation Audit Table')}
            </h2>
          </div>
          <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-0.5">
            {t(
              `每一笔数据均可点击右侧 CIK 直达美国 SEC EDGAR 官方申报页面核验 · 当前展示 ${activeIndex} (${payload?.total_count ?? 0} 家，其中金融类 ${payload?.financial_count ?? 0} 家)`,
              `Every constituent links directly to its official U.S. SEC EDGAR filing record · Showing ${activeIndex} (${payload?.total_count ?? 0} issuers, ${payload?.financial_count ?? 0} financials)`
            )}
          </p>
        </div>

        {/* Index Tabs + Search */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center p-0.5 rounded-lg bg-slate-200/80 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80">
            {(
              [
                { id: 'NDX', label: t('纳指 100', 'NDX 100') },
                { id: 'SPX', label: t('标普 500', 'SPX 500') },
                { id: 'DJI', label: t('道琼斯 30', 'DJI 30') },
              ] as { id: ValuationIndexId; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  onIndexChange(tab.id);
                  setShowAll(false);
                }}
                className={`px-3 py-1 rounded text-xs font-mono font-bold transition-all ${
                  activeIndex === tab.id
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <label className="inline-flex items-center gap-1.5 text-xs font-mono text-slate-600 dark:text-slate-400 cursor-pointer px-2 py-1 rounded bg-terminal-surface border border-terminal-border">
            <input
              type="checkbox"
              checked={onlyNonFin}
              onChange={(e) => setOnlyNonFin(e.target.checked)}
              className="rounded accent-indigo-600"
            />
            {t('仅看非金融', 'Ex-Financials')}
          </label>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t('搜索代码/公司/CIK...', 'Search ticker/name/CIK...')}
              className="pl-8 pr-3 py-1.5 text-xs font-mono rounded-lg bg-terminal-surface border border-terminal-border text-slate-800 dark:text-slate-200 focus:outline-none focus:border-indigo-500 w-48"
            />
          </div>
        </div>
      </div>

      {basis === 'ex_financials' && (payload?.financial_count ?? 0) > 0 && (
        <div className="mb-3 px-3 py-2 rounded-lg bg-sky-50/70 dark:bg-sky-950/25 border border-sky-200 dark:border-sky-900/50 text-[11px] font-mono text-sky-900 dark:text-sky-300 flex items-center gap-2">
          <Building2 className="w-3.5 h-3.5 shrink-0" />
          <span>
            {t(
              '标有 [FIN] 的银行/券商/保险机构计入指数 PE / PS / PB，但在「PCF/FCF 剔除金融」口径下不计入经营现金流与自由现金流聚合，以避免存款与交易盘变动失真。',
              'Issuers tagged [FIN] (banks, broker-dealers, insurers) are included in index P/E, P/S & P/B, and excluded from PCF/FCF aggregation under Ex-Financials mode.'
            )}
          </span>
        </div>
      )}

      {loading ? (
        <div className="py-16 text-center font-mono text-xs text-slate-500">
          {t('正在加载成分股 SEC EDGAR 审计明细...', 'Loading constituent SEC EDGAR audit table...')}
        </div>
      ) : filtered.length === 0 ? (
        <div className="py-14 text-center font-mono text-xs text-slate-500">
          {t('暂无匹配成分股记录。', 'No matching constituent records found.')}
        </div>
      ) : (
        <>
          <div className="overflow-x-auto rounded-xl border border-terminal-border">
            <table className="w-full text-xs font-mono">
              <thead className="bg-slate-100/90 dark:bg-[#091224] text-slate-600 dark:text-slate-400">
                <tr>
                  <th className="py-2.5 px-3 text-left">{t('代码 / 公司', 'Ticker / Issuer')}</th>
                  <SortHeader k="etf_weight_pct" label={t('权重%', 'Wt%')} />
                  <SortHeader k="market_cap_b" label={t('市值($B)', 'MktCap($B)')} />
                  <SortHeader k="pe" label="PE" />
                  <SortHeader k="ps" label="PS" />
                  <SortHeader k="pb" label="PB" />
                  <SortHeader k="pcf" label="PCF" />
                  <SortHeader k="p_fcf" label="P/FCF" />
                  <SortHeader k="fcf_yield_pct" label="FCF%" />
                  <SortHeader k="ttm_fcf_b" label={t('FCF($B)', 'FCF($B)')} />
                  <SortHeader k="ttm_capex_b" label={t('CapEx($B)', 'CapEx($B)')} />
                  <th className="py-2.5 px-2.5 text-right whitespace-nowrap">{t('财报期 / SEC', 'Filing / SEC')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-terminal-border bg-white/60 dark:bg-[#070d1b]/60">
                {visibleRows.map((row: ConstituentSnapshot) => (
                  <tr key={row.cik} className="hover:bg-slate-100/70 dark:hover:bg-slate-800/35 transition-colors">
                    <td className="py-2 px-3">
                      <div className="flex items-center gap-1.5">
                        <span className="font-bold text-slate-900 dark:text-white">{row.ticker}</span>
                        {row.is_financial && (
                          <span className="px-1 py-0.2 rounded text-[9px] font-bold bg-amber-100 dark:bg-amber-950/70 text-amber-800 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                            FIN
                          </span>
                        )}
                        {row.reporting_currency !== 'USD' && (
                          <span className="px-1 py-0.2 rounded text-[9px] bg-purple-100 dark:bg-purple-950/70 text-purple-800 dark:text-purple-300 border border-purple-300 dark:border-purple-800">
                            {row.reporting_currency}→USD
                          </span>
                        )}
                        {row.share_calibration !== 'sec_as_filed' && (
                          <span
                            title={row.share_calibration}
                            className="px-1 py-0.2 rounded text-[9px] bg-sky-100 dark:bg-sky-950/70 text-sky-800 dark:text-sky-300 border border-sky-300 dark:border-sky-800"
                          >
                            {t('待核实','UNVERIFIED')}
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-500 dark:text-slate-400 truncate max-w-[200px]">
                        {row.company_name}
                      </div>
                    </td>
                    <td className="py-2 px-2.5 text-right text-slate-700 dark:text-slate-300">
                      {fmtNum(row.etf_weight_pct, 2, '', '%')}
                    </td>
                    <td className="py-2 px-2.5 text-right font-semibold text-slate-900 dark:text-slate-100">
                      {fmtNum(row.market_cap_b, 1, '$')}
                    </td>
                    <td className="py-2 px-2.5 text-right text-slate-800 dark:text-slate-200">{fmtNum(row.pe, 1, '', 'x')}</td>
                    <td className="py-2 px-2.5 text-right text-slate-800 dark:text-slate-200">{fmtNum(row.ps, 2, '', 'x')}</td>
                    <td className="py-2 px-2.5 text-right text-slate-800 dark:text-slate-200">{fmtNum(row.pb, 2, '', 'x')}</td>
                    <td className="py-2 px-2.5 text-right text-slate-800 dark:text-slate-200">{fmtNum(row.pcf, 1, '', 'x')}</td>
                    <td className="py-2 px-2.5 text-right text-slate-800 dark:text-slate-200">{fmtNum(row.p_fcf, 1, '', 'x')}</td>
                    <td
                      className={`py-2 px-2.5 text-right font-semibold ${
                        row.fcf_yield_pct === null
                          ? 'text-slate-400'
                          : row.fcf_yield_pct >= 0
                          ? 'text-emerald-700 dark:text-emerald-400'
                          : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {fmtNum(row.fcf_yield_pct, 2, '', '%')}
                    </td>
                    <td
                      className={`py-2 px-2.5 text-right ${
                        row.ttm_fcf_b === null
                          ? 'text-slate-400'
                          : row.ttm_fcf_b >= 0
                          ? 'text-emerald-700 dark:text-emerald-300'
                          : 'text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {fmtNum(row.ttm_fcf_b, 1, '$')}
                    </td>
                    <td className="py-2 px-2.5 text-right text-amber-700 dark:text-amber-400">
                      {fmtNum(row.ttm_capex_b, 1, '$')}
                    </td>
                    <td className="py-2 px-2.5 text-right whitespace-nowrap">
                      <div className="text-[10px] text-slate-600 dark:text-slate-400">
                        {row.latest_period_end || 'N/A'}
                        <div title={JSON.stringify(row.filing_audit,null,2)} className="text-sky-500 text-[10px] cursor-help">
                          {t('申报','Filed')} {row.latest_filed || 'N/A'}
                        </div>
                      </div>
                      <a
                        href={`https://www.sec.gov/edgar/browse/?CIK=${row.cik}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-0.5 text-[10px] text-sky-700 dark:text-sky-400 hover:underline"
                      >
                        CIK {row.cik.replace(/^0+/, '')}
                        <ExternalLink className="w-2.5 h-2.5" />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {filtered.length > 30 && (
            <div className="mt-3 flex items-center justify-between text-xs font-mono text-slate-500">
              <span>
                {isZh
                  ? `当前显示 ${visibleRows.length} / ${filtered.length} 家成分公司`
                  : `Showing ${visibleRows.length} of ${filtered.length} constituents`}
              </span>
              <button
                type="button"
                onClick={() => setShowAll((v) => !v)}
                className="px-3 py-1 rounded bg-terminal-surface border border-terminal-border text-sky-700 dark:text-sky-400 hover:border-sky-500 transition-colors"
              >
                {showAll
                  ? t('收起至前 30 家', 'Collapse to Top 30')
                  : t(`展开全部 ${filtered.length} 家成分公司`, `Show All ${filtered.length} Constituents`)}
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
};
