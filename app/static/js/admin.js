document.addEventListener('DOMContentLoaded', () => {
  const selectAll = document.querySelector('[data-select-all]');
  const rowChecks = [...document.querySelectorAll('input[name="report_ids"]')];
  selectAll?.addEventListener('change', () => {
    rowChecks.forEach(input => { input.checked = selectAll.checked; });
  });
  rowChecks.forEach(input => input.addEventListener('change', () => {
    if (selectAll) selectAll.checked = rowChecks.length > 0 && rowChecks.every(item => item.checked);
  }));

  const data = window.ADMIN_DATA;
  const loading = [...document.querySelectorAll('[data-admin-chart-loading]')];
  const error = document.querySelector('[data-admin-chart-error]');
  const charts = [...document.querySelectorAll('[aria-busy="true"]')];
  const finish = () => {
    loading.forEach(item => { item.hidden = true; });
    charts.forEach(item => { item.setAttribute('aria-busy', 'false'); });
  };
  const showError = () => {
    finish();
    if (error) error.hidden = false;
  };
  if (!data || !window.Plotly) {
    showError();
    return;
  }
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const setEmpty = (id, emptyId, visible) => {
    const chart = document.getElementById(id);
    const empty = document.getElementById(emptyId);
    if (chart) chart.hidden = visible;
    if (empty) empty.hidden = !visible;
  };
  const draw = () => {
    try {
      const ink = css('--ink') || '#17324d';
      const muted = css('--muted') || '#6b7b8f';
      const line = css('--line') || '#dfe8f0';
      const brand = css('--brand-600') || '#1769aa';
      const teal = '#7b7fdb';
      const smallScreen = window.innerWidth < 600;
      const base = { paper_bgcolor: 'transparent', plot_bgcolor: 'transparent', font: { family: 'Inter', color: muted, size: 10 }, margin: { l: 40, r: 12, t: 10, b: smallScreen ? 52 : 34 }, xaxis: { showgrid: false, color: muted, automargin: true }, yaxis: { gridcolor: line, zeroline: false, color: muted, dtick: 1, tickformat: 'd', rangemode: 'tozero', automargin: true } };
      const daily = data.daily || [];
      const categories = data.category_counts || [];
      const statuses = data.status_counts || [];
      setEmpty('admin-trend', 'admin-trend-empty', !daily.length);
      setEmpty('admin-category', 'admin-category-empty', !categories.length);
      setEmpty('admin-status', 'admin-status-empty', !statuses.length);
      if (error) error.hidden = true;
      const renders = [];
      if (daily.length) renders.push(Plotly.react('admin-trend', [{ x: daily.map(item => item.label), y: daily.map(item => item.count), type: 'scatter', mode: 'lines+markers', line: { color: brand, width: 3, shape: 'spline' }, marker: { size: 6, color: ink, line: { color: brand, width: 2 } }, fill: 'tozeroy', fillcolor: 'rgba(23,105,170,.12)' }], { ...base, xaxis: { ...base.xaxis, tickmode: 'auto', nticks: smallScreen ? 5 : 10, tickangle: smallScreen ? -38 : 0 } }, { displayModeBar: false, responsive: true }));
      if (categories.length) renders.push(Plotly.react('admin-category', [{ x: categories.map(item => item.value), y: categories.map(item => item.label), type: 'bar', orientation: 'h', marker: { color: teal, line: { color: brand, width: 1 } }, text: categories.map(item => item.value), textposition: 'outside', cliponaxis: false, hovertemplate: '%{y}: %{x}<extra></extra>' }], { ...base, margin: { l: smallScreen ? 150 : 165, r: 24, t: 10, b: 30 }, xaxis: { ...base.xaxis, dtick: 1, tickformat: 'd', rangemode: 'tozero' }, yaxis: { ...base.yaxis, type: 'category', automargin: true, showgrid: false } }, { displayModeBar: false, responsive: true }));
      if (statuses.length) renders.push(Plotly.react('admin-status', [{ labels: statuses.map(item => item.label), values: statuses.map(item => item.value), type: 'pie', hole: .65, marker: { colors: ['#f59e0b', brand, teal, '#159b83', '#d55f4b'] }, textinfo: 'none' }], { ...base, showlegend: false, margin: { l: 0, r: 0, t: 0, b: 0 } }, { displayModeBar: false, responsive: true }));
      Promise.all(renders).then(finish).catch(showError);
    } catch (_error) {
      showError();
    }
  };
  draw();
  window.addEventListener('resize', draw, { passive: true });
  window.addEventListener('vc-theme-change', () => setTimeout(draw, 60));
});
