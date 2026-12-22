import React, { useEffect } from 'react';
import { X, BookOpen, CheckCircle2, AlertCircle } from 'lucide-react';
import { PublicConfig } from '../types/dashboard';
import { useLanguage } from './LanguageProvider';

interface MethodologyModalProps {
  isOpen: boolean;
  onClose: () => void;
  config?: PublicConfig | null;
}

export const MethodologyModal: React.FC<MethodologyModalProps> = ({ isOpen, onClose, config }) => {
  const { isZh, t } = useLanguage();
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const minMid = config?.quote_filters?.min_option_mid ?? 0.1;
  const maxSpread = config?.quote_filters?.max_relative_spread ?? 0.5;
  const targetDte = config?.target_dte ?? 30;
  const minDte = config?.min_dte ?? 21;
  const maxDte = config?.max_dte ?? 45;
  const maxDeltaDist = config?.max_delta_distance ?? 0.08;
  const maxBracketWidth = config?.max_delta_bracket_width ?? 0.25;
  const scoreMethod = config?.skew_score_method ?? '52w_rank';

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t('量化方法论与公式说明', 'Quantitative Methodology & Formulation')}
      onClick={onClose}
      className="fixed inset-0 z-50 overflow-y-auto bg-slate-900/50 dark:bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-3xl bg-white dark:bg-[#090e1a] border border-terminal-border rounded-xl shadow-2xl overflow-hidden font-mono text-xs text-slate-700 dark:text-slate-300"
      >
        <div className="p-5 border-b border-terminal-border flex justify-between items-center bg-slate-50 dark:bg-[#0c1424]">
          <div className="flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-sky-600 dark:text-sky-400" />
            <h2 className="text-base font-bold text-slate-900 dark:text-white uppercase tracking-wider">
              {t('量化方法论与定价公式说明', 'Quantitative Methodology & Formulation')}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t('关闭弹窗', 'Close modal')}
            className="p-1 rounded text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-5 max-h-[80vh] overflow-y-auto">
          <div className="space-y-2">
            <h3 className="text-sm font-bold text-sky-700 dark:text-sky-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-sky-600 dark:text-sky-500" />
              {t('1. 市场数据源与 1 日延迟口径', '1. Market Data Source & 1-Day Delay')}
            </h3>
            {isZh ? (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                期权行情源自 <strong className="text-slate-900 dark:text-slate-200">THETADATA FREE EOD</strong>。在免费模式下绝不请求官方 Greeks、持仓量（Open Interest）或盘中实时快照。
                所有报价严格为 <strong className="text-amber-700 dark:text-amber-400">1-DAY DELAYED（延迟1日收盘 EOD）</strong>，目标锁定 [{minDte}, {maxDte}] 天区间内最接近 {targetDte} DTE 的到期合约（日频到期 ETF 优先标准周五到期日）。
              </p>
            ) : (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                Data is sourced from <strong className="text-slate-900 dark:text-slate-200">ThetaData Free EOD</strong>. Under
                the Free tier, official Greeks, Open Interest, and intraday snapshots are never queried.
                All quotes are strictly <strong className="text-amber-700 dark:text-amber-400">1-day delayed EOD</strong>,
                targeting expirations closest to {targetDte} DTE within [{minDte}, {maxDte}] days (prioritizing standard Friday expirations on daily-expiry ETFs).
              </p>
            )}
          </div>

          <div className="space-y-2">
            <h3 className="text-sm font-bold text-sky-700 dark:text-sky-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-sky-600 dark:text-sky-500" />
              {t('2. 严格 NBBO 中间价与报价质量过滤', '2. Strict NBBO Midpoint & Quote Quality Filter')}
            </h3>
            {isZh ? (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                期权价格严格按{' '}
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">(bid + ask) / 2</code>{' '}
                计算中间价，绝不回退至超出 <code className="text-slate-800 dark:text-slate-200">[bid, ask]</code> 范围的陈旧成交价。
                合约须满足 <code className="text-slate-800 dark:text-slate-200">ask &gt; 0</code>、{' '}
                <code className="text-slate-800 dark:text-slate-200">bid &ge; 0</code>、{' '}
                <code className="text-slate-800 dark:text-slate-200">bid &le; mid &le; ask</code>、{' '}
                <code className="text-slate-800 dark:text-slate-200">mid &ge; ${minMid.toFixed(2)}</code> 且{' '}
                <code className="text-slate-800 dark:text-slate-200">(ask - bid) / mid &le; {maxSpread.toFixed(2)}</code>。
              </p>
            ) : (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                Option midpoints are strictly computed as{' '}
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">(bid + ask) / 2</code>{' '}
                without falling back to stale trade closes outside <code className="text-slate-800 dark:text-slate-200">[bid, ask]</code>.
                Contracts must satisfy <code className="text-slate-800 dark:text-slate-200">ask &gt; 0</code>,{' '}
                <code className="text-slate-800 dark:text-slate-200">bid &ge; 0</code>,{' '}
                <code className="text-slate-800 dark:text-slate-200">bid &le; mid &le; ask</code>,{' '}
                <code className="text-slate-800 dark:text-slate-200">mid &ge; ${minMid.toFixed(2)}</code>, and{' '}
                <code className="text-slate-800 dark:text-slate-200">(ask - bid) / mid &le; {maxSpread.toFixed(2)}</code>.
              </p>
            )}
          </div>

          <div className="space-y-2">
            <h3 className="text-sm font-bold text-sky-700 dark:text-sky-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-sky-600 dark:text-sky-500" />
              {t('3. 合成远期价格与隐含持有成本 (Carry) 估算', '3. Synthetic Forward & Implied Carry Estimation')}
            </h3>
            {isZh ? (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                基于平值附近（±15% 现货区间内）的看涨看跌平价关系（Put-Call Parity）反推合成远期价格：{' '}
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">F_i = K_i + e^(rT) * (C_i - P_i)</code>，
                无风险利率采用美国财政部官方 <code className="text-slate-800 dark:text-slate-200">1M</code> 期限国债收益率。
                取中位数得到 <strong className="text-slate-900 dark:text-slate-200">隐含远期价 (F)</strong> 与隐含股息/持有率{' '}
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">q = r - ln(F / S) / T</code>，
                并对极端异常持有率（绝对值 &gt;50%）做安全限幅以防曲面畸变。
              </p>
            ) : (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                Synthetic forward prices are estimated via near-ATM Put-Call Parity (within ±15% of spot):{' '}
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">F_i = K_i + e^(rT) * (C_i - P_i)</code>{' '}
                using official U.S. Treasury par yields (<code className="text-slate-800 dark:text-slate-200">1M</code> tenor).
                A median estimator yields <strong className="text-slate-900 dark:text-slate-200">Implied Forward (F)</strong> and carry{' '}
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">q = r - ln(F / S) / T</code>,
                with extreme carry anomalies (&gt;50% abs) safely clamped to prevent surface distortion.
              </p>
            )}
          </div>

          <div className="space-y-2">
            <h3 className="text-sm font-bold text-sky-700 dark:text-sky-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-sky-600 dark:text-sky-500" />
              {t('4. 本地 BSM 隐波反演、25Δ 插值与期限结构', '4. Local BSM IV, 25Δ Interpolation & Term Structure')}
            </h3>
            {isZh ? (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                通过无套利边界校验后，使用 <code className="text-slate-800 dark:text-slate-200">scipy.optimize.brentq</code> 在本地反解隐含波动率（IV）。
                25Δ Put/Call IV 在相邻包络行权价之间线性插值（包络宽度上限{' '}
                <code className="text-slate-800 dark:text-slate-200">Δ width &le; {maxBracketWidth}</code>），否则回退至{' '}
                <code className="text-slate-800 dark:text-slate-200">±{maxDeltaDist} delta</code> 内最邻近行权价。
                同步解算 90D 平值隐波（60–120 DTE）以计算期限斜率{' '}
                <code className="text-slate-800 dark:text-slate-200">IV30 - IV90</code>（正值代表近端事件驱动倒挂）。
              </p>
            ) : (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                Implied Volatility is locally inverted via <code className="text-slate-800 dark:text-slate-200">scipy.optimize.brentq</code> after strict no-arbitrage bound validation.
                25Δ Put/Call IVs are linearly interpolated between bracketing strikes (capped at{' '}
                <code className="text-slate-800 dark:text-slate-200">Δ width &le; {maxBracketWidth}</code>), or fall back to the nearest strike within{' '}
                <code className="text-slate-800 dark:text-slate-200">±{maxDeltaDist} delta</code>.
                Optional 90D ATM IV (60–120 DTE) computes term structure slope{' '}
                <code className="text-slate-800 dark:text-slate-200">IV30 - IV90</code> (positive = near-term event backwardation).
              </p>
            )}
          </div>

          <div className="space-y-2">
            <h3 className="text-sm font-bold text-sky-700 dark:text-sky-400 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-sky-600 dark:text-sky-500" />
              {t('5. 原始看跌偏度、52 周极差排名与 IV Rank', '5. Raw Put Skew, 52W Min-Max Rank & IV Rank')}
            </h3>
            {isZh ? (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">原始看跌偏度 = 25Δ Put IV - 25Δ Call IV</code>{' '}
                （波动率点数 vol pts）。当前激活评分模式：{' '}
                <strong className="text-slate-900 dark:text-slate-200">
                  {scoreMethod === 'cross_sectional_percentile'
                    ? '全池截面百分位（均值秩次平分规则）'
                    : '个股滚动 52 周偏度极差排名 (0–100)'}
                </strong>。
                当 SQLite 历史库累积足够 365 日样本时，52W Skew Rank 与 52W IV Rank 均采用真实实证极值区间（<code className="text-slate-800 dark:text-slate-200">db_rolling_52w</code>），仅在冷启动期回退至校准基准。
              </p>
            ) : (
              <p className="text-slate-600 dark:text-slate-400 leading-relaxed pl-6">
                <code className="text-slate-800 dark:text-slate-200 bg-slate-100 dark:bg-slate-900 px-1 py-0.5 rounded">Raw Put Skew = 25Δ Put IV - 25Δ Call IV</code>{' '}
                (vol points). Active scoring mode:{' '}
                <strong className="text-slate-900 dark:text-slate-200">
                  {scoreMethod === 'cross_sectional_percentile'
                    ? 'Cross-Sectional Percentile (average-rank tie-breaking)'
                    : '52W Min-Max Rank (0–100)'}
                </strong>.
                When sufficient trailing 365-day observations exist in SQLite, both 52W Skew Rank and 52W IV Rank use real empirical database min/max bounds (<code className="text-slate-800 dark:text-slate-200">db_rolling_52w</code>), falling back to calibrated baselines only during cold start.
              </p>
            )}
          </div>

          <p className="pl-6 text-slate-500">{t(
            '截面百分位比较同日其他标的，52 周极差排名衡量个股在高低值间的位置。市场恐慌广度用个股此前历史百分位，并列计半，历史不足者剔除。组合定价依次使用合约中间价、同期限对数远期价内度插值、总方差期限插值，最后才用低置信度 ATM IV。严格模式关闭代理。',
            'Cross-Sectional Percentile ranks peers on a date. 52W Min-Max Rank locates a ticker within its range. Market Fear Breadth uses prior Historical Percentiles with half weight on ties and excludes short histories. Portfolio marks prefer quoted mids, then log-forward smile and total variance interpolation. Strict mode disables low-confidence ATM proxies.'
          )}</p>
          <div className="p-4 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-300 dark:border-amber-800/60 flex items-start gap-3 text-amber-900 dark:text-amber-300">
            <AlertCircle className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
            <div>
              <strong className="font-semibold block mb-1">
                {t('美式期权近似说明：', 'American Option Approximation Caveat:')}
              </strong>
              {t(
                '美股个股与 ETF 期权包含美式提前行权权利。基于 Put-Call Parity 隐含持有成本的欧式 Black-Scholes-Merton 模型属于本地量化近似估算，并非交易所或 ThetaData Standard 官方 Greeks。',
                'US equity and ETF options carry American early-exercise rights. European Black-Scholes-Merton with put-call parity carry is a local model approximation — not official exchange or ThetaData Standard Greeks.'
              )}
            </div>
          </div>
        </div>

        <div className="p-4 border-t border-terminal-border bg-slate-50 dark:bg-[#0c1424] flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 text-xs font-mono rounded bg-sky-600 hover:bg-sky-500 text-white transition-colors"
          >
            {t('关闭', 'Close')}
          </button>
        </div>
      </div>
    </div>
  );
};
