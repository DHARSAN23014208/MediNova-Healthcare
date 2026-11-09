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


  // =========================================================================
  // Platform Workstation Tour Interactive Tab Switcher
  // =========================================================================
  function initPlatformTourTabs() {
    const tourTabs = document.querySelectorAll('.tour-tab-btn');
    const tourMediaImg = document.getElementById('tourMediaImg');
    const tourTitle = document.getElementById('tourTitle');
    const tourDesc = document.getElementById('tourDesc');
    const tourLink = document.getElementById('tourLink');

    if (!tourTabs.length || !tourMediaImg || !tourTitle || !tourDesc || !tourLink) {
      return;
    }

    const tourData = [
      {
        title: 'Multi-Modal OCR Lab Report Scanner',
        desc: 'Upload PDF, PNG, or JPEG pathology panels. MediNova automatically extracts clinical markers (HbA1c, Creatinine, Bilirubin, Blood Pressure), normalizes units, and routes values into validated risk models with instant confidence verification.',
        link: '/features#scanner',
        linkText: 'Explore Lab Report Scanner',
        image: '/static/images/stillroom_clinical_desk.webp'
      },
      {
        title: 'Verified Hospital & Specialist Directory',
        desc: 'Geolocation-driven hospital discovery across accredited oncology, cardiology, nephrology, and endocrinology centers. Filter by capacity, verified triage credentials, and emergency readiness.',
        link: '/features#hospitals',
        linkText: 'Discover Specialist Network',
        image: '/static/images/stillroom_reception_hall.webp'
      },
      {
        title: 'Priority Consultations & Triage Booking',
        desc: 'Direct clinical appointment scheduling synchronized with real-time specialist availability. Instant cryptographic confirmation slips ensure verifiable chain of custody for all clinical referrals.',
        link: '/appointments',
        linkText: 'Schedule Consultation',
        image: '/static/images/stillroom_telehealth_consult.webp'
      },
      {
        title: '30-Minute Ephemeral Quarantine Architecture',
        desc: 'Patient uploads undergo automated 30-minute TTL pruning in private storage, with inference verified by SHA-256 cryptographic attestation.',
        link: '/verify-report',
        linkText: 'Verify Cryptographic Integrity',
        image: '/static/images/stillroom_consultation_room.webp'
      }
    ];

    tourTabs.forEach((tab) => {
      tab.addEventListener('click', (e) => {
        e.preventDefault();
        const tabIdx = parseInt(tab.getAttribute('data-tab'), 10);
        if (isNaN(tabIdx) || !tourData[tabIdx]) return;

        tourTabs.forEach((t) => {
          t.classList.remove('is-active');
          t.setAttribute('aria-selected', 'false');
        });
        tab.classList.add('is-active');
        tab.setAttribute('aria-selected', 'true');

        const item = tourData[tabIdx];

        // Smooth transition
        tourMediaImg.style.opacity = '0.15';
        tourTitle.style.opacity = '0.3';
        tourDesc.style.opacity = '0.3';

        setTimeout(() => {
          tourMediaImg.src = item.image;
          tourTitle.textContent = item.title;
          tourDesc.textContent = item.desc;
          tourLink.setAttribute('href', item.link);
          const linkText = tourLink.querySelector('span');
          if (linkText) linkText.textContent = item.linkText;

          tourMediaImg.style.opacity = '1';
          tourTitle.style.opacity = '1';
          tourDesc.style.opacity = '1';
        }, 160);
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { initStickyStackingCards(); initPlatformTourTabs(); });
  } else {
    initStickyStackingCards();
    initPlatformTourTabs();
  }

  // =========================================================================
  // BioGen Obsidian/Chrome/Crimson UI Enhancements
  // =========================================================================

  // 1. Live Chennai / IST Clock (ticking every second)
  function initBiogenLiveClock() {
    const clockEls = [document.getElementById('biogenClockText'), document.getElementById('clinical-clock')].filter(Boolean);
    if (!clockEls.length) return;

    function updateTime() {
      try {
        const now = new Date();
        const istTime = new Intl.DateTimeFormat('en-IN', {
          timeZone: 'Asia/Kolkata',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: true
        }).format(now);
        clockEls.forEach(el => el.textContent = `${istTime} IST`);
      } catch (e) {
        const d = new Date();
        const utc = d.getTime() + (d.getTimezoneOffset() * 60000);
        const ist = new Date(utc + (3600000 * 5.5));
        let h = ist.getHours();
        const m = String(ist.getMinutes()).padStart(2, '0');
        const s = String(ist.getSeconds()).padStart(2, '0');
        const ampm = h >= 12 ? 'PM' : 'AM';
        h = h % 12 || 12;
        clockEls.forEach(el => el.textContent = `${String(h).padStart(2, '0')}:${m}:${s} ${ampm} IST`);
      }
    }
    updateTime();
    setInterval(updateTime, 1000);
  }

  // 2. Custom Laser Crimson Cursor Dot & Ring
  function initBiogenCursor() {
    const dot = document.getElementById('biogenCursorDot');
    const ring = document.getElementById('biogenCursorRing');
    const finePointer = window.matchMedia ? window.matchMedia('(hover: hover) and (pointer: fine)').matches : false;
    const reduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)').matches : false;
    if (!dot || !ring || !finePointer || reduce) return;

    let mouseX = -100, mouseY = -100;
    let ringX = -100, ringY = -100;

    window.addEventListener('mousemove', (e) => {
      mouseX = e.clientX;
      mouseY = e.clientY;
      dot.style.left = `${mouseX}px`;
      dot.style.top = `${mouseY}px`;
    }, { passive: true });

    function renderRing() {
      ringX += (mouseX - ringX) * 0.18;
      ringY += (mouseY - ringY) * 0.18;
      ring.style.left = `${ringX}px`;
      ring.style.top = `${ringY}px`;
      requestAnimationFrame(renderRing);
    }
    requestAnimationFrame(renderRing);

    const interactives = document.querySelectorAll('a, button, input, select, textarea, .biogen-tab-btn, .faq-q, .biogen-pipeline-row');
    interactives.forEach((el) => {
      el.addEventListener('mouseenter', () => {
        ring.style.width = '42px';
        ring.style.height = '42px';
        ring.style.borderColor = 'var(--crimson)';
        ring.style.backgroundColor = 'rgba(212, 21, 20, 0.10)';
        dot.style.transform = 'translate(-50%, -50%) scale(1.5)';
      });
      el.addEventListener('mouseleave', () => {
        ring.style.width = '28px';
        ring.style.height = '28px';
        ring.style.borderColor = 'var(--crimson)';
        ring.style.backgroundColor = 'transparent';
        dot.style.transform = 'translate(-50%, -50%) scale(1)';
      });
    });
  }

  // 3. BioGen Count-Up Numbers (easeOutExpo)
  function initBiogenCounters() {
    const counters = document.querySelectorAll('.biogen-counter');
    const reduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)').matches : false;
    if (!counters.length) return;

    function startCounter(el) {
      const target = parseFloat(el.getAttribute('data-target')) || 0;
      const prefix = el.getAttribute('data-prefix') || '';
      const suffix = el.getAttribute('data-suffix') || '';
      const isDecimal = String(target).includes('.');
      const duration = 1600;
      const start = performance.now();

      function update(now) {
        const elapsed = now - start;
        const progress = Math.min(elapsed / duration, 1);
        const ease = progress === 1 ? 1 : 1 - Math.pow(2, -10 * progress);
        const current = target * ease;
        el.textContent = `${prefix}${isDecimal ? current.toFixed(1) : Math.floor(current)}${suffix}`;
        if (progress < 1) {
          requestAnimationFrame(update);
        } else {
          el.textContent = `${prefix}${target}${suffix}`;
        }
      }
      requestAnimationFrame(update);
    }

    if ('IntersectionObserver' in window && !reduce) {
      const obs = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            startCounter(entry.target);
            observer.unobserve(entry.target);
          }
        });
      }, { threshold: 0.25 });
      counters.forEach((c) => obs.observe(c));
    } else {
      counters.forEach(startCounter);
    }
  }

  // 4. BioGen Tabbed Feature Switcher
  function initBiogenTabs() {
    const tabBtns = document.querySelectorAll('.biogen-tab-btn');
    if (!tabBtns.length) return;

    tabBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetId = btn.getAttribute('data-tab');
        tabBtns.forEach((b) => {
          b.classList.remove('is-active');
          b.setAttribute('aria-selected', 'false');
        });
        btn.classList.add('is-active');
        btn.setAttribute('aria-selected', 'true');

        const panels = document.querySelectorAll('.biogen-tab-content');
        panels.forEach((p) => {
          p.classList.remove('is-active');
          p.style.display = 'none';
        });

        const targetPanel = document.getElementById(targetId);
        if (targetPanel) {
          targetPanel.style.display = 'grid';
          setTimeout(() => targetPanel.classList.add('is-active'), 20);
        }
      });
    });
  }

  // 5. BioGen FAQ Accordion
  function initBiogenFaq() {
    const faqCards = document.querySelectorAll('.faq-card');
    if (!faqCards.length) return;

    faqCards.forEach((card) => {
      const header = card.querySelector('.faq-q');
      const answer = card.querySelector('.faq-a');
      const icon = card.querySelector('.faq-toggle-icon');
      if (!header || !answer) return;

      header.addEventListener('click', () => {
        const isOpen = card.classList.contains('is-open');

        faqCards.forEach((c) => {
          c.classList.remove('is-open');
          const ans = c.querySelector('.faq-a');
          const ic = c.querySelector('.faq-toggle-icon');
          if (ans) ans.style.display = 'none';
          if (ic) { ic.innerHTML = '+'; ic.style.color = 'var(--chrome-muted)'; }
        });

        if (!isOpen) {
          card.classList.add('is-open');
          answer.style.display = 'block';
          if (icon) { icon.innerHTML = '&times;'; icon.style.color = 'var(--crimson)'; }
        }
      });
    });
  }

  // 6. BioGen Cycling Logo (Navbar & Footer, interval ~0.55s)
  function initBiogenCyclingLogo() {
    const navA = document.getElementById('logoVariantA');
    const navB = document.getElementById('logoVariantB');
    const footA = document.getElementById('footerLogoVariantA');
    const footB = document.getElementById('footerLogoVariantB');
    if (!navA && !footA) return;

    let showA = true;
    setInterval(() => {
      showA = !showA;
      if (navA && navB) {
        navA.classList.toggle('is-active', showA);
        navB.classList.toggle('is-active', !showA);
      }
      if (footA && footB) {
        footA.classList.toggle('is-active', showA);
        footB.classList.toggle('is-active', !showA);
      }
    }, 550);
  }

  // 7. BioGen Vertical Science Tabs (Section H)
  function initBiogenVerticalTabs() {
    const vtabBtns = document.querySelectorAll('.biogen-vtab-btn');
    if (!vtabBtns.length) return;

    vtabBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        const targetId = btn.getAttribute('data-vtab');
        vtabBtns.forEach((b) => {
          b.classList.remove('is-active');
          b.setAttribute('aria-selected', 'false');
        });
        btn.classList.add('is-active');
        btn.setAttribute('aria-selected', 'true');

        const panels = document.querySelectorAll('.biogen-vtab-panel');
        panels.forEach((p) => {
          p.classList.remove('is-active');
          p.style.display = 'none';
        });

        const targetPanel = document.getElementById(targetId);
        if (targetPanel) {
          targetPanel.style.display = 'grid';
          setTimeout(() => targetPanel.classList.add('is-active'), 20);
        }
      });
    });
  }

  // Initialize all BioGen functions
  function initAllBiogen() {
    initBiogenLiveClock();
    initBiogenCursor();
    initBiogenCounters();
    initBiogenTabs();
    initBiogenVerticalTabs();
    initBiogenCyclingLogo();
    initBiogenFaq();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAllBiogen);
  } else {
    initAllBiogen();
  }

})();
