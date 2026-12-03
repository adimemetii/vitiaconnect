(function () {
  // The GeoJSON boundary reaches farther east and north than the old
  // envelope. Keep this fallback wide enough for all villages in Viti;
  // when the GeoJSON is available, the polygon remains the source of truth.
  const mapBounds = [[42.22, 21.14], [42.45, 21.52]];
  // Keep the initial viewport inside the municipality boundary so report-map
  // clicks are not rejected simply because the visible area is outside Viti.
  const center = [42.321, 21.361];
  let boundaryData;
  let boundaryPromise;
  const isDark = () => document.body?.dataset.theme === 'dark' || document.documentElement.dataset.theme === 'dark';
  const inRing = (lat, lng, ring) => {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i];
      const [xj, yj] = ring[j];
      const intersects = ((yi > lat) !== (yj > lat)) && (lng < (xj - xi) * (lat - yi) / ((yj - yi) || Number.EPSILON) + xi);
      if (intersects) inside = !inside;
    }
    return inside;
  };
  const inGeometry = (geometry, lat, lng) => {
    if (!geometry) return false;
    if (geometry.type === 'Polygon') return inRing(lat, lng, geometry.coordinates[0]) && !geometry.coordinates.slice(1).some(ring => inRing(lat, lng, ring));
    if (geometry.type === 'MultiPolygon') return geometry.coordinates.some(polygon => inGeometry({ type: 'Polygon', coordinates: polygon }, lat, lng));
    if (geometry.type === 'GeometryCollection') return geometry.geometries.some(item => inGeometry(item, lat, lng));
    return false;
  };

  window.VCMap = {
    center,
    bounds: mapBounds,
    async loadBoundary() {
      if (boundaryData) return boundaryData;
      if (!boundaryPromise) boundaryPromise = fetch('/static/data/viti_boundary.geojson').then(response => response.ok ? response.json() : null).then(data => { boundaryData = data; return data; }).catch(() => null);
      return boundaryPromise;
    },
    isInside(lat, lng) {
      lat = Number(lat); lng = Number(lng);
      if (!Number.isFinite(lat) || !Number.isFinite(lng) || lat < 42.22 || lat > 42.45 || lng < 21.14 || lng > 21.52) return false;
      if (!boundaryData) return true;
      return (boundaryData.features || []).some(feature => inGeometry(feature.geometry, lat, lng));
    },
    configure(map) {
      // Keep the viewport free to pan; the old maxBounds restriction made the
      // map feel locked when the pointer started near its edge.
      map.options.maxBounds = undefined;
      map.options.maxBoundsViscosity = 0;
      map.dragging.enable();
      map.scrollWheelZoom.enable();
      map.doubleClickZoom.enable();
      map.touchZoom.enable();
      map.boxZoom.enable();
      map.keyboard.enable();
      return map;
    },
    observeSize(map, element) {
      const refresh = () => window.setTimeout(() => map.invalidateSize({ pan: false }), 80);
      if (window.ResizeObserver && element) new ResizeObserver(refresh).observe(element);
      window.addEventListener('vc-theme-change', refresh, { passive: true });
      window.addEventListener('orientationchange', refresh, { passive: true });
      refresh();
    },
    addTiles(map) {
      let layer;
      const refresh = () => {
        if (layer) map.removeLayer(layer);
        const url = isDark()
          ? 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}'
          : 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
        const attribution = isDark()
          ? '&copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors'
          : '&copy; OpenStreetMap';
        layer = L.tileLayer(url, { attribution, maxZoom: 19, crossOrigin: true }).addTo(map);
      };
      refresh();
      window.addEventListener('vc-theme-change', refresh, { passive: true });
      return { refresh };
    },
    drawBoundary(map) {
      let layer;
      const refresh = data => {
        if (layer) map.removeLayer(layer);
        const dark = isDark();
        const color = dark ? '#c2c4ff' : '#5f63b3';
        const fillColor = dark ? '#8589ed' : '#9fa1ff';
        layer = data
          ? L.geoJSON(data, { style: { color, weight: 2, fillColor, fillOpacity: dark ? .20 : .10, interactive: false } })
          : L.rectangle(mapBounds, { color, weight: 2, fillColor, fillOpacity: dark ? .12 : .04, interactive: false });
        layer.addTo(map);
      };
      this.loadBoundary().then(data => {
        refresh(data);
        window.addEventListener('vc-theme-change', () => refresh(data), { passive: true });
      });
    },
  };
})();
