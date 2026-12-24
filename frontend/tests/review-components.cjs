// Run in Node with react-test-renderer matching the project's React version.
// Only layout, providers and HTTP responses are simulated. Recharts produces the SVG paths.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
const React = require('react');
const { act, create } = require('react-test-renderer');

for (const ext of ['.ts', '.tsx']) {
  require.extensions[ext] = (module, filename) => {
    const result = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
      fileName: filename,
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX,
        target: ts.ScriptTarget.ES2022, esModuleInterop: true },
    });
    module._compile(result.outputText, filename);
  };
}
function replaceModule(name, exports) {
  const filename = require.resolve(name);
  require.cache[filename] = { id: filename, filename, loaded: true, exports };
}
let zh = false, theme = 'dark';
replaceModule('../src/components/ThemeProvider', { useTheme: () => ({theme}) });
replaceModule('../src/components/LanguageProvider', {
  useLanguage: () => ({isZh: zh, locale: zh ? 'zh' : 'en', t: (cn, en) => zh ? cn : en}),
});
replaceModule('../src/components/MarketRefreshProvider', {
  useMarketRefresh: () => ({options: {revision: 1}, cds: {revision: 0}, liquidity: {revision: 0}}),
});
replaceModule('../src/components/TerminalNav', { useConfigRevision: () => 0 });
const charts = require('recharts');
replaceModule('recharts', {...charts, ResponsiveContainer: ({children}) =>
  React.cloneElement(children, {width: 760, height: 300})});
const { StrategySandboxPanel } = require('../src/components/StrategySandboxPanel');
const { PeerComparePanel } = require('../src/components/analytics/PeerComparePanel');
const { DispersionPanel } = require('../src/components/analytics/DispersionPanel');

// The tooltip registers a keyboard handler even when rendered without a DOM.
global.document = {addEventListener() {}, removeEventListener() {}};
const reply = (data, status=200) => Response.json(data, {status});
const render = async (component, props) => {
  let view;
  await act(async () => { view = create(React.createElement(component, props)); });
  return view;
};
const text = view => JSON.stringify(view.toJSON());
const paths = view => view.root.findAllByType('path')
  .filter(node => node.props.className?.includes('recharts-line-curve'));
const click = (view, name) => act(async () => {
  view.root.findAllByType('button').find(b => b.children.includes(name)).props.onClick();
});

test('sandbox clears amounts, chart and Greeks, ignores stale responses and handles old errors', async () => {
  const record = {symbol:'TEST', valuation_date:'2025-04-01', dte:30, status:'valid', provider:'MockProvider'};
  const success = {net_entry_usd:363.5, is_credit:false, breakevens:[], spot:150, days_elapsed:7,
    legs:[{label:'Test put', quantity:1, strike:165, dte:30, entry_price:3.635, price_source:'quote_midpoint',
      target_delta:-.25, actual_delta:-.246, iv:.46, bid:3.54, ask:3.73}],
    greeks_position:{delta_dollars:1234, vega_usd:11, theta_daily_usd:-3}, greeks:{gamma:1,vanna:1,volga:1},
    payoff_curve:[{spot:120,pnl_expiry_usd:100,pnl_t_usd:50},{spot:150,pnl_expiry_usd:-100,pnl_t_usd:-50}],
    pnl_matrix:[], spot_shocks_pct:[]};
  let resolveLate;
  global.fetch = async (_, req) => {
    const id = JSON.parse(req.body).template_id;
    if (id === 'calendar_spread') return reply({detail:{code:'missing_term_structure'}}, 422);
    if (id === 'short_strangle') return new Promise(resolve => { resolveLate = resolve; });
    if (id === 'iron_condor') return reply({detail:'Legacy quote failure'}, 422);
    return reply(success);
  };
  const view = await render(StrategySandboxPanel, {record});
  assert.match(text(view), /363.50/);
  assert.match(text(view), /3.635/);
  assert.match(text(view), /-0.2460/);
  assert.ok(paths(view).length);
  await click(view, 'Calendar Spread');
  assert.match(text(view), /No verified far expiry/);
  assert.doesNotMatch(text(view), /363.50|1234|3.635|Vega/);
  assert.equal(paths(view).length, 0);
  assert.equal(view.root.findAllByType('table').length, 0);
  await click(view, 'Short Strangle');
  await click(view, 'Calendar Spread');
  await act(async () => { resolveLate(reply(success)); });
  assert.match(text(view), /No verified far expiry/);
  assert.doesNotMatch(text(view), /363.50/);
  await click(view, 'Iron Condor');
  assert.match(text(view), /Legacy quote failure/);
  await click(view, 'Bear Put Spread');
  global.fetch = async () => reply({detail:{code:'missing_term_structure'}}, 422);
  zh = true;
  await act(async () => view.update(React.createElement(StrategySandboxPanel,
    {record: {...record, symbol:'OTHER', valuation_date:'2025-04-02'}})));
  assert.match(text(view), /缺少可核验的远月/);
  assert.doesNotMatch(text(view), /363.50|1234|3.635/);
  zh = false;
  view.unmount();
});

