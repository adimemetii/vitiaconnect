document.addEventListener('DOMContentLoaded', () => {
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
  if (savedTheme === 'dark' || savedTheme === 'light') setTheme(savedTheme);
  else if (window.matchMedia?.('(prefers-color-scheme: dark)').matches) setTheme('dark');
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

  document.querySelector('[data-mobile-menu]')?.addEventListener('click', event => {
    const menu = document.querySelector('.main-nav');
    const open = menu?.classList.toggle('mobile-open');
    event.currentTarget.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  document.querySelectorAll('.main-nav a').forEach(link => link.addEventListener('click', () => document.querySelector('.main-nav')?.classList.remove('mobile-open')));

  document.querySelectorAll('[data-faq-group]').forEach(group => {
    const items = [...group.querySelectorAll('details')];
    items.forEach(item => item.addEventListener('toggle', () => {
      if (!item.open) return;
      items.forEach(other => { if (other !== item) other.open = false; });
    }));
  });

  const contactForm = document.querySelector('[data-contact-form]');
  if (contactForm) {
    const feedback = contactForm.querySelector('[data-form-feedback]');
    const fields = [...contactForm.querySelectorAll('input:not([type="hidden"]), textarea')];
    const validateField = field => {
      field.setCustomValidity('');
      let message = '';
      if (field.validity.valueMissing) message = 'Kjo fushë është e detyrueshme.';
      else if (field.validity.typeMismatch) message = 'Shkruaj një adresë emaili të vlefshme.';
      else if (field.validity.tooShort) message = 'Shkruaj të paktën ' + field.minLength + ' karaktere.';
      if (message) {
        field.setCustomValidity(message);
        field.setAttribute('aria-invalid', 'true');
      } else {
        field.removeAttribute('aria-invalid');
      }
      return !message;
    };
    fields.forEach(field => {
      field.addEventListener('blur', () => validateField(field));
      field.addEventListener('input', () => {
        if (field.getAttribute('aria-invalid') === 'true') validateField(field);
        if (fields.every(item => item.checkValidity()) && feedback) feedback.hidden = true;
      });
    });
    contactForm.addEventListener('submit', event => {
      const invalidFields = fields.filter(field => !validateField(field));
      if (!invalidFields.length) {
        if (feedback) feedback.hidden = true;
        return;
      }
      event.preventDefault();
      if (feedback) {
        feedback.textContent = invalidFields.length === 1 ? invalidFields[0].validationMessage : 'Kontrollo fushat e shënuara dhe provo përsëri.';
        feedback.hidden = false;
      }
      invalidFields[0].focus();
    });
  }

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
