document.addEventListener('DOMContentLoaded', async () => {
  const element = document.querySelector('#admin-map');
  if (!element || !window.L || !window.VCMap) return;
  const response = await fetch(element.dataset.endpoint);
  if (!response.ok) return;
  const payload = await response.json();
  const map = VCMap.configure(L.map(element).setView(VCMap.center, 13));
  VCMap.addTiles(map);
  VCMap.drawBoundary(map);
  const layers = [];
  const colors = { pending: '#f59e0b', in_review: '#2563eb', in_progress: '#0f9f9a', resolved: '#16a34a', rejected: '#dc2626' };
  const render = () => {
    layers.splice(0).forEach(layer => map.removeLayer(layer));
    const query = (document.querySelector('#map-search')?.value || '').toLowerCase();
    const category = document.querySelector('#map-category')?.value || '';
    const status = document.querySelector('#map-status')?.value || '';
    payload.reports.filter(report => (!query || report.tracking_code.toLowerCase().includes(query) || report.category.toLowerCase().includes(query)) && (!category || report.category === category) && (!status || report.status === status)).forEach(report => {
      if (report.latitude == null || report.longitude == null) return;
      const marker = L.circleMarker([report.latitude, report.longitude], { radius: 8, color: '#fff', weight: 2, fillColor: colors[report.status] || '#2563eb', fillOpacity: .95 }).addTo(map);
      marker.bindPopup(`<strong>${report.tracking_code}</strong><br>${report.category}<br><span>${report.status_label}</span><br><a href="/admin/raportimet/${report.id}">Hap raportimin →</a>`);
      layers.push(marker);
    });
  };
  document.querySelectorAll('#map-search,#map-category,#map-status').forEach(input => input.addEventListener('input', render));
  document.querySelector('#reset-filters')?.addEventListener('click', () => { document.querySelectorAll('#map-search,#map-category,#map-status').forEach(input => { input.value = ''; }); render(); });
  render();
});