test('peer VRP curve breaks across null, keeping zero', async () => {
  const series = [2,0,null,1,3].map((v,i) => ({date:String(i), NVDA__vrp_vol:v}));
  global.fetch = async () => reply({series, latest:[]});
  const view = await render(PeerComparePanel, {availableTickers:['NVDA']});
  await act(async () => view.root.findByType('select').props.onChange({target:{value:'vrp_vol'}}));
  const curve = paths(view).find(p => p.props.d);
  assert.equal(curve.props.d.match(/M/g).length, 2);
  assert.doesNotMatch(curve.props.d, /NaN/);
  view.unmount();
});

test('correlation renders negative, zero and infeasible cards, signed axis and split SVG', async () => {
  const series = [-33.3,0,null,20,40].map((v,i) => ({date:String(i), qqq_mag7__corr_pct:v}));
  const baskets = [-33.3,0,null].map((v,i) => ({
    id:['qqq_mag7','spy_universe','soxx_semis'][i], title_en:'Basket', title_zh:'篮子',
    implied_correlation_pct:v, correlation_status:v == null ? 'infeasible' : 'valid',
    dispersion_vol_points:1.5, index_iv_pct:10, constituent_count:3,
  }));
  global.fetch = async () => reply({series, baskets, relative_rankings:[]});
  const view = await render(DispersionPanel);
  for (const fragment of ['-33.3%', '0.0%', 'N/A', 'cannot match']) assert.ok(text(view).includes(fragment));
  const curve = paths(view).find(p => p.props.d);
  assert.equal(curve.props.d.match(/M/g).length, 2);
  assert.ok(view.root.findAllByType('tspan').some(t => /^-\d+%$/.test(t.children.join(''))));
  const content = view.root.findByType(charts.Tooltip).props.content;
  for (const [value, expected] of [[-33.3,'-33.3%'], [0,'0.0%'], [null,'N/A']]) {
    const tip = create(content({active:true, label:'TEST', payload:[{value, name:'proxy', dataKey:'qqq_mag7__corr_pct'}]}));
    assert.ok(text(tip).includes(expected));
    tip.unmount();
  }
  view.unmount();
});

const { LeveragedFundsPanel } = require('../src/components/positioning/LeveragedFundsPanel');

test('incomplete CFTC weeks break the SVG and identify missing futures in both themes', async () => {
  const props = {contracts: [], defaultHistory: {}, reportMode: 'futures_only', lookbackDays: 365,
    onAssetFilterChange: () => {}, assetFilter: 'all'};
  const equityAggregate = [10, 0, null, -5, 6, null].map((value, i) => ({
    report_date: new Date(Date.UTC(2025, 0, 7 + 7*i)).toISOString().slice(0, 10),
    lev_funds_net_notional_b: value, lev_missing: value == null ? ['NQ'] : [], spx_price: 100+i,
  }));
  for (const cn of [false, true]) {
    zh = cn;
    theme = cn ? 'light' : 'dark';
    const view = await render(LeveragedFundsPanel, {...props, equityAggregate});
    assert.match(text(view), cn ? /3\/4，缺少 NQ/ : /3\/4, missing NQ/);
    assert.match(text(view), /N\/A/);
    const path = view.root.findAllByType('path').find(p => p.props.className?.includes('recharts-area-curve'));
    assert.equal(path.props.d.match(/M/g).length, 2);
    assert.doesNotMatch(path.props.d, /NaN/);
    const tip = view.root.findByType(charts.Tooltip).props;
    assert.equal(tip.filterNull, false);
    for (const [i, label] of [[2, 'N/A'], [1, '$0.00B']]) {
      const hover = create(tip.content({active:true, payload:[{payload:equityAggregate[i]}]}));
      assert.ok(text(hover).includes(label));
      if (i === 2) assert.match(text(hover), /NQ/);
      hover.unmount();
    }
    const missingWeek = equityAggregate.filter((_, i) => i !== 2);
    await act(async () => view.update(React.createElement(LeveragedFundsPanel, {...props, equityAggregate: missingWeek})));
    const split = view.root.findAllByType('path').find(p => p.props.className?.includes('recharts-area-curve'));
    assert.equal(split.props.d.match(/M/g).length, 2);
    await act(async () => view.update(React.createElement(LeveragedFundsPanel, {...props, equityAggregate: []})));
    assert.match(text(view), cn ? /暂无 CFTC/ : /No CFTC Equity/);
    view.unmount();
  }
  zh = false;
  theme = 'dark';
});

