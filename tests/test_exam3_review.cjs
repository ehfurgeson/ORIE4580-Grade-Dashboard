const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.textContent = ''; this.attributes = {}; }
  append(...items) {
    this.children.push(...items.map(item => typeof item === 'string'
      ? {tag: '#text', textContent: item, children: []} : item));
  }
  replaceChildren(...items) { this.children = items; }
  setAttribute(key, value) { this.attributes[key] = value; }
  showModal() { this.open = true; }
  addEventListener(name, callback) { this[name] = callback; }
}
test('local viewer renders answer text safely and clears rejected files', async () => {
  const nodes = Object.fromEntries(['#file', '#status', '#review'].map(id => [id, new Element(id)]));
  const document = {createElement: tag => new Element(tag), createElementNS: (_, tag) => new Element(tag),
    createDocumentFragment: () => new Element('fragment'), querySelector: id => nodes[id]};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {document, window: {}});
  const answer = '<script>alert(1)</script> # staff comment';
  const data = {schema_version: 1, exam: 3, student: {id: 'synthetic', first: 'Test', last: 'Student'}, questions: [
    {id: 'q2', title: 'Code', normal_credit: 'met', shiny_credit: 'not_met', answers: [{format: 'pseudocode', text: answer}], parts: [
      {label: '2.1', message: null, plots: [{kind: 'cdf', title: 'Test', observed: [[0, 0], [1, 1]], expected: [[0, 0], [1, 1]]}]}
    ]}
  ]};
  const load = value => nodes['#file'].change({target: {files: [{text: async () => JSON.stringify(value)}]}});
  await load(data);
  assert.equal(nodes['#status'].textContent, '');
  const all = node => [node, ...node.children.flatMap(all)];
  assert.ok(all(nodes['#review']).some(node => node.tag === 'pre' && node.textContent === answer));
  assert.ok(all(nodes['#review']).some(node => node.tag === 'svg'));
  assert.ok(!all(nodes['#review']).some(node => node.tag === 'script'));
  assert.equal(all(nodes['#review']).find(node => node.tag === 'details').open, false);
  const marks = () => all(nodes['#review']).filter(node => (node.className || '').startsWith('checkmark '));
  assert.ok(marks().every(node => node.className === 'checkmark purple earned'));
  assert.ok(all(nodes['#review']).some(node => node.textContent === 'Q2.1 · Code output'));
  data.questions[0].shiny_credit = 'met';
  await load(data);
  assert.ok(marks().every(node => node.className === 'checkmark shiny_purple earned'));
  data.questions[0].normal_credit = 'blank';
  await load(data);
  assert.ok(marks().every(node => node.className === 'checkmark empty-box'));
  assert.ok(all(nodes['#review']).some(node => node.textContent === 'Main part: Blank'));
  assert.equal(all(nodes['#review']).find(node => node.tag === 'details').open, false, 'Partly blank starts closed');
  data.questions[0].shiny_credit = 'blank';
  await load(data);
  assert.equal(all(nodes['#review']).find(node => node.tag === 'details').open, false, 'Completely blank starts closed');
  assert.ok(all(nodes['#review']).some(node => node.tag === 'summary'));
  data.questions[0].id = 'q9';
  data.questions[0].normal_credit = 'met';
  data.questions[0].shiny_credit = null;
  data.questions[0].credit_kind = 'shiny_purple';
  await load(data);
  assert.ok(marks().every(node => node.className === 'checkmark shiny_purple earned'));
  await load({schema_version: 99});
  assert.equal(nodes['#review'].children.length, 0);
  assert.match(nodes['#status'].textContent, /Expected a supported student exam export/);
});

