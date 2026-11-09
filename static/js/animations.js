/**
 * MediNova Clinical AI - Stillroom Editorial Animation & Interaction Engine
 * Implements Lenis smooth scroll, GSAP ScrollTrigger reveals, expanding panels,
 * word-by-word scroll reveals, sticky stepper, and dual-direction marquee.
 */

document.addEventListener('DOMContentLoaded', () => {
    initLenisScroll();
    initNavbarScroll();
    initPinnedHero();
    initScrollWordReveal();
    initExpandingPanels();
    initPlatformTour();
    initStickyStepper();
    initDualMarquee();
    initAccuracySelector();
    initAccordions();
    initCountUpStats();
});

/* 1. LENIS SMOOTH SCROLL */
function initLenisScroll() {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    if (typeof Lenis === 'undefined') return;

    try {
        const lenis = new Lenis({
            duration: 1.2,
            easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
            orientation: 'vertical',
            gestureOrientation: 'vertical',
            smoothWheel: true,
            wheelMultiplier: 1,
            touchMultiplier: 2,
            infinite: false
        });

        function raf(time) {
            lenis.raf(time);
            requestAnimationFrame(raf);
        }
        requestAnimationFrame(raf);
        window.lenis = lenis;

        // Sync with GSAP ScrollTrigger if present
        if (typeof ScrollTrigger !== 'undefined') {
            lenis.on('scroll', ScrollTrigger.update);
            gsap.ticker.add((time) => {
                lenis.raf(time * 1000);
            });
            gsap.ticker.lagSmoothing(0);
        }
    } catch (e) {
        console.warn('Lenis initialization deferred:', e);
    }
}

/* 2. NAVBAR SCROLL DYNAMICS */
function initNavbarScroll() {
    const nav = document.querySelector('.stillroom-navbar');
    if (!nav) return;

    window.addEventListener('scroll', () => {
        const scrollY = window.scrollY || window.pageYOffset;
        if (scrollY > 60) {
            nav.classList.add('is-scrolled');
        } else {
            nav.classList.remove('is-scrolled');
        }
    }, { passive: true });
}

/* 3. PINNED HERO TRANSITION (Smooth fade & glide matching Stillroom reference) */
function initPinnedHero() {
    const heroPin = document.querySelector('.stillroom-hero-pin');
    const centerWord = document.querySelector('.stillroom-hero-center-word');
    const heroBottom = document.querySelector('.stillroom-hero-bottom');
    if (!heroPin) return;

    if (typeof gsap !== 'undefined' && typeof ScrollTrigger !== 'undefined') {
        ScrollTrigger.create({
            trigger: heroPin,
            start: 'top top',
            end: '+=80%',
            pin: true,
            pinSpacing: false
        });

        if (centerWord && heroBottom) {
            gsap.to([centerWord, heroBottom], {
                opacity: 0,
                y: -45,
                ease: 'power2.out',
                scrollTrigger: {
                    trigger: heroPin,
                    start: 'top top',
                    end: '+=45%',
                    scrub: 0.6
                }
            });
        }
    }
}

/* 4. SCROLL-LINKED WORD REVEAL */
function initScrollWordReveal() {
    const target = document.querySelector('.scroll-reveal-text');
    if (!target) return;

    // Wrap words in spans if not already wrapped
    if (!target.dataset.wrapped) {
        const raw = target.innerHTML;
        // Split by whitespace but preserve tags like <span class="inline-thumbnail">
        const parts = raw.split(/(\s+|<[^>]+>)/);
        let wrapped = '';
        parts.forEach(p => {
            if (p.startsWith('<') || p.trim() === '') {
                wrapped += p;
            } else {
                wrapped += `<span class="reveal-word">${p}</span>`;
            }
        });
        target.innerHTML = wrapped;
        target.dataset.wrapped = "true";
    }

    const words = target.querySelectorAll('.reveal-word');
    if (words.length === 0) return;

    if (typeof gsap !== 'undefined' && typeof ScrollTrigger !== 'undefined') {
        gsap.to(words, {
            scrollTrigger: {
                trigger: target,
                start: 'top 75%',
                end: 'bottom 45%',
                scrub: 0.5
            },
            color: '#1C2317',
            stagger: 0.05,
            ease: 'none'
        });
    } else {
        // Fallback: make fully visible
        words.forEach(w => w.style.color = '#1C2317');
    }
}

