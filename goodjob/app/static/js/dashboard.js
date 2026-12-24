// Filter sheet, collection button and navigation state. Charts live in charts.js.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const form = $('filters'), button = $('collect-btn'), notice = $('collection-notice');

  // Navigation highlight follows the section in the address bar.
  const markSection = () => document.querySelectorAll('.navlink').forEach(link => {
    if (link.getAttribute('href') === (location.hash || '#overview')) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  });
  window.addEventListener('hashchange', markSection);
  markSection();

  if (!form) return; // The database-unavailable page has no dashboard controls.

  function toggleSheet(open) {
    form.toggleAttribute('data-open', open);
    $('filters-backdrop').classList.toggle('hidden', !open);
    $('filters-open').setAttribute('aria-expanded', String(open));
    document.body.style.overflow = open ? 'hidden' : '';
    if (open) {
      form.setAttribute('role', 'dialog');
      form.setAttribute('aria-modal', 'true');
      form.elements.days.focus();
    } else {
      form.removeAttribute('role');
      form.removeAttribute('aria-modal');
      $('filters-open').focus();
    }
  }
  $('filters-open').addEventListener('click', () => toggleSheet(true));
  $('filters-backdrop').addEventListener('click', () => toggleSheet(false));
  form.querySelectorAll('[data-close-filters]').forEach(item => item.addEventListener('click', () => toggleSheet(false)));
  window.matchMedia('(min-width: 768px)').addEventListener('change', event => {
    if (event.matches && form.hasAttribute('data-open')) toggleSheet(false);
  });
  form.addEventListener('keydown', event => {
    if (!form.hasAttribute('data-open')) return;
    if (event.key === 'Escape') toggleSheet(false);
    if (event.key !== 'Tab') return;
    const items = [...form.querySelectorAll('button, select, input, a[href]')];
    const edge = event.shiftKey ? items[0] : items.at(-1);
    if (document.activeElement === edge) {
      event.preventDefault();
      (event.shiftKey ? items.at(-1) : items[0]).focus();
    }
  });

  function summarize() {
    const { days, role, work_arrangement, skill, search } = form.elements;
    const extra = [work_arrangement, skill, search].filter(field => field.value.trim()).length;
    $('filters-summary').textContent = `Last ${days.value} days · ${role.value || 'All roles'}${extra ? ` · +${extra} more` : ''}`;
  }
  form.addEventListener('input', summarize);
  summarize();

  // The status endpoint marks its message with data-state; anything else is a request error.
  function syncCollection() {
    const state = $('scrape-feedback').querySelector('[data-state]')?.dataset.state || 'error';
    notice.dataset.state = button.dataset.state = state;
    notice.querySelector('.icon').textContent =
      { running: 'sync', completed: 'check_circle', failed: 'warning', error: 'warning' }[state] || 'info';
    button.disabled = state === 'running' || state === 'not_configured';
    button.querySelector('[data-label]').textContent = state === 'running' ? 'Collecting…' : 'Collect new jobs';
  }
  syncCollection();

  document.addEventListener('htmx:afterSettle', event => {
    if (event.detail.target.id === 'scrape-feedback') syncCollection();
  });
  // Dim results while a filter change loads, but not for the 60-second background refresh.
  document.addEventListener('htmx:beforeRequest', event => {
    if (event.detail.elt === form && event.detail.requestConfig.triggeringEvent) $('dashboard-content').setAttribute('aria-busy', 'true');
  });
  document.addEventListener('htmx:afterRequest', event => {
    if (event.detail.elt === form) $('dashboard-content').removeAttribute('aria-busy');
  });
})();
