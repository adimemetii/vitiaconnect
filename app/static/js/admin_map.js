document.addEventListener('DOMContentLoaded', async () => {
  const element = document.querySelector('#admin-map');
  if (!element || !window.L || !window.VCMap) return;
  try {
    const response = await fetch(element.dataset.endpoint);
    if (!response.ok) throw new Error('Admin map request failed');
    const payload = await response.json();
    if (!Array.isArray(payload.reports)) throw new Error('Invalid admin map data');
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
      payload.reports.filter(report => (!query || String(report.tracking_code || '').toLowerCase().includes(query) || String(report.category || '').toLowerCase().includes(query)) && (!category || report.category === category) && (!status || report.status === status)).forEach(report => {
        if (report.latitude == null || report.longitude == null) return;
        const marker = L.circleMarker([report.latitude, report.longitude], { radius: 8, color: '#fff', weight: 2, fillColor: colors[report.status] || '#2563eb', fillOpacity: .95 }).addTo(map);
        marker.bindPopup(`<strong>${escapeHtml(report.tracking_code)}</strong><br>${escapeHtml(report.category)}<br><span>${escapeHtml(report.status_label)}</span><br><a href="/admin/raportimet/${report.id}">Hap raportimin →</a>`);
        layers.push(marker);
      });
    };
    document.querySelectorAll('#map-search').forEach(input => input.addEventListener('input', render));
    document.querySelectorAll('#map-category,#map-status').forEach(input => input.addEventListener('change', render));
    document.querySelector('#reset-filters')?.addEventListener('click', () => { document.querySelectorAll('#map-search,#map-category,#map-status').forEach(input => { input.value = ''; }); render(); });
    render();
  } catch (error) {
    element.textContent = 'Harta nuk mund të ngarkohet tani. Provo përsëri.';
  }
});
