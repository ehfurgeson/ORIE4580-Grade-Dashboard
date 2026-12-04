(() => {
  'use strict';

  const allowedStatuses = new Set(['complete', 'incomplete', 'not_graded']);
  const autograderStatuses = new Set([
    'passed', 'failed', 'pending', 'error', 'not_submitted', 'not_configured', 'not_found'
  ]);
  const statusElement = document.querySelector('#status');
  const dashboard = document.querySelector('#dashboard');
  const endpoint = window.CHECKOFF_DATA_URL || 'checkoffs.json';

  // Optional sources may augment a valid dashboard, but must never replace it
  // with an error. Keep this boundary shared by student and staff views.
  async function loadSupplements(data, base = '') {
    const unavailable = [], absent = new Map();
    const sources = window.Exam3Review
      ? [{name: 'Exam 3', file: 'exam3.json', exam: 3, adapter: window.Exam3Review},
         {name: 'Exam Retry', file: 'exam_retry.json', exam: 'retry', adapter: window.Exam3Review}] : [];
    for (const source of sources) {
      try {
        const extra = await source.adapter.load(`${base}${source.file}`, source.exam);
        if (extra) data = source.adapter.merge(data, extra);
        else absent.set(source.name, source.adapter.questionStandards?.(source.exam) ?? []);
      } catch {
        unavailable.push(source.name);
      }
    }
    return {data, unavailable, absent};
  }

  function validatePayload(data) {
    if (!data || typeof data !== 'object') throw new Error('The checkoff data is not an object.');
    if (![3, 4, 5, 6].includes(data.schema_version)) throw new Error('The checkoff data uses an unsupported schema.');
    if (!data.student || typeof data.student.netid !== 'string') throw new Error('Student information is missing.');
    if (typeof data.worksheet !== 'string' || !data.worksheet) throw new Error('Worksheet information is missing.');
    if (!Array.isArray(data.standards) || data.standards.length === 0) throw new Error('No standards were provided.');
    const updatedAt = new Date(data.updated_at);
    if (Number.isNaN(updatedAt.getTime())) throw new Error('The update time is invalid.');
    const unmappedColumns = data.schema_version === 6 ? data.unmapped_columns : [];
    if (!Array.isArray(unmappedColumns) || unmappedColumns.length > 701) {
      throw new Error('Pending Sheet mappings are malformed.');
    }
    const uniqueUnmappedColumns = new Set();
    const unsafeHeaderCharacters = /[\u0000-\u001f\u007f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u;
    for (const column of unmappedColumns) {
      if (typeof column !== 'string' || column.trim().length === 0 ||
          Array.from(column).length > 200 || unsafeHeaderCharacters.test(column) ||
          uniqueUnmappedColumns.has(column)) {
        throw new Error('Pending Sheet mappings are malformed.');
      }
      uniqueUnmappedColumns.add(column);
    }
    for (const standard of data.standards) {
      if (!standard || typeof standard.id !== 'string' ||
          typeof standard.name !== 'string' || !Array.isArray(standard.checkmarks)) {
        throw new Error('A standard is malformed.');
      }
      for (const checkmark of standard.checkmarks) {
        if (!checkmark || !['green', 'purple', 'shiny_purple'].includes(checkmark.kind) || !allowedStatuses.has(checkmark.status) ||
            typeof checkmark.label !== 'string' || !Array.isArray(checkmark.requirements) ||
            checkmark.requirements.length === 0) {
          throw new Error(`A checkmark in ${standard.id} is malformed.`);
        }
        if (checkmark.kind === 'green') {
          const manual = checkmark.requirements.find(item => item && item.id === 'manual');
          const autograder = checkmark.requirements.find(item => item && item.id === 'autograder');
          const manualOnly = checkmark.requirements.length === 1 && manual && !autograder;
          const manualAndAutograder = checkmark.requirements.length === 2 && manual && autograder &&
            autograderStatuses.has(autograder.status);
          if ((!manualOnly && !manualAndAutograder) || !allowedStatuses.has(manual.status) ||
              !Array.isArray(manual.details)) {
            throw new Error(`The requirements in ${checkmark.label} are malformed.`);
          }
        } else {
          const score = checkmark.requirements[0];
          if (checkmark.requirements.length !== 1 || !score || score.id !== 'exam_score' ||
              score.source !== 'gradescope_exam' || score.status !== checkmark.status) {
            throw new Error(`The exam result in ${checkmark.label} is malformed.`);
          }
        }
      }
    }
    return { updatedAt, unmappedColumns };
  }

  function make(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }

  function autograderLabel(status) {
    return {
      passed: 'Passed',
      failed: 'Not passed yet',
      pending: 'Running',
      error: 'Autograder error',
      not_submitted: 'No submission',
      not_configured: 'Not connected yet',
      not_found: 'Student record not found'
    }[status];
  }

  function renderLabRequirements(requirements, body) {
    const list = make('ul', 'source-requirements');
    for (const requirement of requirements) {
      const row = make('li', `source-requirement ${requirement.id} ${requirement.status}`);
      const label = make('span', 'source-requirement-name', requirement.label);
      const text = requirement.id === 'manual'
        ? (requirement.status === 'complete' ? 'Complete' : 'Incomplete')
        : autograderLabel(requirement.status);
      row.append(label, make('strong', 'source-requirement-status', text));
      if (requirement.id === 'manual' && requirement.details.length > 1) {
        const details = document.createElement('details');
        details.className = 'requirements';
        details.append(make('summary', '', `${requirement.details.length} sheet entries`));
        const detailList = make('ul', 'requirement-list');
        for (const detail of requirement.details) {
          const detailStatus = detail.status === 'complete' ? 'Complete' : 'Incomplete';
          detailList.append(make('li', detail.status, `${detail.label}: ${detailStatus}`));
        }
        details.append(detailList);
        row.append(details);
      }
      list.append(row);
    }
    body.append(list);
  }

  function allocateStandard(checkmarks) {
    const priority = { purple: 0, shiny_purple: 1, green: 2 };
    const earned = checkmarks.filter(item => item.status === 'complete');
    const hasEarlierExamPurple = earned.some(item => item.kind !== 'green' && /^exam[123]-q\d+/.test(item.id || ''));
    const excludedRetry = new Set(earned.filter(item =>
      hasEarlierExamPurple && item.kind !== 'green' && item.id?.startsWith('examretry-q')
    ));
    const eligible = earned.filter(item => !excludedRetry.has(item));
    const linked = [...eligible].sort((a, b) => priority[a.kind] - priority[b.kind]).slice(0, 2);
    const shiny = eligible.filter(item => item.kind === 'shiny_purple' && !linked.includes(item));
    const redundant = new Set(earned.filter(item => !linked.includes(item) && !shiny.includes(item)));
    return { earned, linked, shiny, excludedRetry, redundant };
  }

  function allocationLabel(checkmark, allocation) {
    if (allocation.excludedRetry.has(checkmark)) {
      return 'Does not count because this standard already has purple credit from Exams 1–3';
    }
    if (allocation.redundant.has(checkmark)) {
      return 'Does not count because both standard-linked boxes are filled';
    }
    if (allocation.linked.includes(checkmark)) return 'Counts in standard-linked box';
    if (allocation.shiny.includes(checkmark)) return 'Counts in shiny pool (overflow)';
    return 'Does not count';
  }

  function checkmarkKindLabel(kind) {
    return { green: 'Green', purple: 'Purple', shiny_purple: 'Shiny purple' }[kind];
  }

  function renderCompactCheckmark(checkmark, label, redundant = false) {
    const color = checkmarkKindLabel(checkmark.kind);
    const mark = make(
      'span', `checkmark ${checkmark.kind}`,
      checkmark.kind === 'shiny_purple' ? '✦' : '✓'
    );
    if (redundant) mark.classList.add('redundant-mark');
    const description = `${color}: ${checkmark.label}. ${label}`;
    mark.title = description;
    mark.setAttribute('role', 'img');
    mark.setAttribute('aria-label', description);
    return mark;
  }

  function renderLinkedBoxes(allocation, compact = false) {
    const boxes = make('div', 'linked-boxes');
    if (!compact) boxes.append(make('strong', '', 'Standard-linked boxes'));
    for (let index = 0; index < 2; index += 1) {
      const linked = allocation.linked[index];
      const box = linked
        ? renderCompactCheckmark(linked, 'Counts in standard-linked box')
        : make('span', 'checkmark empty-box', '–');
      if (!linked) box.setAttribute('aria-label', 'Empty standard-linked box');
      if (!compact) {
        box.className = `linked-box ${linked ? linked.kind : 'empty-box'}`;
        box.textContent = linked ? checkmarkKindLabel(linked.kind) : 'Empty';
      }
      boxes.append(box);
    }
    return boxes;
  }

  function renderOverview(data, allocations) {
    const overview = document.querySelector('#checkmark-overview');
    const headings = make('div', 'overview-row overview-heading');
    headings.append(
      make('strong', '', 'Standard'),
      make('strong', '', 'Linked boxes'),
      make('strong', '', 'All earned checkmarks')
    );
    overview.append(headings);
    const pool = make('div', 'shiny-pool');
    let shinyCount = 0;
    for (const group of displayStandardGroups(data.standards)) {
      const row = make('div', 'overview-row');
      const link = make('a', '', group.id);
      link.href = `#standard-${group.id}`;
      const boxes = make('div', 'overview-linked-groups');
      const marks = make('div', 'compact-marks');
      for (const {standard, index} of group.members) {
        const allocation = allocations[index];
        const linked = renderLinkedBoxes(allocation, true);
        if (group.members.length > 1) linked.prepend(make('span', 'overview-standard-label', standard.id));
        boxes.append(linked);
        for (const item of allocation.earned) {
          marks.append(renderCompactCheckmark(item, `${standard.id}: ${allocationLabel(item, allocation)}`, allocation.redundant.has(item)));
        }
        for (const item of allocation.shiny) {
          pool.append(renderCompactCheckmark(item, `${standard.id}: Counts in shiny pool (overflow)`));
          shinyCount += 1;
        }
      }
      if (marks.children.length === 0) marks.append(make('span', 'note', 'None yet'));
      row.append(link, group.members.length > 1 ? boxes : boxes.children[0], marks);
      overview.append(row);
    }
    pool.prepend(make('strong', '', 'Shiny pool (overflow)'));
    if (shinyCount === 0) pool.append(make('span', 'note', 'No overflow yet'));
    overview.append(pool);
  }

  // Display S8 and S9 together while retaining each standard's own allocation.
  function displayStandardGroups(standards) {
    const combine = standards.some(s => s.id === 'S8') && standards.some(s => s.id === 'S9');
    const groups = new Map();
    standards.forEach((standard, index) => {
      const id = combine && ['S8', 'S9'].includes(standard.id) ? 'S8/9' : standard.id;
      if (!groups.has(id)) groups.set(id, {id, members: []});
      groups.get(id).members.push({standard, index});
    });
    return [...groups.values()];
  }

  function renderAssignments(data, allocations, { absent, unavailable }) {
    const overview = document.querySelector('#assignment-overview');
    if (!overview) return; // Older generated pages remain compatible with the shared script.
    const groups = new Map();
    data.standards.forEach((standard, index) => {
      for (const mark of standard.checkmarks) {
        const match = /^(?:(exam|lab)(\d+)|examretry)-(?:q|s)(\d+)/.exec(mark.id || '');
        const name = match?.[1] ? `${match[1] === 'exam' ? 'Exam' : 'Lab'} ${match[2]}`
          : mark.label.split(' · ')[0];
        if (!groups.has(name)) groups.set(name, []);
        groups.get(name).push({ mark, standard, allocation: allocations[index], question: match ? Number(match[3]) : 0 });
      }
    });
    const names = [...new Set([...groups.keys(), ...absent.keys(), ...unavailable])];
    const sortName = name => name === 'Exam Retry' ? 'Exam 3.5' : name;
    names.sort((a, b) => sortName(a).localeCompare(sortName(b), undefined, { numeric: true }));
    const reviewPages = {'Exam 3': 'exam3/', 'Exam Retry': 'exam_retry/'};
    for (const name of names) {
      const row = make('div', 'assignment-row');
      const heading = make('h3', '', name);
      row.append(heading);
      const marks = groups.get(name);
      if (!marks) {
        if (unavailable.includes(name)) {
          row.append(make('span', 'note', 'Unavailable — showing other results. Try refreshing.'));
        } else {
          const slots = make('div', 'assignment-slots');
          for (const [index, standard] of absent.get(name).entries()) {
            const slot = make('span', 'assignment-slot');
            const box = make('span', 'checkmark empty-box', '–');
            box.setAttribute('role', 'img');
            box.setAttribute('aria-label', `Question ${index + 1}: No result`);
            slot.append(make('span', 'assignment-standard', standard), box);
            slots.append(slot);
          }
          row.append(slots);
        }
        overview.append(row);
        continue;
      }
      if (reviewPages[name]) {
        const link = make('a', '', name); link.href = reviewPages[name];
        heading.replaceChildren(link);
      }
      const slots = make('div', 'assignment-slots');
      for (const { mark, standard, allocation } of marks.sort((a, b) => a.question - b.question)) {
        const slot = make('a', 'assignment-slot');
        const reviewPage = mark.id?.startsWith('exam3-q') ? 'exam3/' : mark.id?.startsWith('examretry-q') ? 'exam_retry/' : null;
        slot.href = reviewPage ? (mark.status === 'not_graded' ? reviewPage : `${reviewPage}#q${mark.id.split('-q')[1]}`) : `#standard-${standard.id}`;
        const result = mark.status === 'complete' ? allocationLabel(mark, allocation)
          : mark.status === 'not_graded' ? 'Not available yet' : 'Checkmark not earned';
        slot.title = `${mark.label} · ${standard.id}: ${result}`;
        slot.setAttribute('aria-label', `${slot.title}. View details.`);
        const symbol = mark.status === 'complete' ? renderCompactCheckmark(mark, result, allocation.redundant.has(mark))
          : make('span', 'checkmark empty-box', mark.status === 'not_graded' ? '?' : '–');
        symbol.setAttribute('aria-hidden', 'true');
        slot.append(make('span', 'assignment-standard', standard.id), symbol);
        slots.append(slot);
      }
      row.append(slots);
      overview.append(row);
    }
    if (names.length === 0) overview.append(make('p', 'note', 'No assignment checkmarks available yet.'));
  }

  function renderCheckmark(checkmark, allocation) {
    const item = make('li', `mapped-checkoff ${checkmark.kind} ${checkmark.status}`);
    const redundant = allocation.redundant.has(checkmark);
    const earnedSymbol = checkmark.kind === 'shiny_purple' ? '✦' : '✓';
    const mark = make(
      'span', `checkmark ${checkmark.kind} ${checkmark.status === 'complete' ? 'earned' : 'unearned'}`,
      checkmark.status === 'complete' ? earnedSymbol : '–'
    );
    if (redundant) mark.classList.add('redundant-mark');
    mark.setAttribute('aria-hidden', 'true');
    const body = make('div', 'checkoff-body');
    body.append(make('strong', 'checkoff-name', checkmark.label));
    const status = {
      complete: `${checkmarkKindLabel(checkmark.kind)} checkmark earned${redundant ? ', but redundant' : ''}`,
      not_graded: 'Score not available yet',
      incomplete: checkmark.requirements[0].outcome === 'blank' ? 'Blank' : 'Checkmark not earned'
    }[checkmark.status];
    body.append(make('span', 'checkoff-status', status));
    if (checkmark.status === 'complete') {
      body.append(make('span', 'checkoff-allocation', allocationLabel(checkmark, allocation)));
    }

    if (checkmark.kind === 'green') renderLabRequirements(checkmark.requirements, body);
    item.append(mark, body);
    return item;
  }

  function renderUnmappedColumns(unmappedColumns) {
    const section = document.querySelector('#unmapped-columns-section');
    if (!section) {
      if (unmappedColumns.length > 0) {
        throw new Error('The dashboard page does not support pending Sheet mappings.');
      }
      return;
    }
    if (unmappedColumns.length === 0) {
      section.hidden = true;
      return;
    }
    const list = document.querySelector('#unmapped-columns');
    if (!list) throw new Error('The dashboard page is missing its pending mapping list.');
    for (const column of unmappedColumns) {
      const item = make('li', 'pending-mapping');
      item.append(
        make('strong', 'pending-mapping-name', column),
        make('span', 'pending-mapping-note',
          'Awaiting course-staff mapping. This column does not earn a checkmark.')
      );
      list.append(item);
    }
    section.hidden = false;
  }

  function render({ data, absent, unavailable }, updatedAt, unmappedColumns) {
    document.querySelector('.summary-strip span').textContent = 'Checkmarks earned';
    document.querySelector('#dashboard-description').textContent =
      'Your lab checkoffs, autograder results, and available exam checkmarks, mapped to course standards.';
    document.querySelector('#completion-note').textContent =
      'Lab green checkmarks require the listed Lab sources. Manual-only Lab opportunities have no autograded component. Exam 1 scores over 0.8 earn their mapped purple or shiny-purple checkmark. Exam 2 requires fully correct parts: Q1 at least 4 of 5, Q2 at least 7 of 8, Q3 at least 5 of 6, and all parts for other questions except Q8. Q8 earns one shiny-purple mark for all 4 parts correct; otherwise, parts 8.1 and 8.2 correct earn one purple mark. ' +
      'Exam Retry credit counts only in standards without a purple or shiny-purple checkmark from Exams 1–3.';
    document.querySelector('#student-netid').textContent = data.student.netid;
    document.querySelector('#worksheet').textContent = data.worksheet;
    const time = document.querySelector('#updated-at');
    time.dateTime = data.updated_at;
    time.textContent = updatedAt.toLocaleString(undefined, { timeZoneName: 'short' });
    renderUnmappedColumns(unmappedColumns);

    let earned = 0;
    let available = 0;
    const allocations = data.standards.map(standard => allocateStandard(standard.checkmarks));
    renderOverview(data, allocations);
    renderAssignments(data, allocations, { absent, unavailable });
    const standards = document.querySelector('#standards');
    for (const group of displayStandardGroups(data.standards)) {
      const article = make('article', 'standard');
      article.id = `standard-${group.id}`;
      article.append(make('p', 'standard-id', group.id));
      for (const {standard, index: standardIndex} of group.members) {
        const allocation = allocations[standardIndex];
        const detail = make('section', 'standard-detail');
        if (group.members.length > 1) detail.id = `standard-${standard.id}`;
        detail.append(make('h3', '', group.members.length > 1 ? `${standard.id}: ${standard.name}` : standard.name));
        detail.append(renderLinkedBoxes(allocation));
        const overflow = make('div', 'shiny-pool');
        overflow.append(make('strong', '', 'Shiny overflow'));
        if (!allocation.shiny.length) overflow.append(make('span', 'note', 'None yet'));
        for (const item of allocation.shiny) {
          overflow.append(renderCompactCheckmark(item, 'Counts in shiny pool (overflow)'));
        }
        detail.append(overflow);
        const list = make('ul', 'mapped-checkoffs');
        if (standard.checkmarks.length === 0) {
          list.append(make('li', 'empty', 'No mapped checkoff opportunities are in the sheet yet.'));
        } else {
          for (const checkmark of standard.checkmarks) list.append(renderCheckmark(checkmark, allocation));
        }
        detail.append(list);
        article.append(detail);
        earned += allocation.earned.length;
        available += standard.checkmarks.length;
      }
      standards.append(article);
    }
    document.querySelector('#earned-total').textContent = `${earned} of ${available}`;
    statusElement.hidden = true;
    dashboard.hidden = false;
  }

  function renderStaffIndex(root) {
    const search = root.querySelector('#student-search');
    const toggle = root.querySelector('#toggle-checkmarks');
    const rows = [...root.querySelectorAll('tbody tr')];
    const standardIds = [...root.querySelectorAll('[data-standard]')].map(cell => cell.dataset.standard);
    const sortValues = new Map();
    const headers = [...root.querySelectorAll('thead th')].filter(header => !header.className.split(' ').includes('staff-line-number'));
    const sortKeys = headers.map(header => header.dataset.sort || header.dataset.standard);
    const rosterKeys = sortKeys.filter((_, index) => headers[index].dataset.rosterColumn !== undefined);
    const searchKeys = ['netid', ...rosterKeys];
    const identityKeys = new Set(searchKeys);
    const identityValues = new Map(rows.map(row => {
      const values = { netid: row.dataset.netid };
      row.querySelectorAll('.staff-roster-value').forEach((cell, index) => {
        values[rosterKeys[index]] = cell.textContent;
      });
      return [row, values];
    }));
    let sortKey = 'netid';
    let ascending = true;
    const sortButtons = headers.map((header, index) => {
      const label = header.textContent;
      const button = make('button', 'staff-sort', label);
      header.textContent = '';
      header.append(button);
      button.addEventListener('click', () => {
        const key = sortKeys[index];
        ascending = sortKey === key ? !ascending : identityKeys.has(key);
        sortKey = key;
        sortRows();
      });
      return { header, button, label };
    });

    function sortRows() {
      const ordered = [...rows].sort((a, b) => {
        const tie = a.dataset.netid.localeCompare(b.dataset.netid);
        if (identityKeys.has(sortKey)) {
          const left = identityValues.get(a)[sortKey] || '';
          const right = identityValues.get(b)[sortKey] || '';
          if (!left || !right) return !left ? (!right ? tie : 1) : -1;
          const comparison = left.localeCompare(right, undefined, { sensitivity: 'base' });
          return (ascending ? comparison : -comparison) || tie;
        }
        const left = sortValues.get(a)?.[sortKey];
        const right = sortValues.get(b)?.[sortKey];
        // Unavailable and non-applicable summaries stay last in either direction.
        if (left == null || right == null) return left == null ? (right == null ? tie : 1) : -1;
        return (ascending ? left - right : right - left) || tie;
      });
      const body = root.querySelector('tbody');
      for (const row of ordered) body.append(row);
      sortButtons.forEach(({ header, button, label }, index) => {
        const active = sortKeys[index] === sortKey;
        header.setAttribute('aria-sort', active ? (ascending ? 'ascending' : 'descending') : 'none');
        button.textContent = `${label}${active ? (ascending ? ' ↑' : ' ↓') : ' ↕'}`;
      });
    }

    const loaded = new Set();
    let showing = false;
    let loading = false;

    function setShowing(value) {
      showing = value;
      root.dataset.checkmarksVisible = String(value);
      if (!showing && !identityKeys.has(sortKey)) {
        // Grade-based ordering itself can disclose information after hiding.
        sortKey = 'netid';
        ascending = true;
        sortRows();
      }
      for (const cell of root.querySelectorAll('.staff-private')) cell.hidden = !showing;
      toggle.textContent = showing ? 'Hide checkmarks' : 'Show checkmarks';
      toggle.setAttribute('aria-expanded', String(showing));
    }

    function privateCell() {
      const cell = make('td', 'staff-private');
      cell.hidden = !showing;
      return cell;
    }

    function replaceCells(row, cells) {
      for (const cell of [...row.querySelectorAll('.staff-private')]) cell.remove();
      row.append(...cells);
    }

    function rowMessage(row, message) {
      const cell = privateCell();
      cell.colSpan = standardIds.length + 3;
      cell.textContent = message;
      replaceCells(row, [cell]);
    }

    function fillRow(row, data, updatedAt, unavailable = []) {
      const allocations = data.standards.map(standard => allocateStandard(standard.checkmarks));
      const purple = allocations.reduce((sum, allocation) => sum + allocation.shiny.length +
        allocation.linked.filter(mark => mark.kind !== 'green').length, 0);
      const missing = allocations.reduce((sum, allocation) => sum + 2 - allocation.linked.length, 0);
      const totals = [purple, missing].map(value => {
        const cell = privateCell();
        cell.classList.add('staff-total');
        cell.textContent = String(value);
        cell.title = `Last synced: ${updatedAt.toLocaleString()}`;
        return cell;
      });
      if (unavailable.length) {
        const message = `Partial results: ${unavailable.join(', ')} unavailable. Hide and show checkmarks to retry.`;
        totals[0].append(make('span', 'note', message));
        totals.forEach(cell => { cell.title += ` · ${message}`; });
      }
      const cells = standardIds.map(id => {
        const cell = privateCell();
        const index = data.standards.findIndex(standard => standard.id === id);
        if (index < 0) {
          cell.textContent = 'N/A';
          cell.title = 'This standard does not apply to this student.';
          return cell;
        }
        const allocation = allocations[index];
        cell.append(renderLinkedBoxes(allocation, true));
        return cell;
      });
      const overflow = privateCell();
      const pool = make('div', 'compact-marks');
      const shinyCount = allocations.reduce((sum, allocation) => sum + allocation.shiny.length, 0);
      if (!shinyCount) pool.append(make('span', 'note', '—'));
      allocations.forEach((allocation, index) => {
        for (const mark of allocation.shiny) {
          pool.append(renderCompactCheckmark(mark, `${data.standards[index].id}: Counts in shiny pool (overflow)`));
        }
      });
      const values = { purple, missing, shiny: shinyCount };
      data.standards.forEach((standard, index) => {
        const linked = allocations[index].linked;
        // Lexicographic order of linked boxes: purple (including shiny), purple + green, shiny.
        values[standard.id] = linked.filter(mark => mark.kind !== 'green').length * 100 +
          linked.length * 10 +
          linked.filter(mark => mark.kind === 'shiny_purple').length;
      });
      sortValues.set(row, values);
      overflow.append(pool);
      replaceCells(row, [...totals, ...cells, overflow]);
    }

    async function loadRows() {
      if (loading) return;
      loading = true;
      const pending = rows.filter(row => !loaded.has(row));
      for (const row of pending) if (!sortValues.has(row)) rowMessage(row, 'Loading…');
      async function worker() {
        while (pending.length) {
          const row = pending.shift();
          try {
            const response = await fetch(`./${row.dataset.netid}/checkoffs.json`, {
              credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' }
            });
            if (!response.ok) throw new Error(`Request failed (${response.status}).`);
            const data = await response.json();
            const { updatedAt } = validatePayload(data);
            if (data.student.netid !== row.dataset.netid ||
                data.standards.some(standard => !standardIds.includes(standard.id))) {
              throw new Error('The student summary does not match this index.');
            }
            const result = await loadSupplements(data, `./${row.dataset.netid}/`);
            fillRow(row, result.data, updatedAt, result.unavailable);
            if (!result.unavailable.length) loaded.add(row);
          } catch (error) {
            rowMessage(row, `Unavailable: ${error.message} Hide and show checkmarks to retry.`);
          }
        }
      }
      // Bound requests so a class-sized index does not flood the server.
      await Promise.all(Array.from({ length: 6 }, worker));
      loading = false;
      sortRows();
    }

    search.addEventListener('input', () => {
      const query = search.value.trim().toLowerCase();
      let matches = 0;
      for (const row of rows) {
        const values = identityValues.get(row);
        row.hidden = !searchKeys.map(key => values[key] || '').join(' ').toLowerCase().includes(query);
        if (!row.hidden) matches += 1;
      }
      root.querySelector('#student-count').textContent = `${matches} of ${rows.length} students`;
      root.querySelector('#no-students').hidden = matches !== 0;
    });
    toggle.addEventListener('click', () => {
      setShowing(!showing);
      if (showing) void loadRows();
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') setShowing(false);
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) setShowing(false);
    });
    window.addEventListener('pagehide', () => setShowing(false));
    window.addEventListener('pageshow', () => setShowing(false));
    sortRows();
    toggle.disabled = false;
  }

  const staffIndex = document.querySelector('#staff-index');
  if (staffIndex) {
    renderStaffIndex(staffIndex);
    return;
  }

  fetch(endpoint, { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } })
    .then(response => {
      if (!response.ok) throw new Error(`Request failed (${response.status}).`);
      return response.json();
    })
    .then(async data => {
      const validated = validatePayload(data);
      const result = await loadSupplements(data);
      render(result, validated.updatedAt, validated.unmappedColumns);
    })
    .catch(error => {
      statusElement.textContent = `Unable to load checkoffs. ${error.message} Please refresh or contact course staff.`;
      statusElement.classList.add('error');
    });
})();
