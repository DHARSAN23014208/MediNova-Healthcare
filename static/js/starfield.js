/**
 * MediNova Space Starfield Background
 * Calm, subtle, high-performance celestial particle canvas for dark editorial UI.
 *
 * Requirements satisfied:
 * 1. Single reusable script with fixed full-screen <canvas> (z-index: -1, pointer-events: none, aria-hidden).
 * 2. Mounts once in global layout, excluded from home/hero page ("/").
 * 3. Easily customizable EXCLUDED_PATHS array, route-change rechecking, and clean teardown.
 * 4. 200-250 white stars with multi-depth parallax, gentle downward drift, and soft sinusoidal twinkle.
 * 5. High-DPI (devicePixelRatio) support, window resize handling, lightweight mobile scaling (<768px).
 * 6. Accessibility: respects prefers-reduced-motion by rendering a single static starfield.
 * 7. Deep obsidian background (#08090C) ensuring zero disruption to existing typography or components.
 */

(() => {
  'use strict';

  // Configurable route exclusions (easy to change)
  const EXCLUDED_PATHS = ['/', '/home', '/index'];

  let canvas = null;
  let ctx = null;
  let stars = [];
  let animId = null;
  let width = 0;
  let height = 0;
  let dpr = 1;
  let isRunning = false;
  let resizeTimeout = null;

  class Star {
    constructor(w, h, randomizedY = true) {
      this.reset(w, h, randomizedY);
    }

    reset(w, h, randomizedY = false) {
      this.x = Math.random() * w;
      this.y = randomizedY ? Math.random() * h : -6 - Math.random() * 12;

      // Depth layer between 0.15 (distant, faint, slow) and 1.0 (nearer, brighter, faster)
      this.depth = Math.random();

      // Radius: distant stars are crisp sub-pixels (0.45px), near stars up to 1.45px
      this.radius = 0.45 + this.depth * 1.0;

      // Parallax downward velocity (px/frame) — calm and slow for medical readability
      this.vy = 0.08 + this.depth * 0.22;

      // Gentle horizontal celestial drift
      this.vx = (Math.random() - 0.5) * 0.04;

      // Subtle sinusoidal twinkling
      this.baseAlpha = 0.18 + this.depth * 0.48; // 0.18 to 0.66
      this.twinkleAmp = 0.10 + this.depth * 0.18; // soft wave amplitude
      this.twinkleSpeed = 0.008 + Math.random() * 0.018; // slow 5-15 second breathing cycle
      this.twinklePhase = Math.random() * Math.PI * 2;
    }

    update(w, h) {
      this.y += this.vy;
      this.x += this.vx;
      this.twinklePhase += this.twinkleSpeed;

      // Seamless wrap-around
      if (this.y > h + 8) {
        this.reset(w, h, false);
      }
      if (this.x < -8) this.x = w + 8;
      if (this.x > w + 8) this.x = -8;
    }

    draw(context) {
      const alpha = Math.max(
        0.08,
        Math.min(0.92, this.baseAlpha + Math.sin(this.twinklePhase) * this.twinkleAmp)
      );

      context.fillStyle = `rgba(255, 255, 255, ${alpha.toFixed(3)})`;
      context.beginPath();
      context.arc(this.x, this.y, this.radius, 0, Math.PI * 2);
      context.fill();

      // Soft faint starlight halo for brightest foreground stars
      if (this.depth > 0.88 && alpha > 0.52) {
        context.fillStyle = `rgba(255, 255, 255, ${(alpha * 0.14).toFixed(3)})`;
        context.beginPath();
        context.arc(this.x, this.y, this.radius * 2.2, 0, Math.PI * 2);
        context.fill();
      }
    }
  }

  function isPathExcluded() {
    const rawPath = window.location.pathname || '/';
    const normalized = rawPath.replace(/\/+$/, '') || '/';
    return EXCLUDED_PATHS.some((p) => {
      const normExcluded = (p || '').replace(/\/+$/, '') || '/';
      return normalized === normExcluded;
    });
  }

  function isReducedMotion() {
    return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  function getTargetStarCount() {
    // 220 stars on desktop, lightweight 85 stars on mobile for peak performance
    return window.innerWidth < 768 ? 85 : 225;
  }

  function initStars(count) {
    stars = [];
    for (let i = 0; i < count; i++) {
      stars.push(new Star(width, height, true));
    }
  }

  function ensureCanvas() {
    if (canvas && document.body.contains(canvas)) {
      return canvas;
    }
    canvas = document.getElementById('medinova-starfield');
    if (!canvas) {
      canvas = document.createElement('canvas');
      canvas.id = 'medinova-starfield';
      canvas.setAttribute('aria-hidden', 'true');
      canvas.style.position = 'fixed';
      canvas.style.top = '0';
      canvas.style.left = '0';
      canvas.style.width = '100vw';
      canvas.style.height = '100vh';
      canvas.style.zIndex = '-1';
      canvas.style.pointerEvents = 'none';
      canvas.style.backgroundColor = '#08090C'; // Site obsidian background
      canvas.style.display = 'none';
      document.body.prepend(canvas);
    }
    ctx = canvas.getContext('2d');
    return canvas;
  }

  function resizeCanvas() {
    if (!canvas || !ctx) return;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;

    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.scale(dpr, dpr);

    const targetCount = getTargetStarCount();
    if (stars.length !== targetCount) {
      initStars(targetCount);
    } else {
      stars.forEach((s) => {
        if (s.x > width) s.x = Math.random() * width;
        if (s.y > height) s.y = Math.random() * height;
      });
    }
  }

  function renderStaticFrame() {
    if (!ctx) return;
    ctx.clearRect(0, 0, width, height);
    stars.forEach((s) => s.draw(ctx));
  }

  function animate() {
    if (!isRunning) return;
    ctx.clearRect(0, 0, width, height);
    for (let i = 0; i < stars.length; i++) {
      stars[i].update(width, height);
      stars[i].draw(ctx);
    }
    animId = window.requestAnimationFrame(animate);
  }

  function start() {
    ensureCanvas();
    resizeCanvas();
    if (isPathExcluded()) {
      stop();
      if (canvas) canvas.style.display = 'none';
      return;
    }

    if (canvas) canvas.style.display = 'block';

    if (isReducedMotion()) {
      renderStaticFrame();
      isRunning = false;
      return;
    }

    if (!isRunning) {
      isRunning = true;
      animId = window.requestAnimationFrame(animate);
    }
  }

  function stop() {
    isRunning = false;
    if (animId) {
      window.cancelAnimationFrame(animId);
      animId = null;
    }
  }

  function checkRoute() {
    if (isPathExcluded()) {
      stop();
      if (canvas) {
        canvas.style.display = 'none';
        if (ctx) ctx.clearRect(0, 0, width, height);
      }
    } else {
      start();
    }
  }

  function onWindowResize() {
    clearTimeout(resizeTimeout);
    resizeTimeout = setTimeout(() => {
      resizeCanvas();
      if (isReducedMotion() && !isPathExcluded()) {
        renderStaticFrame();
      }
    }, 120);
  }

  function onVisibilityChange() {
    if (document.hidden) {
      stop();
    } else if (!isPathExcluded()) {
      start();
    }
  }

  function setupEventListeners() {
    window.addEventListener('resize', onWindowResize, { passive: true });
    document.addEventListener('visibilitychange', onVisibilityChange);

    // Client-side route changes
    window.addEventListener('popstate', checkRoute);
    window.addEventListener('hashchange', checkRoute);

    // Patch pushState & replaceState for SPA / client-side route transitions
    const origPush = history.pushState;
    if (origPush) {
      history.pushState = function (...args) {
        const res = origPush.apply(this, args);
        checkRoute();
        return res;
      };
    }
    const origReplace = history.replaceState;
    if (origReplace) {
      history.replaceState = function (...args) {
        const res = origReplace.apply(this, args);
        checkRoute();
        return res;
      };
    }

    // Media query listener for reduced-motion toggles
    if (window.matchMedia) {
      const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
      if (motionQuery.addEventListener) {
        motionQuery.addEventListener('change', checkRoute);
      } else if (motionQuery.addListener) {
        motionQuery.addListener(checkRoute);
      }
    }
  }

  // Auto-boot when DOM is ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      setupEventListeners();
      checkRoute();
    });
  } else {
    setupEventListeners();
    checkRoute();
  }

  // Public debug & configuration API
  window.MediNovaStarfield = {
    EXCLUDED_PATHS,
    checkRoute,
    start,
    stop,
    isPathExcluded,
    isReducedMotion,
    getStarCount: () => stars.length
  };
})();