test('uneven payoff prices use proportional line segments and calendar evidence errors clear results', async () => {
  const record = {symbol:'TEST', valuation_date:'2025-04-01', dte:30, status:'valid', provider:'MockProvider'};
  const success = {net_entry_usd:10, is_credit:false, breakevens:[500.10, 501.90], spot:500, days_elapsed:7,
    legs:[], greeks_position:{delta_dollars:1234, vega_usd:11, theta_daily_usd:-3}, greeks:{gamma:1,vanna:1,volga:1},
    payoff_curve:[490,500,501,502,510].map(spot => ({spot,pnl_expiry_usd:spot === 501 ? 90 : -10,pnl_t_usd:-5})),
    max_profit_grid_usd:90, max_loss_grid_usd:-10, pnl_matrix:[], spot_shocks_pct:[]};
  global.fetch = async (_, req) => JSON.parse(req.body).template_id === 'calendar_spread'
    ? reply({detail:{code:'no_valid_quote', leg:'far', reason:'missing_call_put_pair_for_forward'}},422) : reply(success);
  for (const cn of [false, true]) {
    zh = cn;
    theme = cn ? 'dark' : 'light';
    const view = await render(StrategySandboxPanel, {record});
    const d = paths(view)[0].props.d;
    assert.doesNotMatch(d, /C|NaN/);
    const xs = [...d.matchAll(/[ML]([0-9.]+),/g)].map(m => +m[1]);
    assert.equal(xs.length, 5);
    assert.ok(Math.abs((xs[1]-xs[0]) / (xs[2]-xs[1]) - 10) < .001);
    assert.ok(view.root.findAllByType(charts.ReferenceLine).some(l => l.props.x === 500));
    assert.equal(view.root.findByType(charts.Tooltip).props.labelFormatter(0,[{payload:{spot:501}}]), '$501.00');
    assert.match(text(view), cn ? /展示区间/ : /within displayed range/);
    await click(view, cn ? '日历价差 (Calendar Spread)' : 'Calendar Spread');
    assert.match(text(view), cn ? /同一行权价/ : /same-strike call and put/);
    assert.doesNotMatch(text(view), /501.90|1234|Vega|90\.00/);
    assert.equal(paths(view).length, 0);
    assert.equal(view.root.findAllByType('table').length, 0);
    await act(async () => view.update(React.createElement(StrategySandboxPanel,
      {record: {...record, status:'missing_carry'}})));
    assert.match(text(view), cn ? /近月看涨看跌平价/ : /front carry/);
    assert.equal(paths(view).length, 0);
    view.unmount();
  }
  zh = false;
  theme = 'dark';
});