test('exam3 adapter merges once and distinguishes hidden or missing files from failures', async () => {
  const window = {}, requests = [];
  let response = {status: 404};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {
    window, document: {querySelector: () => null},
    fetch: async (url, options) => {requests.push({url, options}); return response;}
  });
  const api = window.Exam3Review;
  assert.equal(await api.load(), null);
  assert.equal(requests[0].url, 'exam3.json');
  assert.equal(requests[0].options.credentials, 'same-origin');
  assert.equal(requests[0].options.cache, 'no-store');
  response = {status: 403, ok: false};
  assert.equal(await api.load(), null);
  response = {status: 500, ok: false};
  await assert.rejects(api.load(), /Exam 3 unavailable/);
  await assert.rejects(api.load('exam_retry.json', 'retry'), /Exam Retry unavailable/);
  const exam = JSON.parse(fs.readFileSync(path.join(__dirname, '../fixtures/exam3/synthetic-student.json')));
  const original = {standards: ['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7'].map(id => ({id, checkmarks: [{id: 'lab1-q1', kind: 'green', status: 'complete'}]}))};
  const merged = api.merge(original, exam);
  assert.equal(merged.standards.flatMap(s => s.checkmarks).filter(m => m.id.startsWith('exam3-')).length, 9);
  assert.equal(api.merge(merged, exam).standards.flatMap(s => s.checkmarks).length, 16);
  assert.equal(original.standards[0].checkmarks.length, 1);
  assert.equal(merged.standards[2].checkmarks[1].requirements[0].outcome, 'blank');
  assert.equal(merged.standards[6].checkmarks[2].kind, 'shiny_purple');
  const partial = {...exam, questions: exam.questions.slice(0, 1)};
  assert.equal(api.merge(original, partial).standards[1].checkmarks[1].status, 'not_graded');
  assert.equal(api.merge({standards: original.standards.slice(0, 1)}, exam).standards.length, 1);
  exam.questions.push(exam.questions[0]);
  assert.throws(() => api.merge(original, exam), /Invalid/);
});

test('dedicated page loads metadata and offers correct page links from zoom overlays', async () => {
  const keys = ['#exam3-page', '#review', '#status', '#student-netid', '#updated-at'];
  const nodes = Object.fromEntries(keys.map(id => [id, new Element(id)]));
  nodes['#exam3-page'].dataset = {source: '../exam3.json', checkoffs: '../checkoffs.json', pdf: '../exam3.pdf'};
  const body = new Element('body');
  const document = {body, querySelector: id => nodes[id], createElement: tag => new Element(tag),
    createElementNS: (_, tag) => new Element(tag), createDocumentFragment: () => new Element('fragment')};
  const exam = JSON.parse(fs.readFileSync(path.join(__dirname, '../fixtures/exam3/synthetic-student.json')));
  exam.questions[0].images[0].page = 4;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {
    document, window: {}, location: {hash: ''}, fetch: async url => ({ok: true, status: 200,
      json: async () => url === '../exam3.json' ? exam : {student: {netid: 'abc123'}, updated_at: exam.exported_at}})
  });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(nodes['#student-netid'].textContent, 'abc123');
  assert.equal(nodes['#updated-at'].dateTime, exam.exported_at);
  assert.equal(nodes['#status'].textContent, '');
  const all = node => [node, ...node.children.flatMap(all)];
  const rendered = all(nodes['#review']);
  assert.ok(rendered.some(node => node.tag === 'a' && node.href === '../exam3.pdf' && node.textContent === 'Open exam PDF'));
  assert.ok(rendered.some(node => node.textContent === '▸ Show details'));
  assert.ok(rendered.some(node => node.textContent === '▾ Hide details'));
  rendered.find(node => node.className === 'scan-button').click();
  assert.ok(all(body).some(node => node.tag === 'a' && node.href === '../exam3.pdf#page=4'));
  assert.equal(body.children.at(-1).children[0].children.at(-1).textContent, 'Close');
  assert.equal(body.children.at(-1).children[0].children.at(-1).autofocus, true);
  rendered.find(node => node.className === 'plot-button').click();
  const plotDialog = body.children.at(-1);
  assert.ok(all(plotDialog).some(node => node.tag === 'svg'));
  assert.ok(!all(plotDialog).some(node => node.tag === 'a'));
  assert.equal(plotDialog.children[0].children.at(-1).textContent, 'Close');
});

