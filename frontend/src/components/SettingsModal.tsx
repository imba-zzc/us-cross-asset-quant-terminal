'use client';

import React, { useEffect, useState } from 'react';
import {
  X,
  Sliders,
  Bell,
  Send,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  Save,
  Copy,
  ShieldAlert,
  Database,
  Plus,
  Trash2,
  Play,
  Download,
  FileText,
  RefreshCw,
} from 'lucide-react';
import { PublicConfig } from '../types/dashboard';
import { AlertHistoryItem, AlertRule, DailyBriefResponse } from '../types/analytics';
import {
  fetchDailyBrief,
  getQuantTearsheetUrl,
  sendTestNotification,
  updateRuntimeConfig,
} from '../lib/analyticsApi';
import {
  createAlertRuleApi,
  deleteAlertRuleApi,
  evaluateAlertRulesApi,
  fetchAlertHistory,
  fetchAlertRules,
  fetchSymbolBackfillStatus,
  removeTickerFromUniverseApi,
  toggleAlertRuleApi,
  triggerSymbolBackfillApi,
  updateTickerSectorApi,
} from '../lib/workspaceApi';
import { useLanguage } from './LanguageProvider';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  config: PublicConfig | null;
  onConfigUpdated: (newConfig: PublicConfig) => void;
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