test('CFTC summary leaves the aggregate unavailable, retains CTA and labels count statistics', async () => {
  const { PositioningHeroSummary } = require('../src/components/positioning/PositioningHeroSummary');
  const diagnosis = {equity_cta_position_pct:23, equity_cta_change_1d:0, equity_cta_change_5d:null,
    equity_cta_percentile_3y:null, equity_lev_percentile_3y:null, equity_lev_missing:['NQ'],
    equity_lev_notional_b:null, equity_lev_wow_b:null, equity_lev_zscore_3y:null,
    equity_lev_regime_en:'N/A', equity_lev_regime_zh:'暂无数据', watchpoints_zh:[], watchpoints_en:[],
    signals_zh:[], signals_en:[]};
  const card = {symbol:'ES', name_zh:'标普', name_en:'S&P', stat_unit:'contracts', samples_3y:12,
    focus_net:0, focus_pct_oi_net:null, percentile_3y:50, zscore_3y:null, wow_change_net:null,
    asset_class:'equities', focus_group:'leveraged_funds', regime:'neutral',
    regime_label_zh:'中性均衡', regime_label_en:'Neutral'};
  for (const cn of [true,false]) {
    zh = cn;
    theme = cn ? 'light' : 'dark';
    const hero = await render(PositioningHeroSummary, {diagnosis, assetClasses:[],
      metadata:{model_etf_validation_corr:null, model_cftc_validation_corr:null}});
    assert.match(text(hero), /NQ/);
    assert.match(text(hero), /23.0%/);
    assert.match(text(hero), /N\/A/);
    assert.doesNotMatch(text(hero), /\$0.00B/);
    const table = await render(LeveragedFundsPanel, {contracts:[card], equityAggregate:[],
      defaultHistory:{}, assetFilter:'all', reportMode:'futures_only'});
    assert.match(text(table), cn ? /净合约数 · n=12/ : /Net contracts · n=12/);
    hero.unmount();
    table.unmount();
  }
  theme = 'dark';
  zh = false;
});

const { DetailDrawer } = require('../src/components/DetailDrawer');
test('drawer renders complete bilingual audit and missing-value snapshots', async () => {
  const previousWindow = global.window;
  const previousFetch = global.fetch;
  global.window = {addEventListener() {}, removeEventListener() {}};
  try {
    for (const cn of [false, true]) {
      zh = cn;
      theme = cn ? 'light' : 'dark';
      const record = {symbol:'TEST', provider:'MockProvider', valuation_date:'2025-04-01',
        underlying_price:100, dte:30, classification:'unavailable', iv_classification:'unavailable',
        status: cn ? 'missing_carry' : 'valid', warnings: cn ? ['missing_call_put_pair_for_forward'] : [],
        ...(!cn && {term_method:'constant_maturity_total_variance', atm_iv:.25, put_25d_iv:.25, call_25d_iv:.25,
          raw_put_skew:0, raw_put_skew_vol_points:0, risk_free_rate:0, iv_90d:.3,
          term_inputs:[{expiration:'2025-04-28',dte:27,weight:.5},{expiration:'2025-05-04',dte:33,weight:.5}]})};
      global.fetch = async () => reply(record);
      const view = await render(DetailDrawer, {record, onClose() {}});
      const path = __dirname + '/golden/drawer-' + (cn ? 'zh' : 'en') + '.json';
      const actual = JSON.stringify(view.toJSON(), null, 1) + '\n';
      assert.equal(actual, fs.readFileSync(path, 'utf8'));
      await act(async () => view.unmount());
    }
  } finally {
    global.fetch = previousFetch;
    global.window = previousWindow;
    zh = false;
    theme = 'dark';
  }
});

