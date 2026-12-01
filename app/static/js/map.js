document.addEventListener('DOMContentLoaded', async () => {
  const element = document.querySelector('#public-map');
  if (!element || !window.L || !window.VCMap) return;
  try {
    const response = await fetch('/api/reports');
    if (!response.ok) throw new Error('Map data request failed');
    const data = await response.json();
    if (!Array.isArray(data.reports)) throw new Error('Invalid map data');
    const map = VCMap.configure(L.map(element).setView(VCMap.center, 13));
    VCMap.addTiles(map);
    VCMap.drawBoundary(map);
    VCMap.observeSize(map, element);
    const layers = [];
    const colors = { pending: '#f59e0b', in_review: '#2563eb', in_progress: '#0f9f9a', resolved: '#16a34a', rejected: '#dc2626' };
    const escapeHtml = value => String(value ?? '').replace(/[&<>'"]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[character]));
    const render = () => {
      layers.splice(0).forEach(layer => map.removeLayer(layer));
      const query = (document.querySelector('#map-search')?.value || '').toLowerCase();
      const category = document.querySelector('#map-category')?.value || '';
      const status = document.querySelector('#map-status')?.value || '';
      const filtered = data.reports.filter(report =>
        (!query || String(report.tracking_code || '').toLowerCase().includes(query) || String(report.category || '').toLowerCase().includes(query)) &&
        (!category || report.category === category) && (!status || report.status === status));
      filtered.forEach(report => {
        if (report.latitude == null || report.longitude == null) return;
        const circle = L.circleMarker([report.latitude, report.longitude], { radius: report.urgency_score >= 75 ? 10 : 7, color: '#fff', weight: 2, fillColor: colors[report.status] || '#2563eb', fillOpacity: .95 }).addTo(map);
        circle.bindPopup(`<div class="popup-report"><span class="status-badge status-${escapeHtml(report.status)}">${escapeHtml(report.status_label)}</span><h3>Raportim ${escapeHtml(report.tracking_code)}</h3><p>${escapeHtml(report.category)}</p><small>Detajet shfaqen vetëm për autorin dhe administratën.</small></div>`);
        layers.push(circle);
      });
      const count = document.querySelector('#visible-count');
      if (count) count.textContent = filtered.length;
    };
    document.querySelectorAll('#map-search').forEach(input => input.addEventListener('input', render));
    document.querySelectorAll('#map-category,#map-status').forEach(input => input.addEventListener('change', render));
    document.querySelector('#reset-filters')?.addEventListener('click', () => { document.querySelectorAll('#map-search,#map-category,#map-status').forEach(input => { input.value = ''; }); render(); });
    render();
  } catch (error) {
    element.textContent = 'Harta nuk mund të ngarkohet tani. Provo përsëri.';
  }
});
