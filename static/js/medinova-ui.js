/* ==========================================================================
   MediNova UI Engine — Forma Design Studio Interface
   Full-Screen Menu Overlay, Reveal Motion, Metric Counters,
   Smooth Anchor Routing, and Accessibility Interactions.
   ========================================================================== */
(() => {
  'use strict';

  const root = document.documentElement;
  const reduceMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)').matches : false;

  // Preserve permanent appearance: Dark Theme
  if (!root.getAttribute('data-theme')) {
    root.setAttribute('data-theme', 'dark');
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

    // 4. Smooth Anchor Scrolling for on-page hash links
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

  // Interactive Hero Typography: Subtle Cursor-Following Depth
  const heroHeadings = document.querySelectorAll('.forma-hero-display');
  const finePointer = window.matchMedia ? window.matchMedia('(hover: hover) and (pointer: fine)').matches : false;

  if (heroHeadings.length && finePointer && !reduceMotion) {
    heroHeadings.forEach((heading) => {
      const chars = heading.querySelectorAll('.forma-hero-char');
      if (!chars.length) return;

      heading.addEventListener('mousemove', (e) => {
        const mouseX = e.clientX;
        const mouseY = e.clientY;

        chars.forEach((char) => {
          const rect = char.getBoundingClientRect();
          const charCenterX = rect.left + rect.width / 2;
          const charCenterY = rect.top + rect.height / 2;

          const distX = mouseX - charCenterX;
          const distY = mouseY - charCenterY;
          const distance = Math.hypot(distX, distY);

          // Subtle proximity magnetic influence within 75px radius
          if (distance < 75) {
            const pull = (1 - distance / 75);
            const translateY = -1.8 * pull;
            const tiltX = (distX / 75) * 1.2;
            char.style.setProperty('--mn-char-ty', `${translateY}px`);
            char.style.setProperty('--mn-char-tx', `${tiltX}px`);
          } else {
            char.style.removeProperty('--mn-char-ty');
            char.style.removeProperty('--mn-char-tx');
          }
        });
      }, { passive: true });

      heading.addEventListener('mouseleave', () => {
        chars.forEach((char) => {
          char.style.removeProperty('--mn-char-ty');
          char.style.removeProperty('--mn-char-tx');
        });
      });
    });
  }

  // Mobile Touch Wave & Tap Feedback on Hero Typography
  if (heroHeadings.length && !finePointer && !reduceMotion) {
    heroHeadings.forEach((heading) => {
      const chars = heading.querySelectorAll('.forma-hero-char');
      if (!chars.length) return;

      const handleTouch = (e) => {
        if (!e.touches || !e.touches[0]) return;
        const touchX = e.touches[0].clientX;
        const touchY = e.touches[0].clientY;

        chars.forEach((char) => {
          const rect = char.getBoundingClientRect();
          const charCenterX = rect.left + rect.width / 2;
          const charCenterY = rect.top + rect.height / 2;
          const dist = Math.hypot(touchX - charCenterX, touchY - charCenterY);

          if (dist < 60) {
            const pull = (1 - dist / 60);
            char.style.setProperty('--mn-char-ty', (-4 * pull) + 'px');
            char.style.setProperty('--mn-char-tx', (((touchX - charCenterX) / 60) * 2) + 'px');
            char.style.color = '#00D9E8';
            char.style.textShadow = '0 0 14px rgba(0, 217, 232, 0.7)';
          } else {
            char.style.removeProperty('--mn-char-ty');
            char.style.removeProperty('--mn-char-tx');
            char.style.removeProperty('color');
            char.style.removeProperty('text-shadow');
          }
        });
      };

      const resetTouch = () => {
        chars.forEach((char) => {
          char.style.removeProperty('--mn-char-ty');
          char.style.removeProperty('--mn-char-tx');
          char.style.removeProperty('color');
          char.style.removeProperty('text-shadow');
        });
      };

      heading.addEventListener('touchstart', handleTouch, { passive: true });
      heading.addEventListener('touchmove', handleTouch, { passive: true });
      heading.addEventListener('touchend', resetTouch, { passive: true });
      heading.addEventListener('touchcancel', resetTouch, { passive: true });
    });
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

  // =========================================================================
  // Forma Design Studio — Sticky Stacking Cards Interactive Scroll Physics
  // =========================================================================
  function initStickyStackingCards() {
    const stackContainer = document.getElementById('formaDiseaseStack');
    if (!stackContainer) return;

    const cards = Array.from(stackContainer.querySelectorAll('.forma-stack-card'));
    if (cards.length === 0) return;

    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReducedMotion) return;

    let ticking = false;

    function updateCardStack() {
      cards.forEach((card, i) => {
        if (i === cards.length - 1) return;

        const nextCard = cards[i + 1];
        const cardRect = card.getBoundingClientRect();
        const nextRect = nextCard.getBoundingClientRect();

        const distance = nextRect.top - cardRect.top;
        const totalTravel = cardRect.height || 420;

        if (distance < totalTravel && distance > 0) {
          const progress = 1 - Math.max(0, Math.min(1, distance / totalTravel));
          const scale = 1 - (progress * 0.055);
          const brightness = 1 - (progress * 0.22);
          const opacity = 1 - (progress * 0.12);

          card.style.transform = 'scale(' + scale.toFixed(4) + ')';
          card.style.filter = 'brightness(' + brightness.toFixed(3) + ')';
          card.style.opacity = opacity.toFixed(3);
        } else if (distance <= 0) {
          card.style.transform = 'scale(0.945)';
          card.style.filter = 'brightness(0.78)';
          card.style.opacity = '0.88';
        } else {
          card.style.transform = '';
          card.style.filter = '';
          card.style.opacity = '';
        }
      });

      ticking = false;
    }

    window.addEventListener('scroll', () => {
      if (!ticking) {
        window.requestAnimationFrame(updateCardStack);
        ticking = true;
      }
    }, { passive: true });

    window.addEventListener('resize', () => {
      if (!ticking) {
        window.requestAnimationFrame(updateCardStack);
        ticking = true;
      }
    }, { passive: true });

    updateCardStack();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initStickyStackingCards);
  } else {
    initStickyStackingCards();
  }
})();