const unavailableReviews = [
  [4, 'Exam 4', 'exam4', 403],
  [4, 'Exam 4', 'exam4', 404],
  [4, 'Exam 4', 'exam4', 500],
  [3, 'Exam 3', 'exam3', 403],
  [3, 'Exam 3', 'exam3', 404],
  ['retry', 'Exam Retry', 'exam_retry', 403],
  ['retry', 'Exam Retry', 'exam_retry', 404],
  ['retry', 'Exam Retry', 'exam_retry', 500],
];
for (const [exam, name, filename, status] of unavailableReviews) test(`${name} review with JSON status ${status} names the exam and shows no results`, async () => {
  const keys = ['#exam3-page', '#review', '#status', '#student-netid', '#updated-at'];
  const nodes = Object.fromEntries(keys.map(id => [id, new Element(id)]));
  const source = `../${filename}.json`;
  nodes['#exam3-page'].dataset = {exam: String(exam), source, checkoffs: '../checkoffs.json', pdf: `../${filename}.pdf`};
  const requests = [];
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {
    document: {querySelector: id => nodes[id]}, window: {}, location: {hash: '#q2'},
    fetch: async url => {
      requests.push(url);
      if (url === source) return {status, ok: false};
      return {status: 200, ok: true, json: async () => ({student: {netid: 'abc123'}, updated_at: '2026-11-11T15:00:00Z'})};
    }
  });
  await new Promise(resolve => setImmediate(resolve));
  const message = status === 500 ? `Unable to load ${name}. Please refresh.` : `${name} is not available.`;
  assert.equal(nodes['#status'].textContent, message);
  assert.equal(nodes['#review'].children.length, 0, 'No results, scans, plots, question links, or PDF link');
  assert.deepEqual(requests.sort(), ['../checkoffs.json', source]);
});

test('distribution summary has filled bins, step CDFs, axes and explicit titles without tables', () => {
  const window = {};
  const document = {createElement: tag => new Element(tag), createElementNS: (_, tag) => new Element(tag),
    createDocumentFragment: () => new Element('fragment'), querySelector: () => null};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {document, window});
  const root = new Element('root');
  window.Exam3Review.render({schema_version: 1, exam: 3, questions: [{id: 'q7', title: 'Synthetic', normal_credit: 'met', answers: [], parts: [
    {label: '7.2', plots: [
      {kind: 'joint', x_labels: ['unused']},
      {id: 'poisson-3-histogram', kind: 'histogram', title: 'Poisson(3)', discrete: true, edges: [-.5, .5, 1.5], density: [.4, .6], expected: [[0, .3], [1, .7]], sample_count: 1000},
      {id: 'poisson-3-cdf', kind: 'cdf', title: 'Poisson(3)', discrete: true, observed: [[0, .4], [1, 1]], expected: [[0, .3], [1, 1]], domain: [0, 1]}
    ]}]}]}, root);
  const all = node => [node, ...node.children.flatMap(all)];
  const nodes = all(root);
  assert.ok(!nodes.some(n => n.tag === 'table'));
  assert.ok(nodes.some(n => n.textContent === 'Poisson(3) · Histogram'));
  assert.ok(nodes.some(n => n.textContent === 'Poisson(3) · CDF'));
  assert.ok(nodes.some(n => n.textContent === 'Cumulative probability · P(X ≤ x)'));
  assert.equal(nodes.filter(n => n.tag === 'rect' && n.attributes.fill === '#2666b5').length, 2);
  const svgs = nodes.filter(n => n.tag === 'svg');
  const curves = all(svgs[1]).filter(n => n.tag === 'path' && ['#2666b5', '#d07822'].includes(n.attributes.stroke) && n.attributes.d.startsWith('M72'));
  assert.equal(curves.length, 2);
  assert.ok(curves.every(n => /H.*V/.test(n.attributes.d) && !n.attributes.d.includes('L')));
});


