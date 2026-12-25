/* Navigation context is only a link destination; Apache still authorizes every student URL. */
(() => {
  const nav = document.querySelector('.course-nav');
  if (!nav) return;
  const root = new URL(nav.dataset.root, location.href);
  const onStaffIndex = Boolean(document.querySelector('#staff-index'));
  const pathMatch = location.pathname.match(/\/students\/([a-z]{2,3}[0-9]+)\/(?:(exam3|exam_retry|exam4)\/)?(?:index\.html)?$/);
  const candidate = pathMatch?.[1] || new URLSearchParams(location.search).get('student');
  const student = !onStaffIndex && /^[a-z]{2,3}[0-9]+$/.test(candidate || '') ? candidate : null;

  async function canAccess(url) {
    try {
      const response = await fetch(url.href, {method: 'HEAD', credentials: 'same-origin', cache: 'no-store', redirect: 'error'});
      return response.ok;
    } catch {
      return false;
    }
  }

  const dashboard = nav.querySelector('[data-page="dashboard"]');
  if (student) {
    const studentDashboard = new URL(`students/${student}/`, root);
    dashboard.href = studentDashboard.href;
    dashboard.removeAttribute('aria-disabled');
    const calculator = new URL(`grade_calculator/?student=${student}`, root);
    const short = nav.dataset.course === '5581' || new URLSearchParams(location.search).get('course') === '5581';
    if (short) calculator.searchParams.set('course', '5581');
    nav.querySelector('[data-page="calculator"]').href = calculator.href;
    // The generated dashboard already knows which reviews this student can open.
    const reviews = nav.dataset.reviews?.split(' ');
    for (const page of ['exam3', 'exam_retry', 'exam4']) {
      const exam = nav.querySelector(`[data-page="${page}"]`);
      if (!exam) continue;
      if (short) { exam.remove(); continue; }
      exam.removeAttribute('href');
      exam.setAttribute('aria-disabled', 'true');
      exam.setAttribute('title', `${exam.textContent} is not available.`);
      function enableReview() {
        exam.href = new URL(`${page}/`, studentDashboard).href;
        exam.removeAttribute('aria-disabled');
        exam.removeAttribute('title');
        if (pathMatch?.[2] === page) exam.setAttribute('aria-current', 'page');
      }
      if (reviews) {
        if (reviews.includes(page)) enableReview();
      } else {
        canAccess(new URL(`${page}.json`, studentDashboard)).then(available => {
          if (available) enableReview();
        });
      }
    }
  } else {
    dashboard.removeAttribute('href');
    dashboard.setAttribute('aria-disabled', 'true');
  }

  const indexUrl = new URL('students/', root);
  function addIndexLink() {
    const index = document.createElement('a');
    index.dataset.page = 'index';
    index.href = indexUrl.href;
    index.textContent = 'Index';
    if (onStaffIndex) index.setAttribute('aria-current', 'page');
    nav.prepend(index);
  }

  if (onStaffIndex) {
    addIndexLink();
  } else {
    // Check the protected index with the current session without fetching its HTML.
    canAccess(indexUrl).then(available => { if (available) addIndexLink(); });
  }
})();