test('overview keeps an empty database separate from a failed read and retains measured zero', async () => {
  const { default: DataOverview } = require('../src/app/page');
  const { pillarIds } = require('../src/lib/overviewApi');
  const previousFetch = global.fetch;
  const previousSelf = global.self;
  global.self = global; // Next Link schedules a visibility callback on the browser global.
  const pillars = Object.fromEntries(pillarIds.map(id => [id, {
    date: null, coverage: 0, indicators: [], state: 'unavailable', is_stale: false, metrics: {},
  }]));
  const empty = {
    evaluated_on: '2025-05-06', valid_pillar_count: 0, overall_coverage: 0, confidence: 'low',
    regime_clock: {regime:'unavailable', label_zh:'等待数据同步', label_en:'Awaiting data'},
    pillars, stressed_pillars: [], missing_pillars: pillarIds, stale_pillars: [], data_freshness: pillars,
    market_pulse: {}, market_pulse_dates: {}, portfolio_summary: {position_count:0},
    option_source: 'THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Δ',
    signals: [], upcoming_catalysts: [],
  };
  try {
    for (const cn of [true, false]) {
      zh = cn;
      let url;
      global.fetch = async path => { url = path; return reply(empty); };
      const view = await render(DataOverview);
      const content = text(view);
      assert.match(content, cn ? /本地数据库尚未同步/ : /No market observations/);
      assert.match(content, /THETADATA FREE EOD · 1-DAY DELAYED/);
      assert.match(content, cn ? /本地 BSM 估算 IV/ : /LOCAL BSM IV .* ESTIMATES/);
      assert.match(content, cn ? /跨资产数据总览/ : /Cross-Asset Data Overview/);
      assert.doesNotMatch(content, /个人组合风控|Portfolio risk|tab=(backtest|portfolio)|30D VaR|Vega/i);
      assert.deepEqual(view.root.findAllByType('th').map(n => n.children[0]), cn
        ? ['模块', '标的 / 指标', '异动 / 极值说明', '观测值', '参考基准', '观测日', '数据源', '查看']
        : ['Domain', 'Symbol / metric', 'Move / extreme', 'Reading', 'Reference', 'As of', 'Source', 'View']);
      const snapshot = view.root.findByType('nav');
      assert.deepEqual(snapshot.findAllByType('a').map(n => n.props.href),
        ['tri-pillar', 'cross-asset', 'breadth', 'compare'].map(id => '/analytics?tab=' + id));
      assert.equal(snapshot.parent.findAllByType('dd').length, 14);
      assert.ok(snapshot.parent.findAllByType('dd').every(n => n.children[0] === 'N/A'));
      const bars = view.root.findAllByType('progress');
      assert.deepEqual(bars.map(n => n.parent.parent.props.href), ['/liquidity', '/options', '/cds', '/valuation', '/positioning']);
      assert.ok(bars.every(n => n.props.value === 0));
      assert.match(content, /\/analytics\?tab=calendar/);
      assert.match(content, /\/options\?demo=1/);
      assert.match(content, /\/analytics\?tab=health/);
      assert.equal(view.root.findAll(n => n.type === 'a' && n.props['data-uqt-pillar']).length, 5);
      await click(view, '3M');
      assert.match(url, /lookback_days=90/);
      await click(view, cn ? '期权波动率' : 'Options volatility');
      assert.match(text(view), cn ? /当前筛选下没有符合条件的数据异动/ : /No notable readings match these filters/);
      global.fetch = async path => {
        url = path;
        return reply({...empty,
          data_freshness: {...pillars, options: {date:'2025-05-02', coverage:0.75, state:'stressed', is_stale:true}},
          market_pulse: {spy_vrp_vol:0}, market_pulse_dates: {spy_vrp_vol:'2025-05-01'},
          portfolio_summary: {position_count:1, totals:{vega_usd:1234}},
          signals:[{id:'s', pillar:'options', symbol:'NVDA', metric_value:0,
          metric_label:'Skew Score', severity:'info', title_en:'Low skew', title_zh:'低偏度',
          href:'/options?inspect=NVDA'}]});
      };
      await click(view, '1Y');
      assert.match(url, /pillar=options/);
      assert.match(text(view), /\/options\?inspect=NVDA/);
      assert.equal(view.root.findByType('tbody').findByType('b').children[0], '0');
      assert.equal(snapshot.parent.findAllByType('dd')[2].children[0], '0 vol');
      assert.match(text(view), /2025-05-01/);
      assert.match(text(view), /2025-05-02/);
      assert.equal(bars[1].props.value, 0.75);
      assert.match(text(view), cn ? /已过期/ : /Stale/);
      assert.doesNotMatch(text(view), /个人组合风控|Portfolio risk|tab=(backtest|portfolio)|30D VaR|Vega|1,234/i);
      global.fetch = async () => reply({}, 503);
      await click(view, '6M');
      assert.match(text(view), cn ? /无法读取本地数据总览，请检查后端服务后重试。/ : /Data overview unavailable. Check the local API and retry./);
      assert.doesNotMatch(text(view), /\/options\?demo=1/);
      await act(async () => view.unmount());
    }
  } finally {
    global.fetch = previousFetch;
    global.self = previousSelf;
    zh = false;
  }
});

