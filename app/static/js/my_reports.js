document.addEventListener('DOMContentLoaded', async () => {
  const element = document.querySelector('#my-reports-map');
  if (!element || !window.L || !window.VCMap) return;
  try {
    const response = await fetch(element.dataset.endpoint);
    if (!response.ok) throw new Error('User map request failed');
    const payload = await response.json();
    const reports = Array.isArray(payload.reports) ? payload.reports : [];
    const escapeHtml = value => String(value ?? '').replace(/[&<>'"]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[character]));
    const map = VCMap.configure(L.map(element).setView(VCMap.center, 13));
    VCMap.addTiles(map);
    VCMap.drawBoundary(map);
    VCMap.observeSize(map, element);
    const bounds = [];
    reports.forEach(report => {
      if (report.latitude == null || report.longitude == null) return;
      const marker = L.marker([report.latitude, report.longitude]).addTo(map);
      marker.bindPopup(`<strong>${escapeHtml(report.title)}</strong><br><span>${escapeHtml(report.tracking_code)} · ${escapeHtml(report.status_label)}</span>`);
      bounds.push([report.latitude, report.longitude]);
    });
    if (bounds.length > 1) map.fitBounds(bounds, { padding: [20, 20], maxZoom: 15 });
    else if (bounds.length === 1) map.setView(bounds[0], 15);
  } catch (error) {
    element.textContent = 'Harta nuk mund të ngarkohet tani. Provo përsëri.';
  }
});