/* 5. STILLROOM EXPANDING CARDS ACCORDION (INTERACTIVE HOVER & ACCESSIBILITY) */
function initExpandingPanels() {
    const container = document.querySelector('.expanding-panels-row');
    if (!container) return;

    const panels = container.querySelectorAll('.engine-panel');
    if (panels.length === 0) return;

    function activatePanel(panel) {
        if (panel.classList.contains('is-active')) return;
        panels.forEach(p => {
            p.classList.remove('is-active');
            p.setAttribute('aria-expanded', 'false');
        });
        panel.classList.add('is-active');
        panel.setAttribute('aria-expanded', 'true');
    }

    panels.forEach(panel => {
        // Immediate hover expansion matching Stillroom video reference
        panel.addEventListener('mouseenter', () => {
            activatePanel(panel);
        });

        // Focus & Keyboard accessibility
        panel.addEventListener('focusin', () => {
            activatePanel(panel);
        });
        panel.addEventListener('keydown', (e) => {
            if ((e.key === 'Enter' || e.key === ' ') && !e.target.closest('a')) {
                e.preventDefault();
                activatePanel(panel);
            }
        });

        // Click / touch toggle
        panel.addEventListener('click', (e) => {
            if (panel.classList.contains('is-active') && e.target.closest('a')) {
                return; // Let the link navigate
            }
            activatePanel(panel);
        });
    });
}

/* 6. PLATFORM TOUR: TABS & AUTO-ADVANCE */
function initPlatformTour() {
    const tour = document.querySelector('.platform-tour-container');
    if (!tour) return;

    const tabs = tour.querySelectorAll('.tour-tab');
    const imageElement = tour.querySelector('.tour-main-img');
    const titleElement = tour.querySelector('.tour-content-title');
    const descElement = tour.querySelector('.tour-content-desc');
    const metaElement = tour.querySelector('.tour-content-meta');
    let currentIndex = 0;
    let autoTimer = null;
    let isHovered = false;

    const tourData = [
        {
            title: "Smart Medical Lab Report Scanner",
            desc: "Extracts biomarkers from complex pathology sheets with multi-disease detection and reference intervals.",
            meta: "Stage 1/2 Extraction • 98.4% Confidence",
            img: "/static/images/hero_clinical_imaging.jpg"
        },
        {
            title: "Specialist Hospital Care Directory",
            desc: "Direct geocoded referral to verified medical centers matched to the patient's exact diagnostic profile.",
            meta: "Haversine Proximity • Verified Centers",
            img: "/static/images/hero_medical_consult.jpg"
        },
        {
            title: "Transactional Appointment Tracking",
            desc: "Zero-conflict calendar booking with timezone support and downloadable .ics calendar invitations.",
            meta: "Conflict Prevention • .ics Export",
            img: "/static/images/hero_clinician_portrait.jpg"
        },
        {
            title: "30-Minute Ephemeral Upload Quarantine",
            desc: "Uploaded scans and records undergo automated 30-minute TTL pruning. Cryptographic SHA-256 seals verify tamper detection.",
            meta: "30-Min TTL Purge • SHA-256 Checksums",
            img: "/static/images/hero_cinematic_medical.jpg"
        }
    ];

    function selectTab(index) {
        currentIndex = index;
        tabs.forEach((tab, i) => {
            tab.classList.toggle('is-active', i === index);
            const bar = tab.querySelector('.tab-progress-bar');
            if (bar) bar.style.width = i === index ? '100%' : '0%';
        });

        const d = tourData[index];
        if (d) {
            if (titleElement) titleElement.textContent = d.title;
            if (descElement) descElement.textContent = d.desc;
            if (metaElement) metaElement.textContent = d.meta;
            if (imageElement) {
                imageElement.style.opacity = '0.4';
                setTimeout(() => {
                    imageElement.src = d.img;
                    imageElement.style.opacity = '1';
                }, 200);
            }
        }
    }

    tabs.forEach((tab, i) => {
        tab.addEventListener('click', () => {
            selectTab(i);
        });
    });

    tour.addEventListener('mouseenter', () => { isHovered = true; });
    tour.addEventListener('mouseleave', () => { isHovered = false; });

    // Auto-advance loop every 6 seconds
    autoTimer = setInterval(() => {
        if (!isHovered) {
            let nextIndex = (currentIndex + 1) % tabs.length;
            selectTab(nextIndex);
        }
    }, 6000);
}