test('analytics keeps the seven data tabs primary and supports both extended tool deep links', async () => {
  const previous = {document: global.document, self: global.self, fetch: global.fetch};
  const navigation = require.resolve('next/navigation');
  const savedNavigation = require.cache[navigation];
  let params;
  replaceModule('next/navigation', {useSearchParams: () => params});
  const {default: Analytics} = require('../src/app/analytics/page');
  const {TriPillarPanel} = require('../src/components/analytics/TriPillarPanel');
  const {BacktestPanel} = require('../src/components/analytics/BacktestPanel');
  const {PortfolioRiskPanel} = require('../src/components/analytics/PortfolioRiskPanel');
  const pillar = {state:'unavailable', coverage:0, indicators:[]};
  global.self = global;
  global.document = new EventTarget();
  global.fetch = async url => {
    if (url.endsWith('/api/config')) return reply({tickers:['NVDA']});
    if (url.includes('/api/analytics/tri-pillar?')) return reply({
      regime_clock:{regime:'unavailable', label_zh:'等待数据同步', label_en:'Awaiting data'},
      overall_coverage:0, confidence:'low', snapshot:{}, as_of_dates:{}, series:[], lead_lag:{},
      pillars:{liquidity:pillar, options:pillar, credit:{...pillar, indicators:[
        {metric:'big_tech_cds_median_bps', state:'unavailable', coverage:0, date:null},
      ]}},
    });
    if (url.includes('/api/analytics/backtest?')) return reply({regimes:[]});
    if (url.includes('/api/portfolio/risk?')) return reply({
      position_count:0, priced_count:0, positions:[], warnings:[], cds_warnings:[], totals:{}, regime_exposure:{},
    });
    return reply({}, 404);
  };
  const urls = node => node.findAllByType('a').map(a => a.props.href);
  const trigger = view => view.root.findByProps({'aria-expanded':false});
  try {
    for (const cn of [true, false]) {
      zh = cn;
      params = new URLSearchParams();
      const view = await render(Analytics);
      assert.match(text(view), cn ? /跨资产对比与数据中心/ : /Cross-Asset Analysis & Data Hub/);
      assert.ok(view.root.findByType(TriPillarPanel));
      const groups = view.root.findAllByType('nav');
      assert.deepEqual(groups.map(urls), [
        ['tri-pillar','cross-asset','breadth','compare','dispersion'], ['calendar','health'],
      ].map(ids => ids.map(id => '/analytics?tab=' + id)));
      assert.equal(view.root.findByProps({'aria-current':'page'}).props.href, '/analytics?tab=tri-pillar');
      assert.doesNotMatch(text(view), /tab=(backtest|portfolio)/);
      const label = cn ? '扩展工具' : 'Extended Tools';
      await click(view, label);
      assert.deepEqual(urls(view.root.findByProps({id:'extended-tools'})),
        ['/analytics?tab=backtest', '/analytics?tab=portfolio']);
      await act(async () => {
        document.dispatchEvent(Object.assign(new Event('keydown'), {key:'Escape'}));
      });
      assert.ok(trigger(view));
      await click(view, label);
      await act(async () => { document.dispatchEvent(new Event('pointerdown')); });
      assert.doesNotMatch(text(view), /tab=(backtest|portfolio)/);
      await act(async () => view.unmount());

      for (const [id, panel, title] of [
        ['backtest', BacktestPanel, cn ? '历史区间统计与回测' : 'Historical statistics & backtests'],
        ['portfolio', PortfolioRiskPanel, cn ? '持仓记录与风控测算' : 'Positions & portfolio risk'],
      ]) {
        params = new URLSearchParams({tab:id});
        const direct = await render(Analytics);
        assert.ok(trigger(direct).children.includes(title));
        assert.deepEqual(direct.root.findByType(panel).props.availableTickers, ['NVDA']);
        assert.equal(direct.root.findAllByType(TriPillarPanel).length, 0);
        await click(direct, title);
        assert.equal(direct.root.findByProps({'aria-current':'page'}).props.href, '/analytics?tab=' + id);
        await act(async () => direct.unmount());
      }
    }
  } finally {
    if (savedNavigation) require.cache[navigation] = savedNavigation;
    else delete require.cache[navigation];
    Object.assign(global, previous);
    zh = false;
  }
});
