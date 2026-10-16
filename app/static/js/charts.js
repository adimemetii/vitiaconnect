document.addEventListener('DOMContentLoaded', () => {
  const data = window.PUBLIC_STATS;
  if (!data || !window.Plotly) return;
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const draw = () => {
    const ink = css('--ink') || '#16324f';
    const muted = css('--muted') || '#688094';
    const line = css('--line') || '#dfe8ef';
    const brand = css('--brand-600') || '#0f9f9a';
    const layout = { paper_bgcolor: 'transparent', plot_bgcolor: 'transparent', font: { family: 'Inter', color: muted, size: 11 }, margin: { l: 38, r: 10, t: 10, b: 32 }, xaxis: { showgrid: false, color: muted, automargin: true }, yaxis: { gridcolor: line, zeroline: false, color: muted, dtick: 1, tickformat: 'd', rangemode: 'tozero' } };
    Plotly.react('public-trend', [{ x: data.daily.map(item => item.label), y: data.daily.map(item => item.count), type: 'scatter', mode: 'lines+markers', line: { color: brand, width: 3, shape: 'spline' }, marker: { color: ink, line: { color: brand, width: 2 }, size: 7 }, fill: 'tozeroy', fillcolor: 'rgba(15,159,154,.13)' }], layout, { displayModeBar: false, responsive: true });
    Plotly.react('public-status', [{ labels: data.status_counts.map(item => item.label), values: data.status_counts.map(item => item.value), type: 'pie', hole: .68, marker: { colors: ['#f59e0b', '#2563eb', '#0f9f9a', '#159b83', '#d55f4b'] }, textinfo: 'none', hovertemplate: '%{label}: %{value}<extra></extra>' }], { ...layout, showlegend: true, legend: { orientation: 'h', y: -.05, font: { size: 9, color: muted } }, margin: { l: 10, r: 10, t: 10, b: 48 } }, { displayModeBar: false, responsive: true });
  };
  draw();
  window.addEventListener('vc-theme-change', () => setTimeout(draw, 60));
});
