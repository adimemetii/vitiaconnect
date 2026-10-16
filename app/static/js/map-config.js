(function () {
  const mapBounds = [[42.22, 21.14], [42.40, 21.40]];
  const center = [42.3228, 21.2744];
  const isDark = () => document.body?.dataset.theme === 'dark' || document.documentElement.dataset.theme === 'dark' || (!localStorage.getItem('vc-theme') && window.matchMedia('(prefers-color-scheme: dark)').matches);

  window.VCMap = {
    center,
    bounds: mapBounds,
    isInside(lat, lng) {
      return Number.isFinite(Number(lat)) && Number.isFinite(Number(lng)) && Number(lat) >= 42.22 && Number(lat) <= 42.40 && Number(lng) >= 21.14 && Number(lng) <= 21.40;
    },
    configure(map) {
      map.setMaxBounds(mapBounds);
      map.options.maxBoundsViscosity = 0.85;
      return map;
    },
    addTiles(map) {
      let layer;
      const refresh = () => {
        if (layer) map.removeLayer(layer);
        const url = isDark() ? 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png' : 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
        const attribution = isDark() ? '&copy; OpenStreetMap &copy; CARTO' : '&copy; OpenStreetMap';
        layer = L.tileLayer(url, { attribution, maxZoom: 19 }).addTo(map);
      };
      refresh();
      window.addEventListener('vc-theme-change', refresh);
      return { refresh };
    },
    drawBoundary(map) {
      fetch('/static/data/viti_boundary.geojson')
        .then(response => response.ok ? response.json() : null)
        .then(data => {
          const layer = data ? L.geoJSON(data, { style: { color: '#0f9f9a', weight: 2, fillColor: '#0f9f9a', fillOpacity: .06, interactive: false } }) : L.rectangle(mapBounds, { color: '#0f9f9a', weight: 2, fillOpacity: .04, interactive: false });
          layer.addTo(map);
        })
        .catch(() => L.rectangle(mapBounds, { color: '#0f9f9a', weight: 2, fillOpacity: .04, interactive: false }).addTo(map));
    },
  };
})();