/* 7. STICKY STEPPER */
function initStickyStepper() {
    const stepper = document.querySelector('.sticky-stepper-container');
    if (!stepper) return;

    const steps = stepper.querySelectorAll('.stepper-step');
    const img = stepper.querySelector('.stepper-img');
    const lineFill = stepper.querySelector('.stepper-line-fill');

    const stepImages = [
        "/static/images/hero_clinician_portrait.jpg",
        "/static/images/hero_clinical_imaging.jpg",
        "/static/images/hero_medical_consult.jpg"
    ];

    steps.forEach((step, idx) => {
        step.addEventListener('click', () => {
            steps.forEach(s => s.classList.remove('is-active'));
            step.classList.add('is-active');

            if (lineFill) {
                const pct = (idx / (steps.length - 1)) * 100;
                lineFill.style.height = `${pct}%`;
            }

            if (img && stepImages[idx]) {
                img.style.opacity = '0.3';
                setTimeout(() => {
                    img.src = stepImages[idx];
                    img.style.opacity = '1';
                }, 200);
            }
        });
    });
}

/* 8. DUAL-DIRECTION MARQUEE */
function initDualMarquee() {
    const tracks = document.querySelectorAll('.stillroom-marquee-track');
    tracks.forEach(track => {
        // Duplicate cards for seamless loop if needed
        const clone = track.cloneNode(true);
        track.parentNode.appendChild(clone);
    });
}

/* 9. ACCURACY SELECTOR CARD (Pricing Pattern) */
function initAccuracySelector() {
    const card = document.querySelector('.accuracy-selector-card');
    if (!card) return;

    const pills = card.querySelectorAll('.selector-pill');
    const valueNum = card.querySelector('.accuracy-big-num');
    const note = card.querySelector('.accuracy-note');

    const dataMap = {
        "metabolic": { val: "Calibrated", note: "Gradient boosted ensemble calibrated on Pima diagnostic metrics." },
        "cardiology": { val: "Validated", note: "Random Forest classifier evaluated across resting and exercise ECG biomarkers." },
        "imaging": { val: "Verified", note: "Deep Convolutional Neural Network with 50x50 and 150x150 spatial receptive fields." }
    };

    pills.forEach(pill => {
        pill.addEventListener('click', () => {
            pills.forEach(p => p.classList.remove('is-active'));
            pill.classList.add('is-active');
            const key = pill.dataset.key;
            const d = dataMap[key];
            if (d && valueNum) {
                valueNum.textContent = d.val;
                if (note) note.textContent = d.note;
            }
        });
    });
}

/* 10. ACCORDIONS */
function initAccordions() {
    const items = document.querySelectorAll('.stillroom-accordion-item');
    items.forEach(item => {
        const header = item.querySelector('.accordion-trigger');
        if (!header) return;

        header.addEventListener('click', () => {
            const isOpen = item.classList.contains('is-open');
            // Close other sibling items in same group
            const parent = item.closest('.stillroom-accordion-group');
            if (parent) {
                parent.querySelectorAll('.stillroom-accordion-item').forEach(i => i.classList.remove('is-open'));
            }
            if (!isOpen) {
                item.classList.add('is-open');
            }
        });
    });
}

/* 11. COUNT-UP STATS */
function initCountUpStats() {
    const stats = document.querySelectorAll('.stat-countup');
    if (stats.length === 0) return;

    const observer = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const el = entry.target;
                const targetVal = parseFloat(el.dataset.target || 0);
                const prefix = el.dataset.prefix || '';
                const suffix = el.dataset.suffix || '';
                const duration = 1200;
                const startTime = performance.now();

                function update(now) {
                    const elapsed = now - startTime;
                    const progress = Math.min(elapsed / duration, 1);
                    const current = Math.floor(progress * targetVal);
                    el.textContent = `${prefix}${current}${suffix}`;
                    if (progress < 1) requestAnimationFrame(update);
                    else el.textContent = `${prefix}${targetVal}${suffix}`;
                }
                requestAnimationFrame(update);
                observer.unobserve(el);
            }
        });
    }, { threshold: 0.3 });

    stats.forEach(s => observer.observe(s));
}
