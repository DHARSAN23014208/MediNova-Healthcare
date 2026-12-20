/**
 * MediNova x Medivora x Kringle Motion System (60fps Native Scroll)
 * - Zero Lenis hijacking, zero heavy blur, zero idle rAF loops.
 * - Single rAF-coalesced passive scroll/resize listener driving:
 *   navbar state, scroll progress bar, word-by-word manifesto illumination,
 *   and dual-direction portrait card parallax.
 * - Full prefers-reduced-motion support & clean pagehide teardown.
 */
(function () {
  'use strict';

  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;

  const cleanupCallbacks = [];

  function onCleanup(fn) {
    cleanupCallbacks.push(fn);
  }

  function initScrollEngine() {
    const nav = document.getElementById('mhNavbar');
    const bar = document.getElementById('mhScrollBar');
    const manifesto = document.getElementById('manifesto');
    const krWords = manifesto ? Array.prototype.slice.call(manifesto.querySelectorAll('.kr-word')) : [];
    const heroSection = document.querySelector('.mv-hero');
    const heroLeft = document.querySelector('.mv-hero-card--left');
    const heroRight = document.querySelector('.mv-hero-card--right');

    // Accessible static state for reduced motion
    if (reduceMotion && krWords.length) {
      krWords.forEach((w) => { w.style.opacity = '1'; });
    }

    if (!nav && !bar && !krWords.length && !heroLeft && !heroRight) return;

    let rafId = null;
    let lastScrolled = null;
    let lastProgress = -1;
    let lastParallax = 9999;
    const lastWordOps = krWords.map(() => -1);

    const clamp01 = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);

    const update = () => {
      rafId = null;
      const y = window.scrollY || window.pageYOffset || 0;
      const vh = window.innerHeight || 800;

      // 1. Sticky Navbar Scrolled State (boolean-guarded)
      if (nav) {
        const scrolled = y > 10;
        if (scrolled !== lastScrolled) {
          lastScrolled = scrolled;
          nav.classList.toggle('is-scrolled', scrolled);
        }
      }

      // 2. Top Scroll Progress Bar
      if (bar) {
        const maxScroll = document.documentElement.scrollHeight - vh;
        const progress = maxScroll > 0 ? clamp01(y / maxScroll) : 0;
        if (Math.abs(progress - lastProgress) > 0.0005) {
          lastProgress = progress;
          bar.style.transform = `scaleX(${progress.toFixed(4)})`;
        }
      }

      if (reduceMotion) return;

      // 3. Kringle Word-by-Word Scroll-Lit Manifesto (0.2 -> 1.0)
      if (krWords.length && manifesto) {
        const rect = manifesto.getBoundingClientRect();
        // Start lighting as manifesto enters lower 86% of viewport; finish by center-top 28%
        const startY = vh * 0.86;
        const endY = vh * 0.28;
        const travel = (startY - endY) + rect.height * 0.45;
        const rawProgress = travel > 0 ? (startY - rect.top) / travel : 1;
        const p = clamp01(rawProgress);
        const total = krWords.length;
        const windowSize = 0.16; // smooth overlapping illumination sweep

        for (let i = 0; i < total; i++) {
          const wordStart = (i / total) * (1 - windowSize);
          const lit = clamp01((p - wordStart) / windowSize);
          const op = 0.2 + lit * 0.8;
          if (Math.abs(op - lastWordOps[i]) > 0.015) {
            lastWordOps[i] = op;
            krWords[i].style.opacity = op.toFixed(2);
          }
        }
      }

      // 4. Dual-Direction Subtle Parallax on Hero Portrait Cards
      if (heroSection && (heroLeft || heroRight)) {
        const rect = heroSection.getBoundingClientRect();
        if (rect.bottom > -80 && rect.top < vh + 80) {
          const span = Math.max(1, rect.height + vh * 0.25);
          const norm = clamp01((vh - rect.top) / span); // 0 -> 1 across hero visibility
          const offset = (norm - 0.35) * 52; // subtle ~[-18px, +34px] range
          if (Math.abs(offset - lastParallax) > 0.2) {
            lastParallax = offset;
            if (heroLeft) heroLeft.style.setProperty('--mv-py', `${(-offset * 0.72).toFixed(1)}px`);
            if (heroRight) heroRight.style.setProperty('--mv-py', `${(offset * 0.72).toFixed(1)}px`);
          }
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
    onCleanup(() => {
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
      window.removeEventListener('scroll', schedule);
      window.removeEventListener('resize', schedule);
    });

    update();
  }

  function initStickers() {
    if (reduceMotion || !finePointer) return;
    document.querySelectorAll('.mv-sticker').forEach((el) => {
      const baseRot = el.dataset.mvSticker === 'care' ? 6 : -6;
      let rect = null;

      const onEnter = () => {
        rect = el.getBoundingClientRect();
      };
      const onMove = (e) => {
        if (!rect) rect = el.getBoundingClientRect();
        const nx = (e.clientX - (rect.left + rect.width / 2)) / Math.max(1, rect.width / 2);
        const ny = (e.clientY - (rect.top + rect.height / 2)) / Math.max(1, rect.height / 2);
        const tx = Math.max(-6, Math.min(6, nx * 5));
        const ty = Math.max(-5, Math.min(5, ny * 4));
        const rot = baseRot + nx * 7;
        el.style.setProperty('--st-x', `${tx.toFixed(1)}px`);
        el.style.setProperty('--st-y', `${ty.toFixed(1)}px`);
        el.style.setProperty('--st-rot', `${rot.toFixed(1)}deg`);
      };
      const onLeave = () => {
        rect = null;
        el.style.setProperty('--st-x', '0px');
        el.style.setProperty('--st-y', '0px');
        el.style.setProperty('--st-rot', `${baseRot}deg`);
      };

      el.addEventListener('pointerenter', onEnter, { passive: true });
      el.addEventListener('pointermove', onMove, { passive: true });
      el.addEventListener('pointerleave', onLeave, { passive: true });
      onCleanup(() => {
        el.removeEventListener('pointerenter', onEnter);
        el.removeEventListener('pointermove', onMove);
        el.removeEventListener('pointerleave', onLeave);
      });
    });
  }

  function initRibbonDrag() {
    const ribbon = document.getElementById('krRibbon');
    const dragLayer = document.getElementById('krRibbonDrag');
    const track = document.getElementById('krRibbonTrack');
    if (!ribbon || !dragLayer || !track) return;

    let dragging = false;
    let pointerId = null;
    let startX = 0;
    let baseOffset = 0;
    let currentOffset = 0;
    let movedDist = 0;
    let halfWidth = 0;

    const measureHalf = () => {
      halfWidth = track.scrollWidth / 2;
      if (!Number.isFinite(halfWidth) || halfWidth <= 0) halfWidth = 1000;
    };

    const wrapOffset = (val) => {
      if (halfWidth <= 0) return 0;
      let v = val % halfWidth;
      if (v > 0) v -= halfWidth;
      return v;
    };

    const onPointerDown = (e) => {
      if (e.button !== undefined && e.button !== 0 && e.pointerType === 'mouse') return;
      measureHalf();
      dragging = true;
      pointerId = e.pointerId;
      startX = e.clientX;
      baseOffset = currentOffset;
      movedDist = 0;
      ribbon.classList.add('is-dragging');
      if (ribbon.setPointerCapture) {
        try { ribbon.setPointerCapture(pointerId); } catch (err) {}
      }
    };

    const onPointerMove = (e) => {
      if (!dragging || e.pointerId !== pointerId) return;
      const dx = e.clientX - startX;
      movedDist = Math.max(movedDist, Math.abs(dx));
      currentOffset = wrapOffset(baseOffset + dx);
      dragLayer.style.setProperty('--kr-dx', `${currentOffset.toFixed(1)}px`);
    };

    const endDrag = (e) => {
      if (!dragging) return;
      if (e && e.pointerId !== undefined && e.pointerId !== pointerId) return;
      dragging = false;
      ribbon.classList.remove('is-dragging');
      if (ribbon.releasePointerCapture && pointerId !== null) {
        try { ribbon.releasePointerCapture(pointerId); } catch (err) {}
      }
      pointerId = null;
    };

    // Suppress navigation only if the user dragged rather than clicked
    const onClickCapture = (e) => {
      if (movedDist > 6) {
        e.preventDefault();
        e.stopPropagation();
        movedDist = 0;
      }
    };

    ribbon.addEventListener('pointerdown', onPointerDown, { passive: true });
    ribbon.addEventListener('pointermove', onPointerMove, { passive: true });
    ribbon.addEventListener('pointerup', endDrag, { passive: true });
    ribbon.addEventListener('pointercancel', endDrag, { passive: true });
    ribbon.addEventListener('click', onClickCapture, true);

    onCleanup(() => {
      ribbon.removeEventListener('pointerdown', onPointerDown);
      ribbon.removeEventListener('pointermove', onPointerMove);
      ribbon.removeEventListener('pointerup', endDrag);
      ribbon.removeEventListener('pointercancel', endDrag);
      ribbon.removeEventListener('click', onClickCapture, true);
    });
  }

  function initMotion() {
    const revealEls = document.querySelectorAll('.mh-reveal');
    const heroItems = document.querySelectorAll('.mh-hero-stagger');

    if (reduceMotion || typeof window.gsap === 'undefined') {
      revealEls.forEach((el) => {
        el.style.opacity = '1';
        el.style.transform = 'none';
      });
      heroItems.forEach((el) => {
        el.style.opacity = '1';
        el.style.transform = 'none';
      });
      return;
    }

    const gsap = window.gsap;
    if (window.ScrollTrigger) gsap.registerPlugin(window.ScrollTrigger);

    // Subtle hero stagger (starts readable at 0.92 opacity so hero feels instant)
    if (heroItems.length) {
      gsap.fromTo(heroItems,
        { y: 16, opacity: 0.92 },
        { y: 0, opacity: 1, duration: 0.62, stagger: 0.06, ease: 'power3.out', clearProps: 'transform,opacity' }
      );
    }

    // Subtle staggered card/section lift (always starts readable at opacity: 0.9)
    if (window.ScrollTrigger) {
      revealEls.forEach((el, idx) => {
        const tilt = idx % 2 === 0 ? -0.6 : 0.6;
        gsap.fromTo(el,
          { y: 18, rotation: tilt, opacity: 0.9 },
          {
            y: 0,
            rotation: 0,
            opacity: 1,
            duration: 0.56,
            ease: 'power3.out',
            clearProps: 'transform,opacity',
            scrollTrigger: { trigger: el, start: 'top 92%', once: true }
          }
        );
      });
    } else if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            gsap.fromTo(entry.target,
              { y: 18, opacity: 0.9 },
              { y: 0, opacity: 1, duration: 0.5, ease: 'power3.out', clearProps: 'transform,opacity' }
            );
            io.unobserve(entry.target);
          }
        });
      }, { threshold: 0.08 });
      revealEls.forEach((el) => io.observe(el));
      onCleanup(() => io.disconnect());
    }

    // SVG stroke draw
    document.querySelectorAll('.mh-draw-line').forEach((path) => {
      try {
        const len = path.getTotalLength();
        path.style.strokeDasharray = String(len);
        path.style.strokeDashoffset = String(len);
        gsap.to(path, {
          strokeDashoffset: 0,
          duration: 1.4,
          ease: 'power2.out',
          scrollTrigger: window.ScrollTrigger ? { trigger: path, start: 'top 88%', once: true } : undefined
        });
      } catch (e) {}
    });

    // Magnetic primary CTAs (desktop fine pointer, cached rect + quickTo)
    if (finePointer) {
      const hasQuickTo = typeof gsap.quickTo === 'function';
      document.querySelectorAll('.mh-btn-primary').forEach((btn) => {
        let rect = null;
        const xTo = hasQuickTo ? gsap.quickTo(btn, 'x', { duration: 0.2, ease: 'power2.out' }) : null;
        const yTo = hasQuickTo ? gsap.quickTo(btn, 'y', { duration: 0.2, ease: 'power2.out' }) : null;

        const onEnter = () => { rect = btn.getBoundingClientRect(); };
        const onMove = (e) => {
          if (!rect) rect = btn.getBoundingClientRect();
          const dx = (e.clientX - (rect.left + rect.width / 2)) * 0.12;
          const dy = (e.clientY - (rect.top + rect.height / 2)) * 0.12;
          if (xTo && yTo) {
            xTo(dx);
            yTo(dy);
          } else {
            gsap.to(btn, { x: dx, y: dy, duration: 0.2, ease: 'power2.out' });
          }
        };
        const onLeave = () => {
          rect = null;
          gsap.to(btn, { x: 0, y: 0, duration: 0.32, ease: 'elastic.out(1, 0.5)', clearProps: 'transform' });
        };

        btn.addEventListener('pointerenter', onEnter, { passive: true });
        btn.addEventListener('pointermove', onMove, { passive: true });
        btn.addEventListener('pointerleave', onLeave, { passive: true });
        onCleanup(() => {
          btn.removeEventListener('pointerenter', onEnter);
          btn.removeEventListener('pointermove', onMove);
          btn.removeEventListener('pointerleave', onLeave);
        });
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
            window.gsap.fromTo(p, { y: 8, opacity: 0.9 }, { y: 0, opacity: 1, duration: 0.28, ease: 'power2.out', clearProps: 'transform,opacity' });
          }
        });
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    initScrollEngine();
    initStickers();
    initRibbonDrag();
    initMotion();
    initTabs();
  });

  window.addEventListener('pagehide', () => {
    while (cleanupCallbacks.length) {
      const fn = cleanupCallbacks.pop();
      try { fn(); } catch (e) {}
    }
    if (window.ScrollTrigger && typeof window.ScrollTrigger.getAll === 'function') {
      window.ScrollTrigger.getAll().forEach((st) => st.kill());
    }
  }, { once: true });
})();
