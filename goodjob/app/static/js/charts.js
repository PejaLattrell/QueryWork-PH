(() => {
  'use strict';
  const charts = new Map();
  // Colors belong to a role or arrangement, so filtering never repaints the ones that remain.
  // Checked for color-blind separation and 3:1 contrast on the #F1F4F8 card; re-check before changing.
  const roleColors = { 'Backend Engineer': '#00855D', 'Fullstack Engineer': '#2a78d6', 'Data Engineer': '#d9581c', 'AI/ML Engineer': '#4a3aa7', 'DevOps/Cloud': '#b57a00', 'Frontend Engineer': '#d4578a' };
  const arrangementColors = { Remote: '#00855D', Hybrid: '#2a78d6', 'On-site': '#d9581c' };
  const neutral = '#64748B', surface = '#F1F4F8', grid = '#CBD5E180', ink = '#475569';
  const font = { family: 'Inter, system-ui, sans-serif', size: 12 };
  const dollars = value => value == null ? 'Not disclosed' : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value);
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const base = () => ({ responsive: true, maintainAspectRatio: false, animation: reduceMotion ? false : { duration: 300 }, plugins: { legend: { labels: { color: ink, boxWidth: 8, boxHeight: 8, padding: 14, usePointStyle: true, font } }, tooltip: { backgroundColor: '#0F172A', titleFont: font, bodyFont: font, padding: 10, boxPadding: 4 } }, scales: { x: { grid: { color: grid }, border: { display: false }, ticks: { color: ink, font, maxRotation: 0 } }, y: { beginAtZero: true, grid: { color: grid }, border: { display: false }, ticks: { color: ink, font, precision: 0 } } } });
  function draw(id, type, data, options, empty) {
    const canvas = document.getElementById(id);
    if (!canvas) return;
    if (charts.has(id)) charts.get(id).destroy();
    charts.set(id, new Chart(canvas, { type, data, options }));
    const card = canvas.closest('article');
    card.querySelector('.chart-empty')?.classList.toggle('hidden', !empty);
    card.querySelector('.chart-wrap')?.classList.toggle('hidden', empty);
  }
  function render() {
    const carrier = document.getElementById('chart-data');
    if (!carrier) return;
    if (!window.Chart) {
      document.querySelectorAll('.chart-empty').forEach(element => {
        element.textContent = 'Charts could not load. Check your connection and reload this page.';
        element.classList.remove('hidden');
        element.closest('article').querySelector('.chart-wrap').classList.add('hidden');
      });
      return;
    }
    const { trends, days } = JSON.parse(carrier.textContent);
    const shortDate = day => new Date(day + 'T00:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
    const labels = [];
    const now = new Date();
    for (let offset = days; offset >= 0; offset--) {
      const date = new Date(now);
      date.setUTCDate(date.getUTCDate() - offset);
      labels.push(date.toISOString().slice(0, 10));
    }
    const roles = [...new Set(trends.daily_volume.map(row => row.normalized_role))].sort();
    const lookup = new Map(trends.daily_volume.map(row => [row.post_date + '|' + row.normalized_role, row.job_count]));
    const velocity = base();
    velocity.plugins.legend.position = 'bottom';
    velocity.interaction = { mode: 'index', intersect: false };
    velocity.plugins.tooltip.filter = item => item.raw > 0;
    velocity.scales.x.grid.display = false;
    velocity.scales.x.ticks.maxTicksLimit = 7;
    velocity.scales.x.ticks.callback = function (value) { return labels[value] && shortDate(labels[value]); };
    draw('velocity-chart', 'line', { labels, datasets: roles.map(role => ({ label: role, data: labels.map(day => lookup.get(day + '|' + role) || 0), borderColor: roleColors[role] || neutral, backgroundColor: roleColors[role] || neutral, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, pointHitRadius: 12, tension: 0 })) }, velocity, !roles.length);
    const skills = trends.top_skills.slice(0, 15), skillOptions = base();
    skillOptions.indexAxis = 'y';
    skillOptions.plugins.legend.display = false;
    skillOptions.scales.x.ticks.precision = 0;
    skillOptions.scales.y.grid.display = false;
    skillOptions.scales.y.ticks.autoSkip = false;
    skillOptions.plugins.tooltip.callbacks = { afterLabel: item => 'Avg. annual pay: ' + dollars(skills[item.dataIndex].avg_salary_usd) };
    draw('skills-chart', 'bar', { labels: skills.map(row => row.skill), datasets: [{ label: 'Openings', data: skills.map(row => row.mention_count), backgroundColor: '#00855D', borderRadius: 4, maxBarThickness: 16 }] }, skillOptions, !skills.length);
    const salary = trends.salary_benchmarks, salaryOptions = base();
    salaryOptions.indexAxis = 'y';
    salaryOptions.plugins.legend.position = 'top';
    salaryOptions.scales.y.grid.display = false;
    salaryOptions.scales.x.position = 'top'; // Stays visible when a long list scrolls.
    salaryOptions.scales.x.ticks.callback = value => '$' + Math.round(value / 1000) + 'k';
    salaryOptions.scales.y.ticks.autoSkip = false;
    salaryOptions.plugins.tooltip.callbacks = { label: item => item.dataset.label + ': ' + dollars(item.raw), afterBody: items => salary[items[0].dataIndex].job_count + (salary[items[0].dataIndex].job_count === 1 ? ' opening shows pay' : ' openings show pay') };
    draw('salary-chart', 'bar', { labels: salary.map(row => [row.normalized_role.replace(' Engineer', ''), row.seniority_level || 'Unspecified']), datasets: [['Lowest', 'min_salary', '#6db996'], ['Median', 'median_salary', '#00855D'], ['Highest', 'max_salary', '#004d35']].map(([label, key, color]) => ({ label, data: salary.map(row => row[key]), backgroundColor: color, borderRadius: 2, maxBarThickness: 8 })) }, salaryOptions, !salary.length);
    const order = Object.keys(arrangementColors).concat('Unspecified');
    const split = [...trends.work_arrangements].sort((a, b) => order.indexOf(a.work_arrangement) - order.indexOf(b.work_arrangement)), arrangementOptions = base();
    delete arrangementOptions.scales;
    arrangementOptions.cutout = '66%';
    arrangementOptions.plugins.legend.position = 'right';
    arrangementOptions.plugins.tooltip.callbacks = { label: item => ` ${item.raw} openings` };
    draw('arrangement-chart', 'doughnut', { labels: split.map(row => `${row.work_arrangement} (${Math.round(row.percentage)}%)`), datasets: [{ data: split.map(row => row.job_count), backgroundColor: split.map(row => arrangementColors[row.work_arrangement] || neutral), borderColor: surface, borderWidth: 2, hoverOffset: reduceMotion ? 0 : 4 }] }, arrangementOptions, !split.some(row => row.job_count));
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', render, { once: true });
  else render();
  document.addEventListener('htmx:beforeSwap', event => {
    const target = event.detail.target;
    for (const [id, chart] of charts) {
      const canvas = document.getElementById(id);
      if (canvas && target.contains(canvas) && event.detail.xhr.status < 400) { chart.destroy(); charts.delete(id); }
    }
    if (event.detail.xhr.status >= 400 && target.id === 'scrape-feedback') {
      event.detail.shouldSwap = true;
      event.detail.isError = false;
    }
  });
  document.addEventListener('htmx:afterSettle', event => {
    if (event.detail.target.id === 'dashboard-content' || event.detail.target.id === 'charts-section') render();
  });
  document.addEventListener('htmx:configRequest', event => {
    if (event.detail.path === '/api/v1/scrape/trigger') {
      const token = document.getElementById('scrape-token')?.value;
      if (token) event.detail.headers['X-Scrape-Token'] = token;
    }
    document.getElementById('request-error')?.classList.add('hidden');
  });
  function showError(message) {
    const box = document.getElementById('request-error');
    if (box) { box.textContent = message; box.classList.remove('hidden'); }
  }
  document.addEventListener('htmx:responseError', () => showError('Could not refresh this view. Your previous results are still shown. Try again shortly.'));
  document.addEventListener('htmx:sendError', () => showError('Connection interrupted. Check your network and try again.'));
})();
