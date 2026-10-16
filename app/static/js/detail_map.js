document.addEventListener('DOMContentLoaded', () => {
  const element = document.querySelector('#detail-map');
  if (!element || !window.L || !window.VCMap) return;
  const lat = Number(element.dataset.lat);
  const lng = Number(element.dataset.lng);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;
  const map = VCMap.configure(L.map(element, { scrollWheelZoom: false }).setView([lat, lng], 15));
  VCMap.addTiles(map);
  VCMap.drawBoundary(map);
  L.marker([lat, lng]).addTo(map);
  setTimeout(() => map.invalidateSize(), 160);
});