export const SettingsModal: React.FC<SettingsModalProps> = ({
  isOpen,
  onClose,
  config,
  onConfigUpdated,
}) => {
  const { isZh, locale, t } = useLanguage();
  const [tab, setTab] = useState<'thresholds' | 'rules' | 'universe' | 'notifications'>('thresholds');

  // Threshold states
  const [scoreMethod, setScoreMethod] = useState<'52w_rank' | 'cross_sectional_percentile'>('52w_rank');
  const [scoreLowMax, setScoreLowMax] = useState(25);
  const [scoreHighMin, setScoreHighMin] = useState(80);
  const [ivLowMax, setIvLowMax] = useState(30);
  const [ivHighMin, setIvHighMin] = useState(60);
  const [alertSkewHigh, setAlertSkewHigh] = useState(90);
  const [alertSkewLow, setAlertSkewLow] = useState(10);
  const [alertIvHigh, setAlertIvHigh] = useState(80);
  const [alertCdsWidening, setAlertCdsWidening] = useState(15);
  const [alertLiqStress, setAlertLiqStress] = useState(60);
  const [alertSofrIorb, setAlertSofrIorb] = useState(8);
  const [alertSrfB, setAlertSrfB] = useState(1);

  // Notification states
  const [webhookUrl, setWebhookUrl] = useState('');
  const [clearWebhook, setClearWebhook] = useState(false);
  const [webhookFormat, setWebhookFormat] = useState<'auto' | 'discord' | 'slack' | 'feishu' | 'dingtalk' | 'generic'>('auto');
  const [desktopEnabled, setDesktopEnabled] = useState(false);
  const [onAutoSync, setOnAutoSync] = useState(true);

  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);
  const [brief, setBrief] = useState<DailyBriefResponse | null>(null);
  const [loadingBrief, setLoadingBrief] = useState(false);

  // Custom Alert Rules & History
  const [rules, setRules] = useState<AlertRule[]>([]);
  const [alertHistory, setAlertHistory] = useState<AlertHistoryItem[]>([]);
  const [ruleName, setRuleName] = useState('');
  const [ruleScope, setRuleScope] = useState<'universe' | 'watchlist' | 'symbol' | 'cds' | 'liquidity'>('watchlist');
  const [ruleTarget, setRuleTarget] = useState('');
  const [ruleMetric, setRuleMetric] = useState('vrp_vol_points');
  const [ruleOp, setRuleOp] = useState<'>=' | '>' | '<=' | '<'>('>=');
  const [ruleThreshold, setRuleThreshold] = useState('5');
  const [ruleSeverity, setRuleSeverity] = useState<'info' | 'warning' | 'critical'>('warning');
  const [evaluatingRules, setEvaluatingRules] = useState(false);

  // Universe & Targeted Backfill
  const [uniFilter, setUniFilter] = useState('');
  const [backfillMap, setBackfillMap] = useState<Record<string, any>>({});

  useEffect(() => {
    if (!isOpen || !config) return;
    setScoreMethod(config.skew_score_method || '52w_rank');
    setScoreLowMax(config.score_thresholds?.low_max ?? 25);
    setScoreHighMin(config.score_thresholds?.high_min ?? 80);
    setIvLowMax(config.iv_rank_thresholds?.low_max ?? 30);
    setIvHighMin(config.iv_rank_thresholds?.high_min ?? 60);
    setAlertSkewHigh(config.alerts?.skew_high ?? 90);
    setAlertSkewLow(config.alerts?.skew_low ?? 10);
    setAlertIvHigh(config.alerts?.iv_high ?? 80);
    setAlertCdsWidening(config.alerts?.cds_widening_bps ?? 15);
    setAlertLiqStress(config.alerts?.liquidity_stress ?? 60);
    setAlertSofrIorb(config.alerts?.sofr_iorb_bps ?? 8);
    setAlertSrfB(config.alerts?.srf_billions ?? 1);
    setWebhookUrl('');
    setClearWebhook(false);
    setWebhookFormat((config.notifications?.webhook_format as any) || 'auto');
    setDesktopEnabled(Boolean(config.notifications?.desktop_enabled));
    setOnAutoSync(config.notifications?.on_auto_sync ?? true);
  }, [isOpen, config]);

  useEffect(() => {
    if (isOpen) setFeedback(null);
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    if (tab === 'notifications') {
      setLoadingBrief(true);
      fetchDailyBrief()
        .then(setBrief)
        .catch(() => {})
        .finally(() => setLoadingBrief(false));
    } else if (tab === 'rules') {
      fetchAlertRules().then(setRules).catch(() => {});
      fetchAlertHistory(30).then(setAlertHistory).catch(() => {});
    } else if (tab === 'universe') {
      fetchSymbolBackfillStatus().then((m) => setBackfillMap(m || {})).catch(() => {});
    }
  }, [isOpen, tab]);

  if (!isOpen) return null;

  const handleSave = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      const res = await updateRuntimeConfig({
        skew_score_method: scoreMethod,
        score_low_max: scoreLowMax,
        score_high_min: scoreHighMin,
        iv_rank_low_max: ivLowMax,
        iv_rank_high_min: ivHighMin,
        alert_skew_high: alertSkewHigh,
        alert_skew_low: alertSkewLow,
        alert_iv_high: alertIvHigh,
        alert_cds_widening_bps: alertCdsWidening,
        alert_liquidity_stress: alertLiqStress,
        alert_sofr_iorb_bps: alertSofrIorb,
        alert_srf_billions: alertSrfB,
        notification_webhook_url: webhookUrl.trim() || undefined,
        clear_webhook_url: clearWebhook,
        notification_webhook_format: webhookFormat,
        notification_desktop_enabled: desktopEnabled,
        notification_on_auto_sync: onAutoSync,
      });
      onConfigUpdated(res.config);
      setWebhookUrl('');
      setClearWebhook(false);
      setFeedback({
        ok: true,
        text: t('已保存，新口径即时生效。重启时环境变量优先。', 'Saved and applied. Environment overrides take precedence on restart.'),
      });
    } catch (err: any) {
      setFeedback({ ok: false, text: err?.message || t('保存配置失败。', 'Failed to save settings.') });
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (channel: 'webhook' | 'desktop') => {
    setTesting(true);
    setFeedback(null);
    try {
      const res = await sendTestNotification({
        channel,
        ...(channel === 'webhook' && { webhook_url: webhookUrl.trim() || undefined, webhook_format: webhookFormat }),
      });
      const first = res.deliveries?.[0];
      setFeedback({
        ok: Boolean(first?.sent),
        text: first ? `${first.channel}: ${first.detail}` : t('通知测试已完成。', 'Notification test completed.'),
      });
    } catch (err: any) {
      setFeedback({ ok: false, text: err?.message || t('通知测试失败。', 'Notification test failed.') });
    } finally {
      setTesting(false);
    }
  };

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ruleName.trim() || !ruleThreshold.trim()) return;
    try {
      const created = await createAlertRuleApi({
        name: ruleName.trim(),
        scope: ruleScope,
        target: ruleTarget.trim() || null,
        metric: ruleMetric,
        operator: ruleOp,
        threshold: Number(ruleThreshold),
        severity: ruleSeverity,
      });
      setRules((prev) => [created, ...prev]);
      setRuleName('');
      setFeedback({ ok: true, text: t('自定义告警规则已保存至 SQLite。', 'Custom alert rule saved to SQLite.') });
    } catch (err: any) {
      setFeedback({ ok: false, text: err?.message || 'Failed creating alert rule' });
    }
  };

  const handleEvaluateRules = async () => {
    setEvaluatingRules(true);
    try {
      const res = await evaluateAlertRulesApi(true);
      const hist = await fetchAlertHistory(30);
      setAlertHistory(hist);
      setFeedback({
        ok: true,
        text: t(`规则评估完成：命中 ${res.count} 条告警并记录历史。`, `Rule evaluation completed: ${res.count} hit(s) logged.`),
      });
    } catch (err: any) {
      setFeedback({ ok: false, text: err?.message || 'Rule evaluation failed' });
    } finally {
      setEvaluatingRules(false);
    }
  };

  const handleTriggerBackfill = async (sym: string) => {
    try {
      const job = await triggerSymbolBackfillApi(sym, 180);
      setBackfillMap((prev) => ({ ...prev, [sym]: job }));
      setFeedback({
        ok: true,
        text: t(`已启动 ${sym} 近 180 天历史定向回填任务。`, `Started targeted 180D history backfill for ${sym}.`),
      });
    } catch (err: any) {
      setFeedback({ ok: false, text: err?.message || 'Backfill trigger failed' });
    }
  };

  const handleRemoveTicker = async (sym: string) => {
    if (!config) return;
    try {
      await removeTickerFromUniverseApi(sym);
      const updated = { ...config, tickers: config.tickers.filter((x) => x !== sym) };
      onConfigUpdated(updated);
      setFeedback({ ok: true, text: t(`已从资产池移除 ${sym}。`, `Removed ${sym} from configured universe.`) });
    } catch (err: any) {
      setFeedback({ ok: false, text: err?.message || 'Remove failed' });
    }
  };

  const handleChangeSector = async (sym: string, sector: string) => {
    if (!config) return;
    try {
      const res = await updateTickerSectorApi(sym, sector);
      const updated = {
        ...config,
        ticker_metadata: {
          ...config.ticker_metadata,
          [sym]: { sector: res.sector, label: res.label },
        },
      };
      onConfigUpdated(updated);
    } catch (err: any) {
      setFeedback({ ok: false, text: err?.message || 'Update sector failed' });
    }
  };

  const briefText = brief ? (isZh && brief.summary_text_zh ? brief.summary_text_zh : brief.summary_text) : '';
  const filteredUniverse = (config?.tickers || []).filter((s) =>
    !uniFilter.trim() || s.toUpperCase().includes(uniFilter.trim().toUpperCase())
  );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t('终端配置与每日告警', 'Runtime Settings and Notifications')}
      onClick={onClose}
      className="fixed inset-0 z-50 bg-slate-900/55 dark:bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-3xl rounded-xl bg-white dark:bg-[#090e1a] border border-terminal-border shadow-2xl overflow-hidden font-mono flex flex-col max-h-[90vh]"
      >
        <div className="px-5 py-4 border-b border-terminal-border flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Sliders className="w-4 h-4 text-sky-600 dark:text-sky-400" />
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 dark:text-white">
              {t('终端配置 · 自定义告警规则 · 资产池管理', 'Terminal Settings · Custom Alert Rules · Universe Manager')}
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

        {/* 4 Tabs */}
        <div className="px-5 pt-3 flex flex-wrap items-center gap-1.5 border-b border-terminal-border bg-slate-50/70 dark:bg-[#070b14]">
          {[
            { id: 'thresholds', icon: <Sliders className="w-3.5 h-3.5" />, zh: '评分与三支柱阈值', en: 'Thresholds' },
            { id: 'rules', icon: <ShieldAlert className="w-3.5 h-3.5" />, zh: '自定义告警规则', en: 'Custom Rules' },
            { id: 'universe', icon: <Database className="w-3.5 h-3.5" />, zh: '资产池与单股回填', en: 'Universe & Backfill' },
            { id: 'notifications', icon: <Bell className="w-3.5 h-3.5" />, zh: '推送与研报导出', en: 'Alerts & Tearsheet' },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id as any)}
              className={`px-3 py-2 text-xs font-bold border-b-2 transition-colors flex items-center gap-1.5 ${
                tab === item.id
                  ? 'border-sky-500 text-sky-700 dark:text-sky-300'
                  : 'border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              {item.icon}
              {isZh ? item.zh : item.en}
            </button>
          ))}
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-xs flex-1">
          {tab === 'thresholds' && (
            <>
              <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2">
                <label className="block text-[11px] uppercase tracking-wider text-slate-500 font-bold">
                  {t('偏度评分方法论', 'Skew Scoring Methodology')}
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setScoreMethod('52w_rank')}
                    className={`p-2.5 rounded-lg border text-left transition-colors ${
                      scoreMethod === '52w_rank'
                        ? 'bg-sky-50 dark:bg-sky-950/50 border-sky-500 text-sky-800 dark:text-sky-200'
                        : 'bg-white dark:bg-[#070b14] border-terminal-border text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    <div className="font-bold">{t('52 周极差排名', '52W Min-Max Rank')}</div>
                    <div className="text-[11px] opacity-80 mt-0.5">
                      {t('按个股近 365 日高低值计算，冷启动使用校准基准', 'Trailing 365D range per ticker with cold-start baselines')}
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => setScoreMethod('cross_sectional_percentile')}
                    className={`p-2.5 rounded-lg border text-left transition-colors ${
                      scoreMethod === 'cross_sectional_percentile'
                        ? 'bg-sky-50 dark:bg-sky-950/50 border-sky-500 text-sky-800 dark:text-sky-200'
                        : 'bg-white dark:bg-[#070b14] border-terminal-border text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    <div className="font-bold">{t('全池截面百分位', 'Cross-Sectional Percentile')}</div>
                    <div className="text-[11px] opacity-80 mt-0.5">
                      {t('同日有效标的并列取平均名次，市场广度独立计算', 'Average ranks on the same day. Market breadth is independent.')}
                    </div>
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2.5">
                  <div className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">
                    {t('3×3 象限划分阈值', '3×3 Regime Cutoffs')}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('低偏度上限 ≤', 'Skew Low ≤')}</span>
                      <input type="number" value={scoreLowMax} onChange={(e) => setScoreLowMax(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('高偏度下限 ≥', 'Skew High ≥')}</span>
                      <input type="number" value={scoreHighMin} onChange={(e) => setScoreHighMin(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('低 IV 分位 <', 'IV Rank Low <')}</span>
                      <input type="number" value={ivLowMax} onChange={(e) => setIvLowMax(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('高 IV 分位 ≥', 'IV Rank High ≥')}</span>
                      <input type="number" value={ivHighMin} onChange={(e) => setIvHighMin(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                  </div>
                </div>

                <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2.5">
                  <div className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">
                    {t('期权 / CDS / 流动性预警阈值', 'Options / CDS / Liquidity Alerts')}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('高偏度 ≥', 'Skew ≥')}</span>
                      <input type="number" value={alertSkewHigh} onChange={(e) => setAlertSkewHigh(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('低偏度 ≤', 'Skew ≤')}</span>
                      <input type="number" value={alertSkewLow} onChange={(e) => setAlertSkewLow(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('高 IVR ≥', 'IVR ≥')}</span>
                      <input type="number" value={alertIvHigh} onChange={(e) => setAlertIvHigh(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('CDS 5D +bp ≥', 'CDS 5D +bp ≥')}</span>
                      <input type="number" value={alertCdsWidening} onChange={(e) => setAlertCdsWidening(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('流动性压力 ≥', 'Liq Stress ≥')}</span>
                      <input type="number" value={alertLiqStress} onChange={(e) => setAlertLiqStress(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-slate-500">{t('SOFR-IORB ≥ bp', 'SOFR-IORB ≥ bp')}</span>
                      <input type="number" value={alertSofrIorb} onChange={(e) => setAlertSofrIorb(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                    <label className="space-y-1 col-span-2">
                      <span className="text-[11px] text-slate-500">{t('SRF 单日启用告警 ≥ ($B)', 'SRF Daily Take-up Alert ≥ ($B)')}</span>
                      <input type="number" step="0.5" value={alertSrfB} onChange={(e) => setAlertSrfB(Number(e.target.value))} className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white" />
                    </label>
                  </div>
                </div>
              </div>
            </>
          )}

          {tab === 'rules' && (
            <div className="space-y-4">
              <form onSubmit={handleCreateRule} className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2.5">
                <div className="text-[11px] font-bold uppercase text-slate-500">
                  {t('新建 SQLite 持久化自定义规则', 'Create Persisted Custom Alert Rule')}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <input
                    type="text"
                    required
                    value={ruleName}
                    onChange={(e) => setRuleName(e.target.value)}
                    placeholder={t('规则名称 (如: 自选高VRP卖波)', 'Rule name (e.g. Watchlist Rich VRP)')}
                    className="sm:col-span-2 px-2.5 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white"
                  />
                  <select
                    value={ruleSeverity}
                    onChange={(e) => setRuleSeverity(e.target.value as any)}
                    className="px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-800 dark:text-slate-200"
                  >
                    <option value="info">INFO</option>
                    <option value="warning">WARNING</option>
                    <option value="critical">CRITICAL</option>
                  </select>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                  <select value={ruleScope} onChange={(e) => setRuleScope(e.target.value as any)} className="px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border">
                    <option value="watchlist">{t('自选股', 'Watchlist')}</option>
                    <option value="universe">{t('全市场池', 'Universe')}</option>
                    <option value="symbol">{t('指定个股', 'Symbol')}</option>
                    <option value="cds">5Y CDS</option>
                    <option value="liquidity">{t('流动性指标', 'Liquidity')}</option>
                  </select>
                  <input
                    type="text"
                    value={ruleTarget}
                    onChange={(e) => setRuleTarget(e.target.value)}
                    placeholder={ruleScope === 'liquidity' ? 'composite_stress / sofr_iorb' : t('目标 (可留空)', 'Target (optional)')}
                    className="px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border"
                  />
                  <select value={ruleMetric} onChange={(e) => setRuleMetric(e.target.value)} className="px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border">
                    <option value="vrp_vol_points">VRP (vol)</option>
                    <option value="skew_score">Skew Rank</option>
                    <option value="iv_rank">IV Rank</option>
                    <option value="term_slope_30_90">Term Slope 30-90</option>
                    <option value="cds_5y_bps">CDS 5Y (bps)</option>
                    <option value="cds_change_5d_bps">CDS 5D Δ (bps)</option>
                    <option value="composite_stress">Liquidity Stress</option>
                    <option value="indicator_value">Liquidity Value</option>
                  </select>
                  <div className="flex gap-1">
                    <select value={ruleOp} onChange={(e) => setRuleOp(e.target.value as any)} className="px-1.5 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border">
                      <option value=">=">≥</option>
                      <option value=">">&gt;</option>
                      <option value="<=">≤</option>
                      <option value="<">&lt;</option>
                    </select>
                    <input
                      type="number"
                      step="any"
                      required
                      value={ruleThreshold}
                      onChange={(e) => setRuleThreshold(e.target.value)}
                      className="w-full px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border"
                    />
                  </div>
                  <button type="submit" className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-bold flex items-center justify-center gap-1">
                    <Plus className="w-3.5 h-3.5" />
                    {t('添加规则', 'Add Rule')}
                  </button>
                </div>
              </form>

              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase text-slate-500">
                  {t(`已配置规则 (${rules.length})`, `Configured Rules (${rules.length})`)}
                </span>
                <button
                  type="button"
                  disabled={evaluatingRules}
                  onClick={handleEvaluateRules}
                  className="px-2.5 py-1 rounded bg-emerald-600/15 hover:bg-emerald-600/25 border border-emerald-500/40 text-emerald-700 dark:text-emerald-300 font-bold flex items-center gap-1"
                >
                  {evaluatingRules ? <Loader2 className="w-3 h-3 animate-spin" /> : <Play className="w-3 h-3" />}
                  {t('立即评估所有规则', 'Evaluate Now')}
                </button>
              </div>

              <div className="space-y-1.5 max-h-40 overflow-y-auto">
                {rules.length === 0 ? (
                  <div className="text-slate-500 text-center py-3">{t('暂无自定义规则。', 'No custom alert rules yet.')}</div>
                ) : (
                  rules.map((r) => (
                    <div key={r.id} className="flex items-center justify-between px-3 py-2 rounded bg-slate-50 dark:bg-[#0d1424] border border-terminal-border">
                      <div>
                        <span className="font-bold text-slate-900 dark:text-white">{r.name}</span>
                        <span className="ml-2 text-[11px] text-slate-500">
                          [{r.scope}{r.target ? `:${r.target}` : ''}] {r.metric} {r.operator} {r.threshold}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={r.enabled}
                          onChange={(e) => {
                            toggleAlertRuleApi(r.id, e.target.checked)
                              .then((u) => setRules((prev) => prev.map((x) => (x.id === u.id ? u : x))))
                              .catch(() => {});
                          }}
                        />
                        <button
                          type="button"
                          onClick={() => {
                            deleteAlertRuleApi(r.id)
                              .then(() => setRules((prev) => prev.filter((x) => x.id !== r.id)))
                              .catch(() => {});
                          }}
                          className="text-rose-500 hover:text-rose-400 p-1"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>

              {alertHistory.length > 0 && (
                <div className="p-3 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-1.5">
                  <div className="text-[11px] font-bold uppercase text-slate-500">
                    {t('最近告警触发记录 (Alert History)', 'Recent Alert History')}
                  </div>
                  <div className="max-h-32 overflow-y-auto space-y-1 text-[11px]">
                    {alertHistory.map((h) => (
                      <div key={h.id} className="flex items-center justify-between gap-2 text-slate-700 dark:text-slate-300">
                        <span className="truncate">
                          <strong className="text-amber-600 dark:text-amber-400">[{h.target}]</strong> {h.rule_name}: {h.metric_summary}
                        </span>
                        <span className="text-[10px] text-slate-500 shrink-0">{h.valuation_date || ''}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === 'universe' && (
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <input
                  type="text"
                  value={uniFilter}
                  onChange={(e) => setUniFilter(e.target.value)}
                  placeholder={t('搜索资产池代码 (如 NVDA)...', 'Filter configured universe...')}
                  className="flex-1 px-3 py-1.5 rounded bg-slate-50 dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white"
                />
                <span className="text-slate-500 text-[11px]">
                  {t(`共 ${config?.tickers?.length || 0} 只标的`, `${config?.tickers?.length || 0} tickers`)}
                </span>
              </div>
              <div className="max-h-72 overflow-y-auto border border-terminal-border rounded-lg divide-y divide-terminal-border">
                {filteredUniverse.map((sym) => {
                  const sec = config?.ticker_metadata?.[sym]?.sector || 'other';
                  const bf = backfillMap[sym];
                  return (
                    <div key={sym} className="px-3 py-2 flex flex-wrap items-center justify-between gap-2 bg-white dark:bg-[#080d19]">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-900 dark:text-white w-16">{sym}</span>
                        <select
                          value={sec}
                          onChange={(e) => handleChangeSector(sym, e.target.value)}
                          className="px-2 py-0.5 rounded text-[11px] bg-slate-50 dark:bg-[#0d1424] border border-terminal-border text-slate-700 dark:text-slate-300"
                        >
                          {SECTORS.map((s) => (
                            <option key={s.id} value={s.id}>{s.label}</option>
                          ))}
                        </select>
                        {bf && bf.status !== 'idle' && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-sky-100 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300">
                            {bf.status === 'running' ? `${bf.completed}/${bf.total}` : bf.message}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleTriggerBackfill(sym)}
                          className="px-2 py-1 rounded text-[10px] font-bold bg-sky-600/15 hover:bg-sky-600/25 border border-sky-500/40 text-sky-700 dark:text-sky-300 flex items-center gap-1"
                        >
                          <RefreshCw className="w-3 h-3" />
                          {t('180D回填', '180D Backfill')}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRemoveTicker(sym)}
                          className="p-1 rounded text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                          title={t('移出资产池', 'Remove from Universe')}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {tab === 'notifications' && (
            <>
              <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">
                    {t('Webhook 推送通道 (Discord / Slack / 飞书 / 钉钉 / 通用)', 'Webhook Channel (Discord / Slack / Feishu / DingTalk / Generic)')}
                  </span>
                  {config?.notifications?.webhook_configured && (
                    <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300">
                      {t('已配置', 'Configured')} ({config.notifications.webhook_masked})
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                  <input
                    type="password"
                    value={webhookUrl}
                    onChange={(e) => {
                      setWebhookUrl(e.target.value);
                      setClearWebhook(false);
                    }}
                    placeholder={
                      config?.notifications?.webhook_configured
                        ? t('输入新的 Webhook 地址以替换...', 'Enter new webhook URL to replace...')
                        : t('输入 Slack / Discord / 飞书 / 钉钉 Webhook 地址', 'https://hooks.slack.com/... or Discord/Feishu URL')
                    }
                    className="sm:col-span-3 px-2.5 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-900 dark:text-white"
                  />
                  <select
                    value={webhookFormat}
                    onChange={(e) => setWebhookFormat(e.target.value as any)}
                    className="px-2 py-1.5 rounded bg-white dark:bg-[#060b16] border border-terminal-border text-slate-800 dark:text-slate-200"
                  >
                    <option value="auto">{t('自动识别', 'Auto Detect')}</option>
                    <option value="discord">Discord</option>
                    <option value="slack">Slack</option>
                    <option value="feishu">{t('飞书 / Lark', 'Feishu / Lark')}</option>
                    <option value="dingtalk">{t('钉钉', 'DingTalk')}</option>
                    <option value="generic">{t('通用 JSON', 'Generic JSON')}</option>
                  </select>
                </div>

                <div className="flex flex-wrap items-center gap-4 pt-1">
                  <label className="flex items-center gap-2 cursor-pointer text-slate-700 dark:text-slate-300">
                    <input type="checkbox" checked={desktopEnabled} onChange={(e) => setDesktopEnabled(e.target.checked)} />
                    <span>{t('启用桌面通知（macOS 应用请先点击测试授权）', 'Enable desktop notifications (test first to authorize on macOS)')}</span>
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer text-slate-700 dark:text-slate-300">
                    <input type="checkbox" checked={onAutoSync} onChange={(e) => setOnAutoSync(e.target.checked)} />
                    <span>{t('每日三支柱同步后自动推送', 'Auto-send after 3-Pillar Sync')}</span>
                  </label>
                  {config?.notifications?.webhook_configured && (
                    <label className="flex items-center gap-1.5 cursor-pointer text-rose-600 dark:text-rose-400">
                      <input type="checkbox" checked={clearWebhook} onChange={(e) => setClearWebhook(e.target.checked)} />
                      <span>{t('清除 Webhook', 'Clear Webhook')}</span>
                    </label>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button type="button" disabled={testing} onClick={() => handleTest('webhook')} className="px-3 py-1.5 rounded bg-sky-600/15 hover:bg-sky-600/25 border border-sky-500/40 text-sky-700 dark:text-sky-300 font-semibold flex items-center gap-1.5">
                    {testing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                    {t('测试 Webhook', 'Test Webhook')}
                  </button>
                  <button type="button" disabled={testing} onClick={() => handleTest('desktop')} className="px-3 py-1.5 rounded bg-amber-600/15 hover:bg-amber-600/25 border border-amber-500/40 text-amber-700 dark:text-amber-300 font-semibold flex items-center gap-1.5">
                    <Bell className="w-3.5 h-3.5" />
                    {t('测试桌面通知', 'Test desktop notification')}
                  </button>
                  <a
                    href={getQuantTearsheetUrl('markdown', locale)}
                    download="daily_quant_tearsheet.md"
                    className="px-3 py-1.5 rounded bg-emerald-600/15 hover:bg-emerald-600/25 border border-emerald-500/40 text-emerald-700 dark:text-emerald-300 font-semibold flex items-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" />
                    {t('导出 Markdown 研报', 'Export MD Tearsheet')}
                  </a>
                  <a
                    href={getQuantTearsheetUrl('html', locale)}
                    target="_blank"
                    rel="noreferrer"
                    className="px-3 py-1.5 rounded bg-purple-600/15 hover:bg-purple-600/25 border border-purple-500/40 text-purple-700 dark:text-purple-300 font-semibold flex items-center gap-1.5"
                  >
                    <FileText className="w-3.5 h-3.5" />
                    {t('打印 / PDF 研报', 'Print / PDF Tearsheet')}
                  </a>
                </div>
              </div>

              {/* Daily EOD Brief Preview */}
              <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-[#0d1424] border border-terminal-border space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] uppercase tracking-wider text-slate-500 font-bold">
                    {t('三支柱每日收盘简报预览', 'Three-Pillar Daily EOD Brief Preview')}
                  </span>
                  {brief && (
                    <button
                      type="button"
                      onClick={() => navigator.clipboard?.writeText(briefText)}
                      className="text-[11px] px-2 py-0.5 rounded bg-white dark:bg-slate-900 border border-terminal-border text-slate-600 dark:text-slate-300 hover:border-sky-500 flex items-center gap-1"
                    >
                      <Copy className="w-3 h-3" />
                      {t('复制文本', 'Copy Text')}
                    </button>
                  )}
                </div>
                {loadingBrief ? (
                  <div className="py-4 text-center text-slate-500">{t('正在生成每日收盘简报...', 'Building daily EOD brief...')}</div>
                ) : brief ? (
                  <pre className="p-3 rounded bg-white dark:bg-[#060b16] border border-slate-200 dark:border-slate-800 text-[11px] text-slate-700 dark:text-slate-300 whitespace-pre-wrap leading-relaxed">
                    {briefText}
                  </pre>
                ) : (
                  <div className="text-slate-500">{t('暂无每日简报数据。', 'No EOD brief data available.')}</div>
                )}
              </div>
            </>
          )}

          {feedback && (
            <div role="status"
              className={`p-3 rounded-lg border flex items-center gap-2 ${
                feedback.ok
                  ? 'bg-emerald-50 dark:bg-emerald-950/35 border-emerald-300 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300'
                  : 'bg-rose-50 dark:bg-rose-950/35 border-rose-300 dark:border-rose-800 text-rose-700 dark:text-rose-300'
              }`}
            >
              {feedback.ok ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
              <span>{feedback.text}</span>
            </div>
          )}
        </div>

        <div className="px-5 py-3.5 border-t border-terminal-border flex items-center justify-between bg-slate-50/70 dark:bg-[#070b14]">
          <span className="text-[11px] text-slate-500">
            {t('API 密钥严格保存在服务端 .env 文件中，永不暴露至浏览器端。', 'API keys remain strictly server-side in .env (never exposed to browser).')}
          </span>
          <div className="flex items-center gap-2">
            <button type="button" onClick={onClose} className="px-3.5 py-1.5 rounded bg-white dark:bg-slate-900 border border-terminal-border text-slate-700 dark:text-slate-300 text-xs">
              {t('关闭', 'Close')}
            </button>
            {(tab === 'thresholds' || tab === 'notifications') && (
              <button
                type="button"
                disabled={saving}
                onClick={handleSave}
                className="px-4 py-1.5 rounded bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white font-semibold text-xs flex items-center gap-1.5"
              >
                {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                {t('保存修改', 'Save Changes')}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
