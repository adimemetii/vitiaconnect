document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('#report-form');
  if (!form) return;
  let step = 1;
  let map;
  let marker;
  let lastValidPoint;
  const panels = [...document.querySelectorAll('.wizard-panel')];
  const buttons = [...document.querySelectorAll('[data-step-button]')];
  const progress = document.querySelector('[data-progress-line]');
  const escapeHtml = value => String(value ?? '').replace(/[&<>'"]/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[character]));

  const setStep = nextStep => {
    step = nextStep;
    panels.forEach(panel => panel.classList.toggle('active', Number(panel.dataset.step) === step));
    buttons.forEach(button => {
      const value = Number(button.dataset.stepButton);
      button.classList.toggle('active', value === step);
      button.classList.toggle('done', value < step);
    });
    if (progress) progress.style.width = `${((step - 1) / 3) * 100}%`;
    if (step === 2 && !map) initMap();
    window.scrollTo({ top: document.querySelector('.wizard-shell').offsetTop - 20, behavior: 'smooth' });
  };

  document.querySelectorAll('.next-step').forEach(button => button.addEventListener('click', () => {
    const active = panels.find(panel => Number(panel.dataset.step) === step);
    const invalid = [...active.querySelectorAll('input,textarea')].find(input => !input.checkValidity());
    if (invalid) { invalid.reportValidity(); return; }
    if (step < 4) setStep(step + 1);
  }));
  document.querySelectorAll('.prev-step').forEach(button => button.addEventListener('click', () => setStep(Math.max(1, step - 1))));

  const file = document.querySelector('#photo');
  const zone = document.querySelector('#upload-zone');
  file?.addEventListener('change', () => {
    const selected = file.files[0];
    if (!selected) return;
    if (selected.size > 5 * 1024 * 1024) { alert('Fotoja duhet të jetë më e vogël se 5 MB.'); file.value = ''; return; }
    const image = document.querySelector('#photo-preview');
    image.src = URL.createObjectURL(selected);
    image.style.display = 'block';
    zone.querySelector('.upload-icon').style.display = 'none';
    zone.querySelector('strong').textContent = selected.name;
  });
  ['dragenter', 'dragover'].forEach(name => zone?.addEventListener(name, event => { event.preventDefault(); zone.classList.add('dragover'); }));
  ['dragleave', 'drop'].forEach(name => zone?.addEventListener(name, event => { event.preventDefault(); zone.classList.remove('dragover'); }));

  function initMap() {
    map = VCMap.configure(L.map('report-map').setView(VCMap.center, 13));
    VCMap.addTiles(map);
    VCMap.drawBoundary(map);
    const setPin = latlng => {
      if (!VCMap.isInside(latlng.lat, latlng.lng)) {
        document.querySelector('#location-message').textContent = 'Zgjidh një pikë brenda Komunës së Vitisë.';
        if (marker && lastValidPoint) marker.setLatLng(lastValidPoint);
        return;
      }
      lastValidPoint = latlng;
      if (marker) marker.setLatLng(latlng);
      else marker = L.marker(latlng, { draggable: true }).addTo(map).on('dragend', () => setPin(marker.getLatLng()));
      document.querySelector('#latitude').value = latlng.lat.toFixed(6);
      document.querySelector('#longitude').value = latlng.lng.toFixed(6);
      document.querySelector('#coordinate-readout').textContent = `${latlng.lat.toFixed(5)}°, ${latlng.lng.toFixed(5)}°`;
    };
    map.on('click', event => setPin(event.latlng));
    setPin(L.latLng(42.321, 21.361));
    setTimeout(() => map.invalidateSize(), 200);
    document.querySelector('#use-location')?.addEventListener('click', () => navigator.geolocation?.getCurrentPosition(position => {
      const point = L.latLng(position.coords.latitude, position.coords.longitude);
      map.setView(point, 16);
      setPin(point);
      document.querySelector('#location-message').textContent = 'Vendndodhja u përdor ✓';
    }, () => { document.querySelector('#location-message').textContent = 'Lejo vendndodhjen për ta përdorur.'; }));
  }

  let timer;
  let requestId = 0;
  let activeController;
  const title = document.querySelector('#title');
  const description = document.querySelector('#description');
  const suggestion = document.querySelector('#suggested-category');
  const select = document.querySelector('#category');
  const similarAlert = document.querySelector('#similar-alert');
  description?.addEventListener('input', () => {
    document.querySelector('#description-count').textContent = description.value.length;
    clearTimeout(timer);
    const currentRequestId = ++requestId;
    activeController?.abort();
    timer = setTimeout(async () => {
      const inputLength = (title.value + description.value).length;
      if (inputLength < 8) {
        suggestion.textContent = 'Shkruaj disa fjalë për të marrë sugjerim';
        similarAlert.style.display = 'none';
        return;
      }
      const controller = new AbortController();
      activeController = controller;
      try {
        const classifyResponse = await fetch('/api/classify', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: title.value, description: description.value }), signal: controller.signal });
        if (!classifyResponse.ok) throw new Error('Classification request failed');
        const classification = await classifyResponse.json();
        if (currentRequestId !== requestId) return;
        suggestion.textContent = `${classification.category} · ${Math.round(classification.confidence * 100)}%`;
        if (!select.value) select.value = classification.category;
        const similarResponse = await fetch('/api/similar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: title.value, description: description.value, category: select.value, latitude: document.querySelector('#latitude').value, longitude: document.querySelector('#longitude').value }), signal: controller.signal });
        if (!similarResponse.ok) throw new Error('Similar reports request failed');
        const similar = await similarResponse.json();
        if (currentRequestId !== requestId) return;
        if (similar.reports?.length) {
          similarAlert.style.display = 'flex';
          document.querySelector('#similar-list').innerHTML = similar.reports.map(item => `<a href="/raporto/${escapeHtml(item.tracking_code)}" target="_blank">${escapeHtml(item.tracking_code)} · ${escapeHtml(item.title)}</a>`).join('<br>');
        } else similarAlert.style.display = 'none';
      } catch (error) {
        if (error.name === 'AbortError') return;
        suggestion.textContent = 'Sugjerimi nuk është i disponueshëm tani.';
        similarAlert.style.display = 'none';
      }
    }, 350);
  });
  select?.addEventListener('change', () => { if (title.value || description.value) description.dispatchEvent(new Event('input')); });
});
