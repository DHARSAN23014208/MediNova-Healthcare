/* ==========================================================================
   MediNova UI Engine — Forma Design Studio Interface
   Unified Theme Controller (Light/Dark/System), Full-Screen Menu Overlay,
   Reveal Motion, Metric Counters, Smooth Anchor Routing, and Accessibility.
   ========================================================================== */
(() => {
  'use strict';

  const root = document.documentElement;
  const storageKey = 'medinova_theme';
  const legacyStorageKey = 'medinova-theme';
  const themeQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null;
  const reduceMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)').matches : false;

  const ICONS = {
    light: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" style="width:15px;height:15px;display:block;"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/></svg>',
    dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" style="width:15px;height:15px;display:block;"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
    system: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" style="width:15px;height:15px;display:block;"><rect x="2" y="3" width="20" height="14" rx="2" ry="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>'
  };

  function systemTheme() {
    return themeQuery && themeQuery.matches ? 'light' : 'dark';
  }

  function getSavedMode() {
    try {
      const value = localStorage.getItem(storageKey) || localStorage.getItem(legacyStorageKey);
      if (value === 'light' || value === 'dark' || value === 'system') return value;
      return 'system';
    } catch (_) {
      return 'system';
    }
  }

  function applyThemeMode(mode) {
    const effectiveTheme = mode === 'system' ? systemTheme() : mode;
    root.setAttribute('data-theme', effectiveTheme);
    root.setAttribute('data-theme-mode', mode);

    try {
      localStorage.setItem(storageKey, mode);
      localStorage.setItem(legacyStorageKey, mode);
    } catch (_) {}

    updateControls(effectiveTheme, mode);
  }

  function updateControls(effectiveTheme, mode) {
    // 1. Update dropdown trigger button
    const activeIconSlots = document.querySelectorAll('[data-theme-active-icon]');
    activeIconSlots.forEach((slot) => {
      slot.innerHTML = ICONS[mode] || ICONS[effectiveTheme];
    });

    const activeLabels = document.querySelectorAll('[data-theme-label]');
    activeLabels.forEach((lbl) => {
      lbl.textContent = mode === 'system' ? 'Auto' : (mode === 'light' ? 'Light' : 'Dark');
    });

    const dropdownBtn = document.getElementById('themeDropdownBtn');
    if (dropdownBtn) {
      dropdownBtn.setAttribute('title', `Active theme: ${mode.toUpperCase()} (${effectiveTheme})`);
    }

    // 2. Update options in dropdown and overlay chips
    document.querySelectorAll('[data-theme-set]').forEach((el) => {
      const optMode = el.getAttribute('data-theme-set');
      const isSelected = optMode === mode;
      el.classList.toggle('is-active', isSelected);
      el.setAttribute('aria-checked', String(isSelected));
    });

    // 3. Backward compatibility for legacy toggle buttons
    document.querySelectorAll('[data-theme-toggle], #themeToggleBtn').forEach((btn) => {
      const nextTarget = effectiveTheme === 'dark' ? 'light' : 'dark';
      btn.setAttribute('aria-label', `Switch to ${nextTarget} theme`);
      btn.setAttribute('title', `Active: ${mode} (${effectiveTheme})`);
      const icon = btn.querySelector('[data-theme-icon]');
      if (icon) icon.innerHTML = ICONS[effectiveTheme];
    });
  }

  // Early initialization
  const initialMode = getSavedMode();
  applyThemeMode(initialMode);

  // Listen to OS system theme changes
  if (themeQuery) {
    const handleOSChange = () => {
      if (getSavedMode() === 'system') {
        applyThemeMode('system');
      }
    };
    if (typeof themeQuery.addEventListener === 'function') {
      themeQuery.addEventListener('change', handleOSChange);
    } else if (typeof themeQuery.addListener === 'function') {
      themeQuery.addListener(handleOSChange);
    }
  }

  // Forma Navigation Menu Overlay Controllers
  function openFormaMenu() {
    const overlay = document.getElementById('formaMenuOverlay');
    const openBtn = document.getElementById('formaMenuOpenBtn');
    if (overlay) {
      overlay.classList.add('is-open');
      overlay.setAttribute('aria-hidden', 'false');
      document.body.classList.add('forma-menu-locked');
      if (openBtn) openBtn.setAttribute('aria-expanded', 'true');
    }
  }

  function closeFormaMenu() {
    const overlay = document.getElementById('formaMenuOverlay');
    const openBtn = document.getElementById('formaMenuOpenBtn');
    if (overlay) {
      overlay.classList.remove('is-open');
      overlay.setAttribute('aria-hidden', 'true');
      document.body.classList.remove('forma-menu-locked');
      if (openBtn) {
        openBtn.setAttribute('aria-expanded', 'false');
        openBtn.focus();
      }
    }
  }

  // Click & Event Delegation
  document.addEventListener('click', (event) => {
    // 1. Forma Menu Open Trigger
    const menuOpen = event.target.closest('#formaMenuOpenBtn, .forma-menu-trigger');
    if (menuOpen) {
      openFormaMenu();
      return;
    }

    // 2. Forma Menu Close Trigger
    const menuClose = event.target.closest('#formaMenuCloseBtn, .forma-overlay-close-btn');
    if (menuClose) {
      closeFormaMenu();
      return;
    }

    // 3. Navigation link clicked inside Forma Menu Overlay
    const overlayLink = event.target.closest('.forma-menu-overlay a');
    if (overlayLink) {
      closeFormaMenu();
      // Allow navigation to proceed
      return;
    }

    // 4. Dropdown Toggle Click (Theme dropdown)
    const dropdownBtn = event.target.closest('#themeDropdownBtn');
    const menu = document.getElementById('themeDropdownMenu');
    if (dropdownBtn && menu) {
      const isOpen = menu.classList.contains('is-open');
      menu.classList.toggle('is-open', !isOpen);
      dropdownBtn.setAttribute('aria-expanded', String(!isOpen));
      return;
    }

    // 5. Theme Option Selection (Top Dropdown or Overlay Chips)
    const themeOption = event.target.closest('[data-theme-set]');
    if (themeOption) {
      const chosenMode = themeOption.getAttribute('data-theme-set');
      if (chosenMode) {
        applyThemeMode(chosenMode);
      }
      if (menu) {
        menu.classList.remove('is-open');
        const trigger = document.getElementById('themeDropdownBtn');
        if (trigger) trigger.setAttribute('aria-expanded', 'false');
      }
      return;
    }

    // Close theme menu when clicking outside
    if (menu && !menu.contains(event.target) && !event.target.closest('#themeDropdownBtn')) {
      menu.classList.remove('is-open');
      const trigger = document.getElementById('themeDropdownBtn');
      if (trigger) trigger.setAttribute('aria-expanded', 'false');
    }

    // 6. Smooth Anchor Scrolling for on-page hash links
    const anchorLink = event.target.closest('a[href*="#"]');
    if (anchorLink) {
      const href = anchorLink.getAttribute('href');
      if (href && href.includes('#')) {
        const [path, hash] = href.split('#');
        const isCurrentPage = !path || path === window.location.pathname || (path === '/' && window.location.pathname === '/');
        if (isCurrentPage && hash) {
          const targetElem = document.getElementById(hash);
          if (targetElem) {
            event.preventDefault();
            targetElem.scrollIntoView({ behavior: 'smooth', block: 'start' });
            history.pushState(null, '', `#${hash}`);
          }
        }
      }
    }
  });

  // Keyboard navigation & accessibility
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      // Close Forma Menu Overlay
      const overlay = document.getElementById('formaMenuOverlay');
      if (overlay && overlay.classList.contains('is-open')) {
        closeFormaMenu();
      }

      // Close Theme dropdown
      const menu = document.getElementById('themeDropdownMenu');
      if (menu && menu.classList.contains('is-open')) {
        menu.classList.remove('is-open');
        const trigger = document.getElementById('themeDropdownBtn');
        if (trigger) {
          trigger.setAttribute('aria-expanded', 'false');
          trigger.focus();
        }
      }
    }
  });

  // Scroll Reveal Animations via IntersectionObserver
  const revealItems = document.querySelectorAll('.mn-reveal');
  if (!reduceMotion && 'IntersectionObserver' in window && revealItems.length) {
    document.body.classList.add('mn-motion-ready');
    const observer = new IntersectionObserver((entries, currentObserver) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          currentObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.1, rootMargin: '0px 0px -40px 0px' });
    revealItems.forEach((item) => observer.observe(item));
  } else {
    revealItems.forEach((item) => item.classList.add('is-visible'));
  }

  // Metric Counters Animation
  const counters = document.querySelectorAll('[data-count]');
  function formatCounter(element, number) {
    const decimals = Number(element.dataset.countDecimals || 0);
    const formatted = number.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
    return `${element.dataset.countPrefix || ''}${formatted}${element.dataset.countSuffix || ''}`;
  }

  function animateCounter(element) {
    const target = Number(element.dataset.count);
    if (!Number.isFinite(target)) return;
    if (reduceMotion || !('requestAnimationFrame' in window)) {
      element.textContent = formatCounter(element, target);
      return;
    }
    const duration = Math.max(350, Math.min(Number(element.dataset.countDuration || 1100), 3000));
    const start = performance.now();
    const from = Number(element.dataset.countFrom || 0);
    const step = (now) => {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 4);
      element.textContent = formatCounter(element, from + (target - from) * eased);
      if (progress < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  if (counters.length) {
    if ('IntersectionObserver' in window && !reduceMotion) {
      const counterObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            animateCounter(entry.target);
            observer.unobserve(entry.target);
          }
        });
      }, { threshold: 0.4 });
      counters.forEach((c) => counterObserver.observe(c));
    } else {
      counters.forEach(animateCounter);
    }
  }

  // Reading Scroll Progress Bar
  const progressBar = document.querySelector('[data-scroll-progress]');
  if (progressBar) {
    let ticking = false;
    const updateProgress = () => {
      const scrollable = document.documentElement.scrollHeight - window.innerHeight;
      const progress = scrollable > 0 ? window.scrollY / scrollable : 0;
      progressBar.style.transform = `scaleX(${Math.max(0, Math.min(progress, 1))})`;
      ticking = false;
    };
    window.addEventListener('scroll', () => {
      if (!ticking) {
        window.requestAnimationFrame(updateProgress);
        ticking = true;
      }
    }, { passive: true });
    updateProgress();
  }
})();
