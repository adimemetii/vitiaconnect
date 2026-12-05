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
  const maxUploadBytes = 10 * 1024 * 1024;
  const maxPhotos = 5;

  const validateStep = active => {
    const invalid = [...active.querySelectorAll('input,textarea,select')].find(input => !input.checkValidity());
    if (invalid) { invalid.reportValidity(); return false; }
    if (step === 2 && (!document.querySelector('#latitude')?.value || !document.querySelector('#longitude')?.value)) {
      document.querySelector('#location-message').textContent = 'Zgjidh një pikë në hartë para se të vazhdosh.';
      document.querySelector('#report-map')?.focus();
      return false;
    }
    return true;
  };

  const setStep = nextStep => {
    step = nextStep;
    panels.forEach(panel => panel.classList.toggle('active', Number(panel.dataset.step) === step));
    buttons.forEach(button => {
      const value = Number(button.dataset.stepButton);
      button.classList.toggle('active', value === step);
      button.classList.toggle('done', value < step);
      if (value === step) button.setAttribute('aria-current', 'step');
      else button.removeAttribute('aria-current');
    });
    if (progress) progress.style.width = `${((step - 1) / 3) * 100}%`;
    if (step === 2 && !map) initMap();
    const wizardShell = document.querySelector('.wizard-shell');
    const headerHeight = document.querySelector('.site-header')?.getBoundingClientRect().height || 0;
    const targetTop = wizardShell ? wizardShell.getBoundingClientRect().top + window.scrollY - headerHeight - 16 : 0;
    window.scrollTo({ top: Math.max(0, targetTop), behavior: 'smooth' });
  };

  document.querySelectorAll('.next-step').forEach(button => button.addEventListener('click', () => {
    const active = panels.find(panel => Number(panel.dataset.step) === step);
    if (!validateStep(active)) return;
    if (step < 4) setStep(step + 1);
  }));
  document.querySelectorAll('.prev-step').forEach(button => button.addEventListener('click', () => setStep(Math.max(1, step - 1))));
  document.querySelectorAll('[data-step-button]').forEach(button => button.addEventListener('click', () => {
    const requested = Number(button.dataset.stepButton);
    if (requested < step) setStep(requested);
  }));

  const file = document.querySelector('#photo');
  const zone = document.querySelector('#upload-zone');
  if (file) {
    file.accept = 'image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif';
    file.multiple = true;
  }
  const uploadHint = zone?.querySelector('small');
  if (uploadHint) uploadHint.textContent = 'JPG, PNG, WEBP, HEIC ose HEIF · deri në 5 fotografi, 10 MB gjithsej';
  let previewUrls = [];
  const resetPhotoPreview = () => {
    previewUrls.forEach(url => URL.revokeObjectURL(url));
    previewUrls = [];
    document.querySelector('#photo-previews')?.replaceChildren();
    zone?.classList.remove('has-photos');
    const icon = zone?.querySelector('.upload-icon');
    if (icon) icon.style.display = '';
    const label = zone?.querySelector('strong');
    if (label) label.textContent = 'Tërhiqe foton këtu ose zgjidhe nga pajisja';
  };
  file?.addEventListener('change', () => {
    const selected = [...file.files];
    const selectedBytes = selected.reduce((total, item) => total + item.size, 0);
    if (selected.length > maxPhotos) {
      alert(`Mund të bashkëngjitësh deri në ${maxPhotos} fotografi.`);
      file.value = '';
      resetPhotoPreview();
      return;
    }
    if (selectedBytes > maxUploadBytes) {
      alert('Fotografitë duhet të jenë gjithsej më të vogla se 10 MB.');
      file.value = '';
      resetPhotoPreview();
      return;
    }
    resetPhotoPreview();
    const previewList = document.querySelector('#photo-previews');
    selected.forEach(imageFile => {
      const preview = document.createElement('img');
      preview.src = URL.createObjectURL(imageFile);
      preview.alt = `Parapamje: ${imageFile.name}`;
      previewUrls.push(preview.src);
      previewList.append(preview);
    });
    zone.classList.toggle('has-photos', selected.length > 0);
    zone.querySelector('.upload-icon').style.display = selected.length ? 'none' : '';
    zone.querySelector('strong').textContent = selected.length
      ? `${selected.length} fotografi u zgjodhën`
      : 'Tërhiqe foton këtu ose zgjidhe nga pajisja';
  });
  ['dragenter', 'dragover'].forEach(name => zone?.addEventListener(name, event => { event.preventDefault(); zone.classList.add('dragover'); }));
  zone?.addEventListener('dragleave', event => { event.preventDefault(); zone.classList.remove('dragover'); });
  zone?.addEventListener('drop', event => {
    event.preventDefault();
    zone.classList.remove('dragover');
    if (!file || !event.dataTransfer?.files.length) return;
    file.files = event.dataTransfer.files;
    file.dispatchEvent(new Event('change'));
  });

  function initMap() {
    map = VCMap.configure(L.map('report-map').setView(VCMap.center, 13));
    VCMap.addTiles(map);
    VCMap.drawBoundary(map);
    VCMap.observeSize(map, document.querySelector('#report-map'));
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
      document.querySelector('#location-message').textContent = 'Pika u zgjodh ✓';
    };
    // Wait for the boundary before validating a click. Otherwise the default
    // pin callback can race the first click and put the marker back at 42.321,
    // 21.361 after the user has already chosen another point.
    map.on('click', async event => {
      await VCMap.loadBoundary();
      setPin(event.latlng);
    });
    VCMap.loadBoundary().then(() => {
      if (!lastValidPoint) setPin(L.latLng(42.321, 21.361));
    });
    document.querySelector('#use-location')?.addEventListener('click', () => {
      if (!navigator.geolocation) {
        document.querySelector('#location-message').textContent = 'Vendndodhja nuk mbështetet në këtë shfletues.';
        return;
      }
      navigator.geolocation.getCurrentPosition(async position => {
        await VCMap.loadBoundary();
        const point = L.latLng(position.coords.latitude, position.coords.longitude);
        if (!VCMap.isInside(point.lat, point.lng)) {
          document.querySelector('#location-message').textContent = 'Zgjidh një pikë brenda Komunës së Vitisë.';
          return;
        }
        map.setView(point, 16);
        setPin(point);
        document.querySelector('#location-message').textContent = 'Vendndodhja u përdor ✓';
      }, () => { document.querySelector('#location-message').textContent = 'Lejo vendndodhjen për ta përdorur.'; });
    });
  }

  let timer;
  let requestId = 0;
  let activeController;
  const title = document.querySelector('#title');
  const description = document.querySelector('#description');
  const suggestion = document.querySelector('#suggested-category');
  const select = document.querySelector('#category');
  const similarAlert = document.querySelector('#similar-alert');
  const descriptionCount = document.querySelector('#description-count');
  if (descriptionCount && description) descriptionCount.textContent = description.value.length;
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
        const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
        const similarResponse = await fetch('/api/similar', { method: 'POST', headers: { 'Content-Type': 'application/json', ...(csrfToken ? { 'X-CSRFToken': csrfToken } : {}) }, body: JSON.stringify({ title: title.value, description: description.value, category: select.value, latitude: document.querySelector('#latitude').value, longitude: document.querySelector('#longitude').value }), signal: controller.signal });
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
  const submitButton = form.querySelector('button[type="submit"]');
  const feedback = document.querySelector('#report-form-feedback');
  let submitting = false;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (submitting) return;
    const active = panels.find(panel => Number(panel.dataset.step) === step);
    if (!form.checkValidity() || !validateStep(active || panels[panels.length - 1])) { form.reportValidity(); return; }
    submitting = true;
    submitButton && (submitButton.disabled = true);
    const originalSubmitHtml = submitButton?.innerHTML;
    if (submitButton) submitButton.textContent = 'Duke dërguar…';
    if (feedback) { feedback.hidden = true; feedback.textContent = ''; }
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 45000);
    try {
      const response = await fetch(form.action || window.location.href, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
        body: new FormData(form),
        signal: controller.signal,
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data?.ok) throw new Error(data?.error || 'Raportimi nuk u dërgua. Provo përsëri.');
      if (!data.redirect) throw new Error('Raportimi nuk u dërgua. Provo përsëri.');
      window.location.assign(data.redirect);
    } catch (error) {
      const message = error.name === 'AbortError'
        ? 'Kërkesa zgjati shumë. Kontrollo lidhjen dhe provo përsëri.'
        : (error.message || 'Raportimi nuk u dërgua. Provo përsëri.');
      if (feedback) { feedback.textContent = message; feedback.hidden = false; }
      submitting = false;
      if (submitButton) { submitButton.disabled = false; submitButton.innerHTML = originalSubmitHtml; }
    } finally {
      clearTimeout(timeout);
    }
  });
  select?.addEventListener('change', () => { if (title.value || description.value) description.dispatchEvent(new Event('input')); });
});
