/**
 * MediNova Hybrid Motion System (Immersive, Lightweight, Native 60fps Scroll)
 * Uses vendored GSAP + ScrollTrigger with pure native scrolling. Zero Lenis hijacking, zero idle rAF loops.
 */
(function () {
  'use strict';

  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;

  function initScrollChrome() {
    const nav = document.getElementById('mhNavbar');
    const bar = document.getElementById('mhScrollBar');
    if (!nav && !bar) return;

    let rafId = null;
    let lastScrolled = null;
    let lastProgress = -1;

    const update = () => {
      rafId = null;
      const y = window.scrollY || window.pageYOffset || 0;

      if (nav) {
        const scrolled = y > 10;
        if (scrolled !== lastScrolled) {
          lastScrolled = scrolled;
          nav.classList.toggle('is-scrolled', scrolled);
        }
      }

      if (bar) {
        const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
        const progress = maxScroll > 0 ? Math.max(0, Math.min(1, y / maxScroll)) : 0;
        if (Math.abs(progress - lastProgress) > 0.0005) {
          lastProgress = progress;
          bar.style.transform = `scaleX(${progress.toFixed(4)})`;
        }
      }
    };

    const schedule = () => {
      if (rafId === null) {
        rafId = requestAnimationFrame(update);
      }
    };

    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule, { passive: true });
    window.addEventListener('pagehide', () => {
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
      window.removeEventListener('scroll', schedule);
      window.removeEventListener('resize', schedule);
    }, { once: true });

    update();
  }

  function initMotion() {
    if (reduceMotion || typeof window.gsap === 'undefined') {
      document.querySelectorAll('.mh-reveal, .mh-hero-stagger').forEach((el) => {
        el.style.opacity = '1';
        el.style.transform = 'none';
      });
      return;
    }

    const gsap = window.gsap;
    if (window.ScrollTrigger) gsap.registerPlugin(window.ScrollTrigger);

    // Split hero headline words
    const h1 = document.querySelector('.mh-hero-h1');
    if (h1 && !h1.dataset.split) {
      h1.dataset.split = '1';
      h1.innerHTML = h1.textContent.trim().split(/\s+/).map(
        (w) => `<span style="display:inline-block;overflow:hidden;vertical-align:bottom;"><span class="mh-word" style="display:inline-block;">${w}</span></span>`
      ).join(' ');
      gsap.fromTo(h1.querySelectorAll('.mh-word'),
        { yPercent: 110, opacity: 0 },
        { yPercent: 0, opacity: 1, duration: 0.72, stagger: 0.06, ease: 'power3.out', clearProps: 'transform' }
      );
    }

    // Hero supporting stagger
    const heroItems = document.querySelectorAll('.mh-hero-stagger');
    if (heroItems.length) {
      gsap.fromTo(heroItems,
        { y: 18, opacity: 0 },
        { y: 0, opacity: 1, duration: 0.65, stagger: 0.08, delay: 0.1, ease: 'power3.out', clearProps: 'transform' }
      );
    }

    // Scroll reveals (keep legible above/below viewport; animate subtle lift once)
    if (window.ScrollTrigger) {
      document.querySelectorAll('.mh-reveal').forEach((el) => {
        gsap.fromTo(el,
          { y: 18, opacity: 0.92 },
          {
            y: 0, opacity: 1, duration: 0.56, ease: 'power3.out', clearProps: 'transform,opacity',
            scrollTrigger: { trigger: el, start: 'top 92%', once: true }
          }
        );
      });

      const heroCard = document.getElementById('mhHeroVisual');
      if (heroCard) {
        gsap.to(heroCard, {
          yPercent: -5, ease: 'none',
          scrollTrigger: { trigger: heroCard, start: 'top bottom', end: 'bottom top', scrub: true }
        });
      }
    }

    // SVG stroke draw
    document.querySelectorAll('.mh-draw-line').forEach((path) => {
      try {
        const len = path.getTotalLength();
        path.style.strokeDasharray = String(len);
        path.style.strokeDashoffset = String(len);
        gsap.to(path, {
          strokeDashoffset: 0, duration: 1.4, ease: 'power2.out',
          scrollTrigger: window.ScrollTrigger ? { trigger: path, start: 'top 88%', once: true } : undefined
        });
      } catch (e) {}
    });

    // Magnetic primary CTAs (desktop, cached rect + quickTo to avoid layout thrashing)
    if (finePointer) {
      const hasQuickTo = typeof gsap.quickTo === 'function';
      document.querySelectorAll('.mh-btn-primary').forEach((btn) => {
        let rect = null;
        const xTo = hasQuickTo ? gsap.quickTo(btn, 'x', { duration: 0.22, ease: 'power2.out' }) : null;
        const yTo = hasQuickTo ? gsap.quickTo(btn, 'y', { duration: 0.22, ease: 'power2.out' }) : null;

        btn.addEventListener('pointerenter', () => {
          rect = btn.getBoundingClientRect();
        }, { passive: true });

        btn.addEventListener('pointermove', (e) => {
          if (!rect) rect = btn.getBoundingClientRect();
          const dx = (e.clientX - (rect.left + rect.width / 2)) * 0.14;
          const dy = (e.clientY - (rect.top + rect.height / 2)) * 0.14;
          if (xTo && yTo) {
            xTo(dx);
            yTo(dy);
          } else {
            gsap.to(btn, { x: dx, y: dy, duration: 0.22, ease: 'power2.out' });
          }
        }, { passive: true });

        btn.addEventListener('pointerleave', () => {
          rect = null;
          gsap.to(btn, { x: 0, y: 0, duration: 0.35, ease: 'elastic.out(1, 0.5)', clearProps: 'transform' });
        }, { passive: true });
      });
    }
  }

  function initTabs() {
    document.querySelectorAll('[data-mh-tab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.getAttribute('data-mh-tab');
        document.querySelectorAll('[data-mh-tab]').forEach((t) => {
          const active = t === btn;
          t.classList.toggle('is-active', active);
          t.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        document.querySelectorAll('[data-mh-panel]').forEach((p) => {
          const show = p.getAttribute('data-mh-panel') === target;
          p.style.display = show ? 'block' : 'none';
          if (show && !reduceMotion && typeof window.gsap !== 'undefined') {
            window.gsap.fromTo(p, { y: 8, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: 'power2.out', clearProps: 'transform,opacity' });
          }
        });
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initScrollChrome();
    initMotion();
    initTabs();
  });

  window.addEventListener('pagehide', () => {
    if (window.ScrollTrigger && typeof window.ScrollTrigger.getAll === 'function') {
      window.ScrollTrigger.getAll().forEach((st) => st.kill());
    }
  }, { once: true });
})();
