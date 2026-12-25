// Verify the standalone page against the independent Python grading implementation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {spawnSync} = require('node:child_process');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'static/grade_calculator/index.html'), 'utf8');
const context = vm.createContext({});
vm.runInContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], context);
const evaluate = rows => JSON.parse(JSON.stringify(context.evaluate(rows)));
// Exercise the actual radio handlers, including the default from a 5581 dashboard.
function calculator(search) {
  const nodes = {};
  function getElementById(id) {
    return nodes[id] ??= {addEventListener(type, fn) { this[type] = fn; }};
  }
  const short = {checked: false, value: '5'};
  const document = {getElementById, querySelector(selector) {
    if (selector === '.courses') return getElementById('courses');
    if (selector.endsWith(':checked')) return short.checked ? short : {value: '8'};
    if (selector.endsWith('[value="5"]')) return short;
    throw new Error(selector);
  }};
  vm.runInNewContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], {document, location: {search}, URLSearchParams});
  return {nodes, short};
}
assert.doesNotMatch(calculator('?course=5581').nodes.standards.innerHTML, /S6/);
const {nodes, short} = calculator('');
assert.match(nodes.standards.innerHTML, /S8\/9/);
const enter = (row, kind, value) => nodes.standards.input({target: {
  matches: () => true, validity: {valid: true}, value: String(value), dataset: {row, kind}, removeAttribute() {}
}});
enter(7, 'purple', 2);
short.checked = true;
nodes.courses.change();
assert.doesNotMatch(nodes.standards.innerHTML, /S6/);
assert.match(nodes['current-totals'].innerHTML, /<td>10<\/td>/);
for (let i = 0; i < 5; i++) enter(i, 'green', 2);
for (let i = 0; i < 3; i++) enter(i, 'purple', i === 0 ? 2 : 1);
assert.equal(nodes.scenario.hidden, false);
assert.equal(nodes.estimate.textContent, 'A-');
assert.match(nodes.cutoffs.innerHTML, /aria-current="true"><th scope="row">or<\/th>/);
assert.equal(nodes.cutoffs.innerHTML.match(/aria-current/g).length, 1);
short.checked = false;
nodes.courses.change();
assert.match(nodes['linked-7'].innerHTML, /checkmark purple/);
nodes.reset.click();
assert.equal(nodes.scenario.hidden, true);
assert.equal(nodes.estimate.textContent, '');
assert.doesNotMatch(nodes.cutoffs.innerHTML, /aria-current|discretion|C[-−]/);
assert.match(nodes['current-totals'].innerHTML, /<td>16<\/td>/);
assert.deepEqual(evaluate([{green:0,purple:0,shiny:0}]).totals, [0,0,0,2]);
assert.deepEqual(evaluate([{green:9,purple:3,shiny:4}]).totals, [1,6,4,0]);
assert.deepEqual(evaluate([{green:0,purple:0,shiny:4},{green:0,purple:0,shiny:0}]).totals, [1,4,4,2]);
const scenarios = [
  [{green:0,purple:2,shiny:0},{green:0,purple:1,shiny:0},{green:2,purple:0,shiny:0},{green:1,purple:0,shiny:0},{green:0,purple:0,shiny:0}],
  [{green:0,purple:1,shiny:0},{green:0,purple:1,shiny:0},{green:0,purple:1,shiny:0},{green:2,purple:0,shiny:0},{green:1,purple:0,shiny:0}],
  [{green:0,purple:1,shiny:0},{green:0,purple:1,shiny:0},{green:2,purple:0,shiny:0},{green:2,purple:0,shiny:0},{green:0,purple:0,shiny:0}],
];
// Compare both course scales with the final grading tables.
let seed = 4580;
function random() { seed = (Math.imul(seed,1664525)+1013904223) >>> 0; return seed; }
for (const n of [5, 8]) {
  for (let j = 0; j < 1200; j++) {
    scenarios.push(Array.from({length:n}, () => ({green:(random() >>> 16)%4,purple:(random() >>> 16)%4,shiny:(random() >>> 16)%4})));
  }
}
// Include sparse and ordinary-only records, which random shiny-heavy data seldom covers.
for (const n of [5, 8]) {
  for (let covered = 0; covered <= n; covered++) {
    for (let purple = covered; purple <= covered * 2; purple++) {
      for (let green = 0; green <= n; green++) {
        scenarios.push(Array.from({length:n}, (_, i) => ({
          purple: Number(i < covered) + Number(i < purple - covered), green: i >= n - green ? 2 : 0, shiny: 0
        })));
      }
    }
  }
}
const reference = spawnSync('python3', ['-c', `
import json, sys
from sync.grading import summarize
# (standards, purple, shiny, missing) for each grade in priority order.
tables = {
    8: [(8,16,3,1),(7,12,1,1),(7,8,0,3),(6,8,0,3),(6,6,0,3),(6,6,0,6),(4,6,0,6),(4,4,0,6)],
    5: [(5,10,2,1),(4,7,1,1),(4,5,0,2),(3,5,0,2),(3,3,0,2),(3,3,0,4),(2,3,0,4),(2,2,0,4)],
}
def final_grade(r):
    n = r['standards']
    s,p,h,m = (r[key] for key in ('purple_standards','purple','shiny','missing'))
    for i, (a,b,c,d) in enumerate(tables[n]):
        if h < c or m > d:
            continue
        qualified = s >= a and p >= b
        if i >= (2 if n == 5 else 5) and s >= a - 1:
            qualified |= (m == 0 and p >= b - 1) or p >= b + 2
        if qualified:
            return ['A+','A','A-','B+','B','B-','C+','C'][i]
    return None
results = []
for rows in json.load(sys.stdin):
    standards = []
    for row in rows:
        opportunities = [{'kind': kind, 'status': 'complete'} for key, kind in [('green', 'green'), ('purple', 'purple'), ('shiny', 'shiny_purple')] for _ in range(row[key])]
        standards.append({'opportunities': opportunities})
    result = summarize({'standards': standards})
    results.append(dict(result, final=final_grade(result)))
json.dump(results, sys.stdout)
`], {cwd:root, input:JSON.stringify(scenarios), encoding:'utf8', maxBuffer:8*1024*1024});
assert.equal(reference.status, 0, reference.stderr);
for (const n of [5, 8]) {
  const empty = evaluate(Array.from({length:n}, () => ({green:0, purple:0, shiny:0})));
  assert.equal(empty.cutoffs.at(-1).grade, 'C');
  assert.equal(empty.chosen, -1);
  assert.equal(empty.grade, null);
}
const grades = new Set();
JSON.parse(reference.stdout).forEach((expected,i) => {
  const actual = evaluate(scenarios[i]);
  assert.deepEqual(actual.totals,[expected.purple_standards,expected.purple,expected.shiny,expected.missing]);
  assert.equal(actual.grade, expected.final);
  grades.add(actual.grade);
});
assert.equal(grades.size, 9, 'Exercise every grade including the fallback');
console.log(`Passed ${scenarios.length} comparisons with Python grading; all grade outcomes covered.`);
