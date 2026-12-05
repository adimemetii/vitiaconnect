document.addEventListener('DOMContentLoaded', async () => {
  const element = document.querySelector('#admin-map');
  if (!element || !window.L || !window.VCMap) return;
  try {
    const response = await fetch(element.dataset.endpoint, {
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    });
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
    const photoMarkup = report => report.photo_display_url
      ? `<div class="map-popup-photo is-loading"><img src="${escapeHtml(report.photo_display_url)}" alt="Foto e raportimit ${escapeHtml(report.tracking_code)}" loading="lazy"><span>Fotoja nuk është e disponueshme</span></div>`
      : '<div class="map-popup-photo is-missing"><span>Pa fotografi</span></div>';
    const popupCard = report => `<article class="map-popup-card">${photoMarkup(report)}<div class="map-popup-copy"><strong>${escapeHtml(report.tracking_code)}</strong><h3>${escapeHtml(report.title || report.category)}</h3><span class="map-popup-meta">${escapeHtml(report.village || report.address_text || 'Lokacion pa adresë')} · ${escapeHtml(report.status_label)}</span><a class="map-popup-link" href="${escapeHtml(report.detail_url)}">Hap detajet →</a></div></article>`;
    const watchPopupPhotos = popup => {
      popup.getElement()?.querySelectorAll('.map-popup-photo img').forEach(image => {
        const container = image.closest('.map-popup-photo');
        image.addEventListener('load', () => container?.classList.remove('is-loading'), { once: true });
        image.addEventListener('error', () => {
          image.hidden = true;
          container?.classList.remove('is-loading');
          container?.classList.add('is-missing');
        }, { once: true });
        if (image.complete) {
          if (image.naturalWidth === 0) {
            image.hidden = true;
            container?.classList.remove('is-loading');
            container?.classList.add('is-missing');
          } else container?.classList.remove('is-loading');
        }
      });
    };
    const render = () => {
      layers.splice(0).forEach(layer => map.removeLayer(layer));
      const query = (document.querySelector('#map-search')?.value || '').toLowerCase();
      const category = document.querySelector('#map-category')?.value || '';
      const status = document.querySelector('#map-status')?.value || '';
      const filtered = payload.reports.filter(report => {
        const searchText = [report.tracking_code, report.title, report.category, report.village, report.address_text]
          .filter(Boolean).join(' ').toLowerCase();
        return (!query || searchText.includes(query)) && (!category || report.category === category) && (!status || report.status === status);
      }).filter(report => report.latitude != null && report.longitude != null);
      const groups = new Map();
      filtered.forEach(report => {
        const point = map.latLngToLayerPoint([report.latitude, report.longitude]);
        const key = `${Math.floor(point.x / 64)}:${Math.floor(point.y / 64)}`;
        if (!groups.has(key)) groups.set(key, { reports: [], x: 0, y: 0 });
        const group = groups.get(key);
        group.reports.push(report);
        group.x += point.x;
        group.y += point.y;
      });
      groups.forEach(group => {
        const reports = group.reports;
        const position = map.layerPointToLatLng([group.x / reports.length, group.y / reports.length]);
        if (reports.length > 1) {
          const counts = reports.reduce((result, report) => {
            result[report.status] = (result[report.status] || 0) + 1;
            return result;
          }, {});
          const dominantStatus = Object.keys(counts).sort((a, b) => counts[b] - counts[a])[0];
          const cluster = L.marker(position, {
            icon: L.divIcon({
              className: 'admin-map-cluster',
              html: `<span style="--cluster-color:${colors[dominantStatus] || '#2563eb'}">${reports.length}</span>`,
              iconSize: [42, 42],
            }),
            title: `${reports.length} raportime të grupuara`,
          }).addTo(map);
          const cards = reports.map(popupCard).join('');
          cluster.bindPopup(`<div class="map-popup-cluster"><strong>${reports.length} raportime në këtë zonë</strong><div class="map-popup-cluster-list">${cards}</div></div>`);
          cluster.on('popupopen', event => watchPopupPhotos(event.popup));
          layers.push(cluster);
          return;
        }
        const report = reports[0];
        const marker = L.circleMarker([report.latitude, report.longitude], { radius: 8, color: '#fff', weight: 2, fillColor: colors[report.status] || '#2563eb', fillOpacity: .95 }).addTo(map);
        marker.bindPopup(popupCard(report));
        marker.on('popupopen', event => watchPopupPhotos(event.popup));
        layers.push(marker);
      });
    };
    document.querySelectorAll('#map-search').forEach(input => input.addEventListener('input', render));
    document.querySelectorAll('#map-category,#map-status').forEach(input => input.addEventListener('change', render));
    document.querySelector('#reset-filters')?.addEventListener('click', () => { document.querySelectorAll('#map-search,#map-category,#map-status').forEach(input => { input.value = ''; }); render(); });
    map.on('zoomend moveend', render);
    render();
  } catch (error) {
    element.textContent = 'Harta nuk mund të ngarkohet tani. Provo përsëri.';
  }
});
