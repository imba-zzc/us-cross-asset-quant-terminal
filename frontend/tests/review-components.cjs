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
let zh = false;
replaceModule('../src/components/ThemeProvider', { useTheme: () => ({theme: 'dark'}) });
replaceModule('../src/components/LanguageProvider', {
  useLanguage: () => ({isZh: zh, locale: zh ? 'zh' : 'en', t: (cn, en) => zh ? cn : en}),
});
replaceModule('../src/components/MarketRefreshProvider', {useMarketRefresh: () => ({options: {revision: 1}})});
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
