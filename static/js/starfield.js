/**
 * MediNova Celestial Space Background Engine
 * High-performance, clinical-grade space background with drifting stars,
 * shooting comets, and sleek deep-space exploration craft.
 *
 * Requirements:
 * 1. Fixed full-screen <canvas> behind all content (z-index: -1, pointer-events: none, aria-hidden).
 * 2. On the home page, the top Hero section (Pic 1: Avatar with amber visor) remains pure black with ZERO animation.
 * 3. Starting at Pic 2 ("01 // MEDINOVA IN FIGURES") and continuing through to the end of the page (footer),
 *    the space animation (starfield, comets, spacecraft) is visible.
 * 4. Realistic comets: glowing head with cyan/white core and smooth tapered fading tail.
 * 5. Futuristic spacecraft: sleek clinical exploration vessel with amber visor, swept delta wings,
 *    pulsing cyan ion thruster plume, and blinking nav strobe, plus distant orbital satellite.
 * 6. High performance (requestAnimationFrame, devicePixelRatio scaling, mobile throttle, tab blur pausing).
 * 7. Accessibility (prefers-reduced-motion renders static frame).
 */

(() => {
  'use strict';

  // Configurable route exclusions (can be set to specific paths if needed)
  const EXCLUDED_PATHS = [];

  let canvas = null;
  let ctx = null;
  let stars = [];
  let comets = [];
  let spaceCrafts = [];
  let animId = null;
  let width = 0;
  let height = 0;
  let dpr = 1;
  let isRunning = false;
  let resizeTimeout = null;
  let heroEl = null;
  let heroBottom = 0;

  // =========================================================================
  // 1. STAR CLASS (Serene, Multi-Depth Parallax Background)
  // =========================================================================
  class Star {
    constructor(w, h, randomizedY = true) {
      this.reset(w, h, randomizedY);
    }

    reset(w, h, randomizedY = false) {
      this.x = Math.random() * w;
      this.y = randomizedY ? Math.random() * h : -6 - Math.random() * 12;

      // Depth layer between 0.15 (distant, faint, slow) and 1.0 (nearer, brighter, faster)
      this.depth = Math.random();

      // Radius: distant stars are crisp sub-pixels (0.6px), near stars up to 2.0px
      this.radius = 0.6 + this.depth * 1.35;

      // Parallax downward velocity (px/frame) - calm and slow for medical readability
      this.vy = 0.08 + this.depth * 0.22;

      // Gentle horizontal celestial drift
      this.vx = (Math.random() - 0.5) * 0.04;

      // Subtle sinusoidal twinkling
      this.baseAlpha = 0.25 + this.depth * 0.55;
      this.twinkleAmp = 0.12 + this.depth * 0.20;
      this.twinkleSpeed = 0.008 + Math.random() * 0.018;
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

  // =========================================================================
  // 2. COMET CLASS (Shooting Star with Glowing Nucleus & Fading Tail)
  // =========================================================================
  class Comet {
    constructor() {
      this.active = false;
      this.reset();
    }

    reset() {
      this.active = false;
      this.x = 0;
      this.y = 0;
      this.vx = 0;
      this.vy = 0;
      this.length = 0;
      this.tailHistory = [];
      this.maxHistory = 15;
      this.alpha = 0;
      this.maxAlpha = 0.85;
      this.life = 0;
      this.maxLife = 0;
      this.size = 1.6;
      // Staggered cooldown: 180 to 480 frames (~3 to 8 seconds at 60fps)
      this.spawnCooldown = 90 + Math.floor(Math.random() * 320);
    }

    spawn(w, h, minY = 0) {
      this.active = true;
      this.spawnCooldown = 0;
      this.tailHistory = [];

      // Trajectory: diagonal sweep across space
      const goLeft = Math.random() < 0.65;
      const speed = 11 + Math.random() * 7; // 11 to 18 px/frame
      const angle = goLeft
        ? Math.PI * 0.72 + (Math.random() - 0.5) * 0.22
        : Math.PI * 0.28 + (Math.random() - 0.5) * 0.22;

      this.vx = Math.cos(angle) * speed;
      this.vy = Math.sin(angle) * speed;

      // Spawn location (adjusted for visible area below minY)
      if (goLeft) {
        this.x = w * 0.35 + Math.random() * (w * 0.75);
      } else {
        this.x = -40 + Math.random() * (w * 0.5);
      }
      this.y = Math.max(minY + 10, minY + Math.random() * Math.min(180, Math.max(60, (h - minY) * 0.45)));

      this.length = 150 + Math.random() * 110;
      this.size = 1.6 + Math.random() * 0.9;
      this.maxAlpha = 0.85 + Math.random() * 0.15;
      this.alpha = 0;
      this.life = 0;
      this.maxLife = 52 + Math.floor(Math.random() * 32);
    }

    update(w, h, minY = 0) {
      if (!this.active) {
        this.spawnCooldown--;
        if (this.spawnCooldown <= 0) {
          this.spawn(w, h, minY);
        }
        return;
      }

      this.life++;
      this.x += this.vx;
      this.y += this.vy;

      this.tailHistory.unshift({ x: this.x, y: this.y });
      if (this.tailHistory.length > this.maxHistory) {
        this.tailHistory.pop();
      }

      // Smooth fade in / hold / fade out
      const progress = this.life / this.maxLife;
      if (progress < 0.2) {
        this.alpha = (progress / 0.2) * this.maxAlpha;
      } else if (progress > 0.65) {
        this.alpha = ((1 - progress) / 0.35) * this.maxAlpha;
      } else {
        this.alpha = this.maxAlpha;
      }

      if (this.life >= this.maxLife || this.y > h + 120 || this.x < -150 || this.x > w + 150) {
        this.reset();
      }
    }

    draw(context) {
      if (!this.active || this.alpha <= 0.01 || this.tailHistory.length < 2) return;

      const tailEnd = this.tailHistory[this.tailHistory.length - 1];
      const head = this.tailHistory[0];

      // Linear gradient along trajectory
      const grad = context.createLinearGradient(tailEnd.x, tailEnd.y, head.x, head.y);
      grad.addColorStop(0, 'rgba(56, 189, 248, 0)');
      grad.addColorStop(0.35, `rgba(56, 189, 248, ${(this.alpha * 0.30).toFixed(3)})`);
      grad.addColorStop(0.85, `rgba(180, 240, 255, ${(this.alpha * 0.75).toFixed(3)})`);
      grad.addColorStop(1, `rgba(255, 255, 255, ${this.alpha.toFixed(3)})`);

      context.save();
      context.strokeStyle = grad;
      context.lineWidth = this.size * 1.6;
      context.lineCap = 'round';
      context.beginPath();
      context.moveTo(tailEnd.x, tailEnd.y);
      context.lineTo(head.x, head.y);
      context.stroke();

      // Bright nucleus head
      context.fillStyle = `rgba(255, 255, 255, ${this.alpha.toFixed(3)})`;
      context.beginPath();
      context.arc(head.x, head.y, this.size, 0, Math.PI * 2);
      context.fill();

      // Outer cyan coma glow
      context.fillStyle = `rgba(0, 217, 232, ${(this.alpha * 0.35).toFixed(3)})`;
      context.beginPath();
      context.arc(head.x, head.y, this.size * 2.4, 0, Math.PI * 2);
      context.fill();
      context.restore();
    }
  }

  // =========================================================================
  // 3. SPACECRAFT CLASS (Clinical Exploration Shuttle & Orbital Satellite)
  // =========================================================================
  class SpaceCraft {
    constructor(type = 'explorer') {
      this.type = type; // 'explorer' or 'satellite'
      this.active = false;
      this.reset();
    }

    reset() {
      this.active = false;
      this.x = -100;
      this.y = 0;
      this.baseY = 0;
      this.vx = 0;
      this.vy = 0;
      this.scale = 1;
      this.angle = 0;
      this.time = 0;
      this.direction = 1; // 1 = left-to-right, -1 = right-to-left
      // Staggered launch cooldown: 240 to 650 frames (~4 to 11 seconds)
      this.cooldown = this.type === 'explorer'
        ? 120 + Math.floor(Math.random() * 260)
        : 280 + Math.floor(Math.random() * 400);
    }

    spawn(w, h, minY = 0) {
      this.active = true;
      this.cooldown = 0;
      this.time = 0;

      // Explorer travels mostly left-to-right; satellite can orbit either way
      this.direction = this.type === 'explorer'
        ? (Math.random() < 0.8 ? 1 : -1)
        : (Math.random() < 0.5 ? 1 : -1);

      const speed = this.type === 'explorer'
        ? (0.42 + Math.random() * 0.32) // 0.42 to 0.74 px/frame (~35-45s flight)
        : (0.22 + Math.random() * 0.20); // slower, more distant orbit

      this.vx = this.direction * speed;
      this.vy = (Math.random() - 0.5) * 0.06;

      // Available vertical space below minY
      const availableH = Math.max(180, h - minY - 140);
      this.baseY = minY + 50 + Math.random() * availableH;
      this.y = this.baseY;

      if (this.direction === 1) {
        this.x = -75;
      } else {
        this.x = w + 75;
      }

      this.angle = Math.atan2(this.vy, this.vx);

      const isMobile = w < 768;
      if (this.type === 'explorer') {
        this.scale = isMobile ? 1.05 : (1.45 + Math.random() * 0.25);
      } else {
        this.scale = isMobile ? 0.75 : (0.95 + Math.random() * 0.20);
      }
    }

    update(w, h, minY = 0) {
      if (!this.active) {
        this.cooldown--;
        if (this.cooldown <= 0) {
          this.spawn(w, h, minY);
        }
        return;
      }

      this.time++;
      this.x += this.vx;

      // Ensure spacecraft cruises inside visible sky below hero
      if (this.baseY < minY + 35 && h - minY > 140) {
        this.baseY = minY + 45 + Math.random() * (h - minY - 90);
        this.y = this.baseY;
      }

      // Gentle orbital micro-oscillation
      const waveFreq = this.type === 'explorer' ? 0.022 : 0.015;
      const waveAmp = this.type === 'explorer' ? 4.5 : 2.5;
      this.y = this.baseY + Math.sin(this.time * waveFreq) * waveAmp + (this.time * this.vy);
      this.angle = Math.atan2(this.vy + Math.cos(this.time * waveFreq) * 0.08, this.vx);

      // Off-screen boundary checks
      if (this.direction === 1 && this.x > w + 95) {
        this.reset();
      } else if (this.direction === -1 && this.x < -95) {
        this.reset();
      }
    }

    draw(context) {
      if (!this.active) return;

      context.save();
      context.translate(this.x, this.y);
      context.rotate(this.angle);
      context.scale(this.scale * (this.direction === -1 ? -1 : 1), this.scale);

      const t = this.time;

      if (this.type === 'explorer') {
        // -------------------------------------------------------------
        // A. CLINICAL EXPLORATION SHUTTLE
        // -------------------------------------------------------------
        // 1. Dual Ion Engine Exhaust Plumes (Pulsing Electric Cyan Plasma)
        const plumeLen = 22 + Math.sin(t * 0.38) * 6;
        const plumeGrad = context.createLinearGradient(-13, 0, -13 - plumeLen, 0);
        plumeGrad.addColorStop(0, 'rgba(255, 255, 255, 1.0)');
        plumeGrad.addColorStop(0.25, 'rgba(0, 217, 232, 0.95)');
        plumeGrad.addColorStop(0.65, 'rgba(14, 165, 233, 0.55)');
        plumeGrad.addColorStop(1, 'rgba(56, 189, 248, 0)');

        context.fillStyle = plumeGrad;
        context.beginPath();
        context.moveTo(-13, -3);
        context.lineTo(-13 - plumeLen, 0);
        context.lineTo(-13, 3);
        context.closePath();
        context.fill();

        // 2. Swept Delta Wings (Deep Slate with Bright Cyan Edges)
        context.fillStyle = '#1E293B';
        context.strokeStyle = '#00D9E8';
        context.lineWidth = 1.2;

        // Port Wing (top)
        context.beginPath();
        context.moveTo(4, -4);
        context.lineTo(-6, -14);
        context.lineTo(-13, -13);
        context.lineTo(-8, -4);
        context.closePath();
        context.fill();
        context.stroke();

        // Starboard Wing (bottom)
        context.beginPath();
        context.moveTo(4, 4);
        context.lineTo(-6, 14);
        context.lineTo(-13, 13);
        context.lineTo(-8, 4);
        context.closePath();
        context.fill();
        context.stroke();

        // 3. Main Aerodynamic Fuselage (Titanium / Obsidian Shading)
        const hullGrad = context.createLinearGradient(0, -6, 0, 6);
        hullGrad.addColorStop(0, '#E2E8F0');
        hullGrad.addColorStop(0.35, '#94A3B8');
        hullGrad.addColorStop(0.7, '#475569');
        hullGrad.addColorStop(1, '#1E293B');

        context.fillStyle = hullGrad;
        context.strokeStyle = '#FFFFFF';
        context.lineWidth = 1.2;

        context.beginPath();
        context.moveTo(20, 0);       // Sleek nose cone
        context.lineTo(5, -4.5);     // Port shoulder
        context.lineTo(-13, -4.5);   // Port engine mount
        context.lineTo(-15, 0);      // Core nozzle
        context.lineTo(-13, 4.5);    // Starboard engine mount
        context.lineTo(5, 4.5);      // Starboard shoulder
        context.closePath();
        context.fill();
        context.stroke();

        // 4. Amber Cockpit Visor (Echoing MediNova Avatar)
        context.fillStyle = 'rgba(255, 140, 20, 0.95)';
        context.beginPath();
        context.moveTo(14, 0);
        context.lineTo(7, -2.5);
        context.lineTo(5, 0);
        context.lineTo(7, 2.5);
        context.closePath();
        context.fill();

        // Amber visor glow
        context.fillStyle = 'rgba(255, 140, 20, 0.4)';
        context.beginPath();
        context.arc(9, 0, 4, 0, Math.PI * 2);
        context.fill();

        // 5. Pulsing Cyan Navigation Strobe Beacon
        const strobe = (Math.sin(t * 0.12) > 0.82);
        if (strobe) {
          context.fillStyle = '#00D9E8';
          context.beginPath();
          context.arc(-6, -14, 2.2, 0, Math.PI * 2);
          context.arc(-6, 14, 2.2, 0, Math.PI * 2);
          context.fill();

          context.fillStyle = 'rgba(0, 217, 232, 0.55)';
          context.beginPath();
          context.arc(-6, -14, 5.5, 0, Math.PI * 2);
          context.arc(-6, 14, 5.5, 0, Math.PI * 2);
          context.fill();
        }
      } else {
        // -------------------------------------------------------------
        // B. ORBITAL SATELLITE (Solar Arrays + Telemetry Core)
        // -------------------------------------------------------------
        // 1. Solar Panels (Photovoltaic Solar Arrays)
        context.fillStyle = '#0284C7';
        context.strokeStyle = '#38BDF8';
        context.lineWidth = 1;

        // Port Array
        context.fillRect(-16, -18, 9, 36);
        context.strokeRect(-16, -18, 9, 36);

        // Starboard Array
        context.fillRect(7, -18, 9, 36);
        context.strokeRect(7, -18, 9, 36);

        // Grid lines on solar cells
        context.strokeStyle = 'rgba(255, 255, 255, 0.5)';
        context.beginPath();
        context.moveTo(-16, -6); context.lineTo(-7, -6);
        context.moveTo(-16, 6);  context.lineTo(-7, 6);
        context.moveTo(7, -6);   context.lineTo(16, -6);
        context.moveTo(7, 6);    context.lineTo(16, 6);
        context.stroke();

        // 2. Central Science Core Module
        context.fillStyle = '#F8FAFC';
        context.strokeStyle = '#00D9E8';
        context.lineWidth = 1.2;
        context.beginPath();
        context.rect(-6, -8, 12, 16);
        context.fill();
        context.stroke();

        // 3. Communications Dish / Antenna
        context.strokeStyle = '#FFFFFF';
        context.lineWidth = 1;
        context.beginPath();
        context.moveTo(0, 8);
        context.lineTo(0, 18);
        context.stroke();

        // 4. Blinking Telemetry Signal
        if (Math.sin(t * 0.15) > 0.75) {
          context.fillStyle = '#F43F5E';
          context.beginPath();
          context.arc(0, 18, 2.5, 0, Math.PI * 2);
          context.fill();
        }
      }

      context.restore();
    }
  }

  // =========================================================================
  // 4. CANVAS MANAGEMENT & HERO DETECTION
  // =========================================================================
  function getHeroBottom() {
    if (!heroEl || !document.body.contains(heroEl)) {
      heroEl = document.querySelector('.forma-hero');
    }
    if (!heroEl) return 0;
    const rect = heroEl.getBoundingClientRect();
    return Math.max(0, rect.bottom);
  }

  function isPathExcluded() {
    if (!EXCLUDED_PATHS.length) return false;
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
    // 220 stars on desktop, lightweight 85 on mobile
    return window.innerWidth < 768 ? 85 : 220;
  }

  function initElements() {
    const starCount = getTargetStarCount();
    stars = [];
    for (let i = 0; i < starCount; i++) {
      stars.push(new Star(width, height, true));
    }

    // Comets: 2 instances with staggered timing
    comets = [new Comet(), new Comet()];
    // Pre-seed first comet so one is visible early in cosmic journey
    comets[0].spawn(width, height, heroBottom);
    comets[0].x = width * 0.52;
    comets[0].y = Math.max(80, height * 0.58);
    comets[0].tailHistory = [
      { x: comets[0].x, y: comets[0].y },
      { x: comets[0].x + 40, y: comets[0].y - 28 },
      { x: comets[0].x + 80, y: comets[0].y - 56 },
      { x: comets[0].x + 120, y: comets[0].y - 84 }
    ];
    comets[0].alpha = 0.88;

    // Spacecraft: 1 Clinical Explorer Shuttle + 1 Orbital Satellite
    spaceCrafts = [new SpaceCraft('explorer'), new SpaceCraft('satellite')];
    // Pre-position initial craft in open celestial zones so they are immediately visible
    spaceCrafts[0].active = true;
    spaceCrafts[0].direction = 1;
    spaceCrafts[0].x = 240;
    spaceCrafts[0].baseY = 535;
    spaceCrafts[0].y = 535;
    spaceCrafts[0].vx = 0.55;
    spaceCrafts[0].vy = 0.02;

    spaceCrafts[1].active = true;
    spaceCrafts[1].direction = -1;
    spaceCrafts[1].x = width * 0.55;
    spaceCrafts[1].baseY = 760;
    spaceCrafts[1].y = 760;
    spaceCrafts[1].vx = -0.32;
    spaceCrafts[1].vy = -0.01;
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
      canvas.style.backgroundColor = '#08090C';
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
      initElements();
    } else {
      stars.forEach((s) => {
        if (s.x > width) s.x = Math.random() * width;
        if (s.y > height) s.y = Math.random() * height;
      });
    }

    heroBottom = getHeroBottom();
  }

  function renderStaticFrame() {
    if (!ctx) return;
    ctx.clearRect(0, 0, width, height);
    heroBottom = getHeroBottom();

    if (heroBottom >= height) return; // Entire viewport in hero

    ctx.save();
    if (heroBottom > 0) {
      ctx.beginPath();
      ctx.rect(0, heroBottom, width, height - heroBottom);
      ctx.clip();
    }
    stars.forEach((s) => s.draw(ctx));
    ctx.restore();
  }

  // =========================================================================
  // 5. MAIN ANIMATION LOOP
  // =========================================================================
  function animate() {
    if (!isRunning) return;

    ctx.clearRect(0, 0, width, height);

    // Dynamic Hero Exclusion Clipping
    heroBottom = getHeroBottom();

    // If hero section (Pic 1) currently covers the whole viewport,
    // skip celestial rendering completely (hero remains pure obsidian black).
    if (heroBottom < height) {
      ctx.save();

      // Clip area: starts exactly at heroBottom (where Pic 2 begins) down to bottom
      if (heroBottom > 0) {
        ctx.beginPath();
        ctx.rect(0, heroBottom, width, height - heroBottom);
        ctx.clip();
      }

      // 1. Render Stars
      for (let i = 0; i < stars.length; i++) {
        stars[i].update(width, height);
        stars[i].draw(ctx);
      }

      // 2. Render Comets (Shooting Stars)
      for (let j = 0; j < comets.length; j++) {
        comets[j].update(width, height, heroBottom);
        comets[j].draw(ctx);
      }

      // 3. Render Spacecraft (Shuttle & Satellite)
      for (let k = 0; k < spaceCrafts.length; k++) {
        spaceCrafts[k].update(width, height, heroBottom);
        spaceCrafts[k].draw(ctx);
      }

      ctx.restore();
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

  function onScroll() {
    heroBottom = getHeroBottom();
    if (isReducedMotion() && !isPathExcluded()) {
      renderStaticFrame();
    }
  }

  function setupEventListeners() {
    window.addEventListener('resize', onWindowResize, { passive: true });
    window.addEventListener('scroll', onScroll, { passive: true });
    document.addEventListener('visibilitychange', onVisibilityChange);

    window.addEventListener('popstate', checkRoute);
    window.addEventListener('hashchange', checkRoute);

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

    if (window.matchMedia) {
      const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
      if (motionQuery.addEventListener) {
        motionQuery.addEventListener('change', checkRoute);
      } else if (motionQuery.addListener) {
        motionQuery.addListener(checkRoute);
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      setupEventListeners();
      checkRoute();
    });
  } else {
    setupEventListeners();
    checkRoute();
  }

  // Debug & inspection API
  window.MediNovaStarfield = {
    EXCLUDED_PATHS,
    Comet,
    SpaceCraft,
    checkRoute,
    start,
    stop,
    getHeroBottom,
    isReducedMotion,
    getStarCount: () => stars.length,
    spawnComet: () => comets[0] && comets[0].spawn(width, height, heroBottom),
    spawnCraft: (type) => {
      const craft = spaceCrafts.find((c) => c.type === (type || 'explorer'));
      if (craft) craft.spawn(width, height, heroBottom);
    }
  };
})();
