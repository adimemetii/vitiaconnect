document.addEventListener('DOMContentLoaded', () => {
  document.documentElement.classList.add('js-enabled');
  const io = 'IntersectionObserver' in window
    ? new IntersectionObserver(entries => entries.forEach(entry => { if (entry.isIntersecting) entry.target.classList.add('visible'); }), { threshold: .12 })
    : null;
  document.querySelectorAll('.reveal').forEach(element => io ? io.observe(element) : element.classList.add('visible'));

  document.querySelectorAll('[data-count]').forEach(element => {
    const target = parseFloat(element.dataset.count || 0);
    const decimal = element.dataset.decimal === '1';
    const duration = 850;
    const begin = performance.now();
    const tick = now => {
      const progress = Math.min((now - begin) / duration, 1);
      const value = target * (1 - Math.pow(1 - progress, 3));
      element.textContent = decimal ? value.toFixed(1) : Math.round(value);
      if (progress < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });

  const dismissToast = toast => {
    if (!toast || toast.classList.contains('is-leaving')) return;
    toast.classList.add('is-leaving');
    setTimeout(() => toast.remove(), 240);
  };
  document.querySelectorAll('[data-dismiss]').forEach(button => button.addEventListener('click', () => dismissToast(button.closest('.toast'))));
  setTimeout(() => document.querySelectorAll('.toast').forEach(dismissToast), 4700);

  document.querySelectorAll('[data-report-photo]').forEach(container => {
    const image = container.querySelector('[data-photo-image]');
    const error = container.querySelector('[data-photo-error]');
    const retry = container.querySelector('[data-photo-retry]');
    if (!image || !error) return;
    const showPhotoError = () => {
      container.classList.remove('is-loading');
      image.hidden = true;
      error.hidden = false;
    };
    const showPhoto = () => container.classList.remove('is-loading');
    image.addEventListener('error', showPhotoError);
    image.addEventListener('load', showPhoto);
    if (image.complete) {
      if (image.naturalWidth === 0) showPhotoError();
      else showPhoto();
    }
    retry?.addEventListener('click', event => {
      event.preventDefault();
      image.hidden = false;
      error.hidden = true;
      container.classList.add('is-loading');
      const separator = image.dataset.photoSrc.includes('?') ? '&' : '?';
      image.src = `${image.dataset.photoSrc}${separator}retry=${Date.now()}`;
    });
  });

  document.querySelectorAll('[data-table-photo]').forEach(container => {
    const image = container.querySelector('[data-table-photo-image]');
    const fallback = container.querySelector('.report-table-photo-fallback');
    if (!image || !fallback) return;
    const showFallback = () => {
      image.hidden = true;
      fallback.hidden = false;
      container.classList.add('is-missing');
    };
    image.addEventListener('error', showFallback, { once: true });
    if (image.complete && image.naturalWidth === 0) showFallback();
  });

  const photoLightbox = document.querySelector('[data-photo-lightbox]');
  const lightboxImage = photoLightbox?.querySelector('[data-photo-lightbox-image]');
  document.querySelectorAll('[data-photo-lightbox-trigger]').forEach(button => button.addEventListener('click', () => {
    if (!photoLightbox || !lightboxImage) return;
    lightboxImage.src = button.dataset.photoZoomSrc;
    photoLightbox.showModal();
  }));
  document.querySelector('[data-photo-lightbox-close]')?.addEventListener('click', () => photoLightbox?.close());
  photoLightbox?.addEventListener('click', event => {
    if (event.target === photoLightbox) photoLightbox.close();
  });

  const readCookie = name => document.cookie.split('; ').find(value => value.startsWith(name + '='))?.split('=')[1];
  const savedTheme = localStorage.getItem('vc-theme') || readCookie('vc-theme');
  const setTheme = theme => {
    document.documentElement.dataset.theme = theme;
    document.body.dataset.theme = theme;
    document.body.classList.toggle('dark', theme === 'dark');
    const toggle = document.querySelector('[data-theme-toggle]');
    toggle?.setAttribute('aria-label', theme === 'dark' ? 'Aktivizo modalitetin e ndriçuar' : 'Aktivizo modalitetin e errët');
    window.dispatchEvent(new CustomEvent('vc-theme-change', { detail: { theme } }));
  };
  setTheme(savedTheme === 'dark' ? 'dark' : 'light');
  document.querySelector('[data-theme-toggle]')?.addEventListener('click', () => {
    const next = document.body.classList.contains('dark') ? 'light' : 'dark';
    setTheme(next);
    localStorage.setItem('vc-theme', next);
    document.cookie = `vc-theme=${next}; Max-Age=31536000; Path=/; SameSite=Lax`;
  });

  const adminShell = document.querySelector('.admin-shell');
  document.querySelectorAll('[data-admin-menu]').forEach(button => button.addEventListener('click', () => {
    const open = adminShell?.classList.toggle('admin-mobile-open');
    document.querySelectorAll('[data-admin-menu]').forEach(control => control.setAttribute('aria-expanded', open ? 'true' : 'false'));
  }));
  document.querySelectorAll('[data-admin-menu-close]').forEach(button => button.addEventListener('click', () => {
    adminShell?.classList.remove('admin-mobile-open');
    document.querySelectorAll('[data-admin-menu]').forEach(control => control.setAttribute('aria-expanded', 'false'));
  }));
  const collapseControls = [...document.querySelectorAll('[data-admin-collapse]')];
  const syncSidebarCollapse = () => {
    const collapsed = localStorage.getItem('vc-admin-sidebar-collapsed') === 'true'
      && !window.matchMedia('(max-width: 640px)').matches;
    adminShell?.classList.toggle('admin-sidebar-collapsed', collapsed);
    collapseControls.forEach(control => {
      control.setAttribute('aria-pressed', collapsed ? 'true' : 'false');
      control.setAttribute('aria-label', collapsed ? 'Zgjero shiritin anësor' : 'Tkurr shiritin anësor');
    });
  };
  syncSidebarCollapse();
  collapseControls.forEach(control => control.addEventListener('click', () => {
    const collapsed = adminShell?.classList.toggle('admin-sidebar-collapsed') || false;
    localStorage.setItem('vc-admin-sidebar-collapsed', String(collapsed));
    syncSidebarCollapse();
  }));
  window.addEventListener('resize', syncSidebarCollapse, { passive: true });

  document.querySelectorAll('[data-status-confirm]').forEach(form => form.addEventListener('submit', event => {
    const nextStatus = form.querySelector('select[name="status"]')?.value;
    if (nextStatus !== form.dataset.statusConfirm
      && !window.confirm('Dëshiron ta ndryshosh statusin e këtij raportimi?')) {
      event.preventDefault();
    }
  }));

  document.querySelector('[data-mobile-menu]')?.addEventListener('click', event => {
    const menu = document.querySelector('.main-nav');
    const open = menu?.classList.toggle('mobile-open');
    event.currentTarget.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  document.querySelectorAll('.main-nav a').forEach(link => link.addEventListener('click', () => document.querySelector('.main-nav')?.classList.remove('mobile-open')));

  const resizeMessage = textarea => {
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(Math.max(textarea.scrollHeight, 46), 150)}px`;
  };
  document.querySelectorAll('[data-live-message]').forEach(form => {
    const textarea = form.querySelector('textarea[name="body"]');
    const submit = form.querySelector('button[type="submit"]');
    const feedback = form.querySelector('[data-message-feedback]');
    const messageList = form.closest('.thread, .admin-detail-card')?.querySelector('.message-list');
    if (!textarea || !submit || !messageList) return;
    textarea.addEventListener('input', () => resizeMessage(textarea));
    resizeMessage(textarea);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const body = textarea.value.trim();
      if (!body) { textarea.focus(); return; }
      submit.disabled = true;
      form.classList.add('is-sending');
      if (feedback) { feedback.textContent = ''; feedback.className = 'message-feedback'; }
      try {
        const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
        const response = await fetch(form.action, {
          method: 'POST',
          headers: {
            'Accept': 'application/json',
            'X-Requested-With': 'XMLHttpRequest',
            ...(csrfToken ? { 'X-CSRFToken': csrfToken } : {}),
          },
          body: new URLSearchParams(new FormData(form)),
        });
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || 'Mesazhi nuk u dërgua.');
        messageList.querySelector('.empty-inline')?.remove();
        const bubble = document.createElement('div');
        bubble.className = 'message-bubble mine is-new';
        const content = document.createElement('span');
        content.textContent = data.message.body;
        const meta = document.createElement('small');
        meta.textContent = `${data.message.sender} · ${data.message.created_at}`;
        bubble.append(content, meta);
        messageList.appendChild(bubble);
        textarea.value = '';
        resizeMessage(textarea);
        bubble.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        if (feedback) { feedback.textContent = 'Mesazhi u dërgua.'; feedback.className = 'message-feedback success'; }
      } catch (error) {
        if (feedback) { feedback.textContent = error.message || 'Mesazhi nuk u dërgua. Provo përsëri.'; feedback.className = 'message-feedback error'; }
      } finally {
        submit.disabled = false;
        form.classList.remove('is-sending');
      }
    });
  });

  document.querySelectorAll('[data-faq-group]').forEach(group => {
    const items = [...group.querySelectorAll('details')];
    items.forEach(item => item.addEventListener('toggle', () => {
      if (!item.open) return;
      items.forEach(other => { if (other !== item) other.open = false; });
    }));
  });

  document.querySelectorAll('[data-copy]').forEach(button => button.addEventListener('click', async () => {
    const label = button.querySelector('.copy-label');
    const originalHtml = button.innerHTML;
    const originalLabel = label?.textContent || button.textContent.trim();
    try {
      if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(button.dataset.copy);
      else {
        const helper = document.createElement('textarea');
        helper.value = button.dataset.copy;
        helper.style.position = 'fixed';
        helper.style.opacity = '0';
        document.body.appendChild(helper);
        helper.select();
        document.execCommand('copy');
        helper.remove();
      }
      if (label) label.textContent = 'U kopjua ✓';
      else button.textContent = 'U kopjua ✓';
      button.classList.add('is-copied');
      setTimeout(() => {
        button.innerHTML = originalHtml;
        button.classList.remove('is-copied');
      }, 2000);
    } catch (error) {
      if (label) label.textContent = originalLabel;
    }
  }));

  document.querySelector('[data-upvote]')?.addEventListener('click', async event => {
    const button = event.currentTarget;
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
    button.disabled = true;
    try {
      const response = await fetch('/raporto/' + button.dataset.upvote + '/upvote', {
        method: 'POST',
        headers: csrfToken ? { 'X-CSRFToken': csrfToken } : {},
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Upvote failed');
      if (data.upvotes !== undefined) button.querySelector('[data-upvote-count]').textContent = data.upvotes;
      button.classList.toggle('is-done', Boolean(data.ok));
    } catch (error) {
      button.setAttribute('aria-invalid', 'true');
    } finally {
      button.disabled = false;
    }
  });
});
