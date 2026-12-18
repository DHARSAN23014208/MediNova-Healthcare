/**
 * MediNova Hybrid Motion System (Immersive, Lightweight, Accessible)
 * Uses vendored GSAP + ScrollTrigger + Lenis. Zero idle canvas loops.
 */
(function () {
  'use strict';

  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;
  let lenis = null;

  function initNav() {
    const nav = document.getElementById('mhNavbar');
    if (!nav) return;
    const onScroll = () => nav.classList.toggle('is-scrolled', window.scrollY > 10);
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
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

    // Scroll progress bar
    const bar = document.getElementById('mhScrollBar');
    if (bar && window.ScrollTrigger) {
      gsap.to(bar, {
        scaleX: 1, ease: 'none',
        scrollTrigger: { trigger: document.body, start: 'top top', end: 'bottom bottom', scrub: true }
      });
    }

    // Scroll reveals (keep legible above/below viewport; animate subtle lift)
    if (window.ScrollTrigger) {
      document.querySelectorAll('.mh-reveal').forEach((el) => {
        gsap.fromTo(el,
          { y: 18, opacity: 0.92 },
          {
            y: 0, opacity: 1, duration: 0.62, ease: 'power3.out', clearProps: 'transform,opacity',
            scrollTrigger: { trigger: el, start: 'top 92%', once: true }
          }
        );
      });

      const heroCard = document.getElementById('mhHeroVisual');
      if (heroCard) {
        gsap.to(heroCard, {
          yPercent: -6, ease: 'none',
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

    // Magnetic primary CTAs (desktop)
    if (finePointer) {
      document.querySelectorAll('.mh-btn-primary').forEach((btn) => {
        btn.addEventListener('pointermove', (e) => {
          const r = btn.getBoundingClientRect();
          gsap.to(btn, {
            x: (e.clientX - (r.left + r.width / 2)) * 0.14,
            y: (e.clientY - (r.top + r.height / 2)) * 0.14,
            duration: 0.25, ease: 'power2.out'
          });
        });
        btn.addEventListener('pointerleave', () => {
          gsap.to(btn, { x: 0, y: 0, duration: 0.35, ease: 'elastic.out(1, 0.5)' });
        });
      });
    }

    // Smooth scrolling via Lenis on desktop
    if (typeof window.Lenis !== 'undefined' && window.innerWidth >= 960) {
      try {
        lenis = new window.Lenis({ duration: 1.0, smoothWheel: true });
        if (window.ScrollTrigger) lenis.on('scroll', window.ScrollTrigger.update);
        const tick = (t) => { if (!lenis) return; lenis.raf(t); requestAnimationFrame(tick); };
        requestAnimationFrame(tick);
      } catch (e) {}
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
            window.gsap.fromTo(p, { y: 8, opacity: 0 }, { y: 0, opacity: 1, duration: 0.3, ease: 'power2.out' });
          }
        });
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initNav();
    initMotion();
    initTabs();
  });

  window.addEventListener('pagehide', () => {
    if (lenis && typeof lenis.destroy === 'function') {
      lenis.destroy();
      lenis = null;
    }
  }, { once: true });
})();
