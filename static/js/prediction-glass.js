/* MediNova Prediction Pages — Subtle Constellation Mesh & Glass Spotlight */
(function () {
  if (!document.body || !document.body.classList.contains('mn-prediction-page')) return;
  if (document.querySelector('link[href*="medinova-hybrid.css"], link[href*="medinova-2.css"]')) return;

  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const isTouch = 'ontouchstart' in window || navigator.maxTouchPoints > 0;

  // 1. Subtle Constellation Starfield Background
  if (!reducedMotion) {
    const canvas = document.createElement('canvas');
    canvas.id = 'mn-constellation-canvas';
    canvas.setAttribute('aria-hidden', 'true');
    document.body.prepend(canvas);

    const ctx = canvas.getContext('2d');
    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);
    let rafId = null;

    const nodes = Array.from({ length: 34 }, () => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.22,
      vy: (Math.random() - 0.5) * 0.22,
      r: Math.random() * 1.3 + 0.6,
    }));

    function draw() {
      if (document.hidden) {
        rafId = null;
        return;
      }
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        n.x += n.vx;
        n.y += n.vy;
        if (n.x < 0 || n.x > width) n.vx *= -1;
        if (n.y < 0 || n.y > height) n.vy *= -1;

        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(148, 163, 184, 0.34)';
        ctx.fill();

        for (let j = i + 1; j < nodes.length; j++) {
          const m = nodes[j];
          const dist = Math.hypot(n.x - m.x, n.y - m.y);
          if (dist < 160) {
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(m.x, m.y);
            ctx.strokeStyle = `rgba(148, 163, 184, ${(1 - dist / 160) * 0.11})`;
            ctx.lineWidth = 0.8;
            ctx.stroke();
          }
        }
      }
      rafId = requestAnimationFrame(draw);
    }

    window.addEventListener('resize', () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    });
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && !rafId) rafId = requestAnimationFrame(draw);
    });
    rafId = requestAnimationFrame(draw);
  }

  // 2. Cursor Spotlight on Glass Panels (Desktop only)
  if (!isTouch && !reducedMotion) {
    document.querySelectorAll('.form-card, .glassmorphic-scanner-card').forEach((card) => {
      card.addEventListener('mousemove', (e) => {
        const rect = card.getBoundingClientRect();
        card.style.setProperty('--mx', `${e.clientX - rect.left}px`);
        card.style.setProperty('--my', `${e.clientY - rect.top}px`);
      });
    });
  }

  // 3. Drag-active visual polish on upload dropzones
  document.querySelectorAll('.file-upload-area, .scanner-drop-zone').forEach((dz) => {
    dz.addEventListener('dragenter', () => dz.classList.add('drag-active'));
    dz.addEventListener('dragover', () => dz.classList.add('drag-active'));
    dz.addEventListener('dragleave', () => dz.classList.remove('drag-active'));
    dz.addEventListener('drop', () => dz.classList.remove('drag-active'));
  });
})();
