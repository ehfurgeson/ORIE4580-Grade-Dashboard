const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
function run(path, root, {staffIndex = false, status = 403, redirected = false, examStatuses = {}, reviews, course} = {}) {
  const makeLink = () => ({dataset: {}, remove() { this.removed = true; }, removeAttribute(name) { delete this[name]; }, setAttribute(name, value) { this[name] = value; }});
  const order = ['dashboard', 'exam3', 'exam_retry', 'exam4', 'calculator'];
  const links = Object.fromEntries(order.map(key => [key, makeLink()]));
  const nav = {dataset: {root, reviews, course}, querySelector: selector => links[selector.match(/"(.*?)"/)[1]],
    prepend: link => { order.unshift(link.dataset.page); links[link.dataset.page] = link; }};
  const url = new URL(path, 'https://example.org');
  const requests = [];
  vm.runInNewContext(fs.readFileSync('static/course-nav.js', 'utf8'), {
    document: {querySelector: selector => selector === '.course-nav' ? nav : staffIndex, createElement: makeLink},
    location: {href: url.href, pathname: url.pathname, search: url.search}, URL, URLSearchParams,
    fetch: async (href, options) => {
      requests.push({href, ...options});
      const filename = href.split('/').at(-1);
      if (filename.endsWith('.json')) return {ok: (examStatuses[filename] ?? 200) === 200};
      if (redirected) throw new Error('Redirected to sign-in');
      return {ok: status === 200};
    }
  });
  return {links, order, requests};
}
test('generated dashboard uses its visible reviews without probing exam JSON', () => {
  for (const reviews of ['', 'exam3 exam4']) {
    const {links, requests} = run('/course/students/abc123/', '../../', {reviews});
    assert.deepEqual(requests.map(r => r.href), ['https://example.org/course/students/']);
    assert.equal(links.exam_retry.href, undefined);
    assert.equal(links.exam_retry['aria-disabled'], 'true');
    assert.equal(links.exam3.href, reviews ? 'https://example.org/course/students/abc123/exam3/' : undefined);
    assert.equal(links.exam4.href, reviews ? 'https://example.org/course/students/abc123/exam4/' : undefined);
  }
});
test('5581 navigation opens the short calculator and omits later exams', () => {
  const dashboard = run('/course/students/abc123/', '../../', {course: '5581'});
  const url = 'https://example.org/course/grade_calculator/?student=abc123&course=5581';
  assert.equal(dashboard.links.calculator.href, url);
  const calculator = run(url, '../');
  for (const page of [dashboard, calculator]) {
    for (const exam of ['exam3', 'exam_retry', 'exam4']) assert.ok(page.links[exam].removed);
    assert.equal(page.requests.length, 1);
  }
});
test('navigation preserves the student across exam and calculator pages', async () => {
  for (const [path, root] of [['/course/students/abc123/', '../../'], ['/course/students/abc123/exam3/', '../../../'], ['/course/students/abc123/exam_retry/', '../../../'], ['/course/students/abc123/exam4/', '../../../'], ['/course/grade_calculator/?student=abc123', '../']]) {
    const {links} = run(path, root);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(links.dashboard.href, 'https://example.org/course/students/abc123/');
    assert.equal(links.exam3.href, 'https://example.org/course/students/abc123/exam3/');
    assert.equal(links.exam_retry.href, 'https://example.org/course/students/abc123/exam_retry/');
    assert.equal(links.exam4.href, 'https://example.org/course/students/abc123/exam4/');
    if (path.endsWith('/exam4/')) assert.equal(links.exam4['aria-current'], 'page');
    if (path.endsWith('/exam_retry/')) assert.equal(links.exam_retry['aria-current'], 'page');
    assert.equal(links.calculator.href, 'https://example.org/course/grade_calculator/?student=abc123');
  }
});
test('public calculator does not guess an identity or accept arbitrary destinations', () => {
  for (const query of ['', '?student=https://evil.example', '?student=../../staff']) {
    const {links} = run('/course/grade_calculator/' + query, '../');
    assert.equal(links.dashboard.href, undefined);
    assert.equal(links.dashboard['aria-disabled'], 'true');
    assert.equal(links.exam3.href, undefined);
  }
});

test('staff index shows its Index link with disabled exam links even with a student parameter', () => {
  const {links, order, requests} = run('/course/students/?student=abc123', '../', {staffIndex: true});
  assert.equal(links.dashboard.href, undefined);
  assert.equal(links.dashboard['aria-disabled'], 'true');
  assert.equal(links.exam3.href, undefined);
  assert.equal(links.exam_retry.href, undefined);
  assert.equal(links.index['aria-current'], 'page');
  assert.equal(links.index.href, 'https://example.org/course/students/');
  assert.deepEqual(order, ['index', 'dashboard', 'exam3', 'exam_retry', 'exam4', 'calculator']);
  assert.equal(requests.length, 0);
});

test('student dashboard, exam review, and calculator add Index for staff sessions', async () => {
  for (const [path, root] of [['/course/students/abc123/', '../../'], ['/course/students/abc123/exam_retry/', '../../../'], ['/course/students/abc123/exam4/', '../../../'], ['/course/grade_calculator/', '../']]) {
    const {links, order, requests} = run(path, root, {status: 200});
    await new Promise(resolve => setImmediate(resolve));
    const expectedFiles = path.includes('/students/abc123/')
      ? ['students/abc123/exam3.json', 'students/abc123/exam_retry.json', 'students/abc123/exam4.json'] : [];
    assert.deepEqual(requests, [...expectedFiles, 'students/'].map(file => ({
      href: `https://example.org/course/${file}`, method: 'HEAD',
      credentials: 'same-origin', cache: 'no-store', redirect: 'error'
    })));
    assert.equal(links.index.href, 'https://example.org/course/students/');
    assert.equal(links.index.textContent, 'Index');
    assert.deepEqual(order, ['index', 'dashboard', 'exam3', 'exam_retry', 'exam4', 'calculator']);
  }
});

test('missing or hidden exams stay disabled even for staff', async () => {
  for (const status of [403, 404]) {
    const {links} = run('/course/students/abc123/exam_retry/', '../../../', {
      status: 200, examStatuses: {'exam_retry.json': status, 'exam4.json': status}
    });
    assert.equal(links.exam_retry.href, undefined, 'Disabled while the access check is pending');
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(links.exam_retry['aria-disabled'], 'true');
    assert.equal(links.exam4['aria-disabled'], 'true');
    assert.equal(links.exam4.href, undefined);
    assert.equal(links.exam_retry.href, undefined);
    assert.equal(links.exam3.href, 'https://example.org/course/students/abc123/exam3/');
    assert.equal(links.index.href, 'https://example.org/course/students/');
  }
});

test('denied sessions and sign-in redirects leave the normal header', async () => {
  for (const options of [{status: 403}, {redirected: true}]) {
    const {links} = run('/course/students/abc123/', '../../', options);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(links.index, undefined);
    assert.equal(links.dashboard.href, 'https://example.org/course/students/abc123/');
    assert.equal(links.exam3.href, 'https://example.org/course/students/abc123/exam3/');
  }
});