test('part badges show math judgments and code judgments without plots', () => {
  const nodes = {'#review': new Element('review')};
  const document = {querySelector: id => nodes[id], createElement: tag => new Element(tag),
    createDocumentFragment: () => new Element('fragment')};
  const window = {};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {window, document});
  window.Exam3Review.render({schema_version: 1, exam: 3, questions: [
    {id: 'q1', title: 'Math', normal_credit: 'not_met', answers: [{format: 'json', text: JSON.stringify({answers: {'1.1': 'x', '1.2': '', '1.3': 'y'}})}],
      parts: [{label: '1.1', outcome: 'met', correct_answer: '1/2'}, {label: '1.2', outcome: 'blank'}, {label: '1.3', outcome: 'not_met'}]},
    {id: 'q2', title: 'Code', normal_credit: 'met', shiny_credit: 'blank', answers: [{format: 'pseudocode', text: 'staff edits'}],
      parts: [{label: '2.1', outcome: 'met', plots: []}, {label: '2.2', outcome: 'blank', plots: []}]}
  ]});
  const all = node => [node, ...node.children.flatMap(all)];
  const rendered = all(nodes['#review']);
  assert.ok(rendered.some(node => node.className === 'correct-answer' && node.textContent === 'Correct answer: 1/2'));
  const math = rendered.filter(node => node.className === 'answer-label');
  assert.deepEqual(math.map(node => node.children[1].textContent), ['Correct', 'Blank', 'Incorrect']);
  const code = rendered.filter(node => node.className === 'part-heading');
  assert.deepEqual(code.map(node => node.children[1].textContent), ['Correct', 'Blank']);
});

test('Exam 4 Q9 keeps both explanation scans and only the graded transcripts', () => {
  const window = {};
  const document = {querySelector: () => null, createElement: tag => new Element(tag),
    createDocumentFragment: () => new Element('fragment')};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {window, document});
  const root = new Element('main');
  const all = node => [node, ...node.children.flatMap(all)];
  const answers = {'9.1': 'Model A', '9.1.why': 'unchecked one', '9.2': 'skill_C()', '9.2.why': 'unchecked two'};
  const question = {id: 'q9', title: 'Skill issue', normal_credit: 'met', parts: [],
    answers: [{format: 'json', text: JSON.stringify({answers})}],
    images: Object.keys(answers).map(label => ({label, src: 'data:image/png;base64,AAAA'}))};
  window.Exam3Review.render({schema_version: 1, exam: 4, questions: [question]}, root);
  const nodes = all(root);
  assert.deepEqual(nodes.filter(n => n.tag === 'pre').map(n => n.textContent), ['Model A', 'skill_C()']);
  assert.ok(!nodes.some(n => n.textContent.includes('unchecked')));
  assert.deepEqual(nodes.filter(n => n.tag === 'img').map(n => n.alt),
    Object.keys(answers).map(label => 'Original scanned answer ' + label));
});

test('Exam 4 preserves exported titles and renders feedback as text and inline code', () => {
  const window = {};
  const document = {querySelector: () => null, createElement: tag => new Element(tag),
    createDocumentFragment: () => new Element('fragment')};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {window, document});
  const root = new Element('main');
  const all = node => [node, ...node.children.flatMap(all)];
  const question = {normal_credit: 'met', answers: [], parts: []};
  const comment = 'Try `x < y` or `<em>z</em>`. Stray `here\nThen `f(x)`.';
  const questions = [
    {...question, id: 'q1', title: "That's no mouse", comment},
    {...question, id: 'q13', title: 'The bustling metropolis of Ithaca'}
  ];
  const render = exam => {
    window.Exam3Review.render({schema_version: 1, exam, questions}, root);
    return all(root).filter(n => n.tag === 'h2').map(n => n.textContent);
  };
  assert.deepEqual(render(4), ["Q1 · That's no mouse", 'Q13 · The bustling metropolis of Ithaca']);
  const feedback = all(root).find(n => n.className === 'question-feedback');
  assert.deepEqual(all(feedback).filter(n => n.tag === 'code').map(n => n.textContent), ['x < y', '<em>z</em>', 'f(x)']);
  assert.equal(feedback.children[1].children.map(n => n.textContent).join(''),
    'Try x < y or <em>z</em>. Stray `here\nThen f(x).');
  assert.ok(!all(feedback).some(n => n.tag === 'em'));
  questions[1].title = 'Ithaca, NY — `orders()`!';
  assert.equal(render(4)[1], 'Q13 · Ithaca, NY — `orders()`!');
  questions.pop();
  assert.equal(render('retry')[0], "Q1 · That's no mouse");
});

test('Exam 4 review opens Q13, preserves plain-text feedback, and scopes shiny credit to the exam', async () => {
  const exam = JSON.parse(fs.readFileSync(path.join(__dirname, '../fixtures/exam4/synthetic-student.json')));
  const nodes = Object.fromEntries(['#exam3-page', '#review', '#status', '#student-netid', '#updated-at']
    .map(id => [id, new Element(id)]));
  nodes['#exam3-page'].dataset = {exam: '4', source: '../exam4.json', pdf: '../exam4.pdf'};
  const all = node => [node, ...node.children.flatMap(all)];
  const root = nodes['#review'];
  root.closest = () => null;
  root.querySelector = selector => all(root).find(node => '#' + node.id === selector);
  let scrolled;
  const window = {};
  const document = {querySelector: id => nodes[id], createDocumentFragment: () => new Element('fragment'),
    createElement(tag) {
      const node = new Element(tag);
      node.scrollIntoView = () => { scrolled = node.id; };
      return node;
    }};
  exam.questions[3].comment += '\n<strong>Plain text</strong>';
  const feedback = exam.questions[3].comment;
  exam.questions.reverse();
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/exam-review.js'), 'utf8'), {
    window, document, location: {hash: '#q13'}, fetch: async url => ({ok: true,
      json: async () => url === '../exam4.json' ? exam : {student: {netid: 'abc123'}}})
  });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(nodes['#status'].textContent, '');
  assert.equal(scrolled, 'q13');
  assert.equal(root.querySelector('#q13').open, true);
  assert.equal(root.querySelector('#q11').open, false);
  const rendered = all(root);
  assert.ok(rendered.some(node => node.href === '../exam4.pdf'));
  assert.deepEqual(rendered.filter(node => node.tag === 'details').map(node => node.id), ['q8','q9','q10','q11','q13']);
  assert.deepEqual(rendered.filter(node => node.className === 'question-award').map(node => node.children[1].textContent),
    ['✓', '✓', '–', '–', '✦']);
  assert.deepEqual(rendered.filter(node => node.className === 'question-feedback')
    .map(node => node.children[1].children.map(child => child.textContent).join('')), [feedback]);
  assert.equal(rendered.filter(node => node.textContent === 'Feedback').length, 1);
  assert.ok(!rendered.some(node => /Code output/.test(node.textContent)));

  const api = window.Exam3Review;
  const catalog = {standards: Array.from({length: 9}, (_, i) => ({id: 'S' + (i+1), checkmarks: []}))};
  const marks = api.merge(api.merge(catalog, exam), exam).standards.flatMap(s => s.checkmarks);
  assert.equal(marks.length, 13);
  assert.equal(marks.find(m => m.id === 'exam4-q9').kind, 'purple');
  assert.equal(marks.find(m => m.id === 'exam4-q10').status, 'incomplete');
  assert.equal(marks.find(m => m.id === 'exam4-q12').status, 'not_graded');
  assert.equal(marks.find(m => m.id === 'exam4-q12').kind, 'shiny_purple');
  assert.equal(marks.find(m => m.id === 'exam4-q13').kind, 'shiny_purple');
  for (const changes of [{id: 'q14'}, {id: 'q01'}, {standard: 'S7'}, {comment: {}}, {credit_kind: 'purple'}]) {
    assert.throws(() => api.validate({...exam, questions: [{...exam.questions[0], ...changes}]}), /Invalid Exam 4/);
  }
  assert.throws(() => api.validate({...exam, exam: 3}), /Invalid Exam 3/);
  assert.throws(() => api.validate({...exam, exam: 'retry'}), /Invalid Exam Retry/);
});
