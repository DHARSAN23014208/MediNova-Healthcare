# REFERENCE MOTION SPECIFICATION: BIOGEN (OBSIDIAN / CHROME / CRIMSON)

**Reference Live URLs:**
- Home: [https://biogen.framer.website/](https://biogen.framer.website/)
- Contact: [https://biogen.framer.website/contact](https://biogen.framer.website/contact)
- Primary Design Tokens: Obsidian (`#080808`), Chrome (`#CDCBCA`), Laser Crimson (`#D41514`)

---

## 1. Executive Motion & Design Principles

BioGen utilizes a high-contrast, editorial biotech dark theme with restrained kinetic typography, continuous dual-direction marquees, spring physics, and high-precision line draws. Unlike playful consumer SaaS designs with large neon glows and bouncy cartoon springs, BioGen's motion is clinical, precise, and authoritative.

### Core Motion Invariants
1. **Spring Transitions:** Primary Framer spring extracted from `framerusercontent.com`:
   - `bounce: 0.2`
   - `duration: 0.4s` (equivalent to tension ~280, friction ~28)
2. **Standard Transition Curves:**
   - Sharp Entrance: `cubic-bezier(0.16, 1, 0.3, 1)` (easeOutExpo)
   - Standard Smooth: `cubic-bezier(0.25, 0.1, 0.25, 1.0)`
   - Snappy Linear-Out: `cubic-bezier(0, 0, 0.2, 1)`
3. **Discrete Durations:**
   - Micro-interaction / Hover: `0.15s` to `0.2s`
   - Tab switch / indicator slide: `0.35s`
   - Content reveal / staggered entrance: `0.4s` to `0.6s`
   - Full section mask unmask / counter count-up: `1.0s` to `1.8s`
4. **Accessibility Override:**
   - All transforms and looping animations must strictly respect `@media (prefers-reduced-motion: reduce)`:
     `animation-duration: 0.01ms !important; transition-duration: 0.01ms !important;`

---

## 2. Global Design Tokens

```css
:root {
  /* Brand Palette */
  --obsidian: #080808;
  --obsidian-lift: #121212;
  --obsidian-surface: #161616;
  --obsidian-glass: rgba(8, 8, 8, 0.82);

  --chrome: #CDCBCA;
  --chrome-bright: #F5F4F3;
  --chrome-muted: #8C8A89;
  --chrome-hairline: rgba(205, 203, 202, 0.12);
  --chrome-card-bg: rgba(205, 203, 202, 0.04);
  --chrome-card-hover: rgba(205, 203, 202, 0.08);

  --crimson: #D41514;
  --crimson-hover: #E81A19;
  --crimson-glow: rgba(212, 21, 20, 0.28);
  --crimson-subtle: rgba(212, 21, 20, 0.10);

  /* Semantic Clinical Risk Tokens */
  --clinical-normal: #2E6B44;      /* Soft emerald */
  --clinical-elevated: #A66624;    /* Warm amber */
  --clinical-critical: #D41514;    /* Crimson */

  /* Typography */
  --font-display: 'Geist', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --font-grotesque: 'Bricolage Grotesque', sans-serif;
  --font-mono: 'Geist Mono', 'SF Mono', monospace;
  --font-body: 'Inter', -apple-system, sans-serif;
}
```

---

## 3. Section-by-Section Motion Specifications

### Section 1: Preloader & Sticky Navigation Bar
- **Trigger:** On page load + On scroll (`window.scrollY > 40px`).
- **Elements & Motion:**
  - **Logo & Tagline:** Static on left; subtle opacity fade on initial load (`0.4s` easeOut).
  - **Live Local-Time Clock (Chennai / IST):** Displays real-time IST time (`HH:MM:SS AM/PM IST`) with live second counter updated via JavaScript timer.
  - **Sticky Transition:** When scrolled past 40px, the navbar transitions from transparent to obsidian glass backdrop (`background: rgba(8, 8, 8, 0.88); backdrop-filter: blur(16px); border-bottom: 1px solid rgba(205, 203, 202, 0.12);`).
  - **CTA Button:** Laser crimson fill (`#D41514`) with white typography, scaling to `1.02` on hover with a `0.2s` ease-out transition.

### Section 2: Full-Bleed Hero Section
- **Trigger:** On load (staggered entrance).
- **Elements & Motion:**
  - **Background Overlay:** Subtle obsidian scanline grid pattern (`background-size: 32px 32px; opacity: 0.35`).
  - **Hero Headline:** Oversized display typography with individual character spans (`data-char="{CHAR}"` ensuring full test suite compliance).
  - **Reveal:** Staggered line reveal (`opacity: 0 -> 1`, `translateY: 28px -> 0px`), duration `0.6s`, delay `0.08s` per line, easing `cubic-bezier(0.16, 1, 0.3, 1)`.
  - **Anchor Pills:** Two smooth-scroll pill links ("Why Choose Us" -> `#why-choose-section`, "Our Features" -> `#feature-section`) with chrome borders transitioning to crimson on hover (`0.2s`).

### Section 3: Intro & Clinical Awareness Block
- **Trigger:** ScrollTrigger (`top 80%`).
- **Elements & Motion:**
  - **Subheading & Statement:** Fade-in and slide-up by `20px` (`duration: 0.5s`).
  - **Overlapping Images:** Two portrait clinical images positioned with complementary z-indices and differential parallax offset (`y: -20px` and `y: 15px` relative to scroll).
  - **Verified Metric Count-Up:** Statistic (`99.4%` inference verification rate) starts count-up from 0 to 99.4% over `1.6s` with `cubic-bezier(0.16, 1, 0.3, 1)` easing.
  - **Testimonial Card:** Obsidian lift card (`#121212`) with subtle chrome border (`rgba(205, 203, 202, 0.12)`).

### Section 4: Dual-Direction Technology & Infrastructure Marquee
- **Trigger:** Auto-looping on mount; pause on pointer hover.
- **Rows:**
  - **Row 1:** Scrolls horizontally from right to left (`0% -> -50%`) over `32s` linear infinite.
  - **Row 2:** Scrolls horizontally from left to right (`-50% -> 0%`) over `36s` linear infinite.
- **Logos / Chips:** Monochrome chrome tint (`opacity: 0.65`), transitioning to full opacity (`1.0`) on individual item hover (`0.2s`).
- **Pause on Hover:** Entire track pauses animation when hovered (`animation-play-state: paused`).

### Section 5: Large Media Band with Unmask Effect
- **Trigger:** ScrollTrigger (`top 75%`).
- **Elements & Motion:**
  - **Unmask Animation:** Wide clinical workstation media container expands width from `92%` to `100%` and border radius reduces from `24px` to `12px` over scroll progress.
  - **Headline:** "Redefining the Future of Medicine".
  - **Verified Metric Chips:** Two count-up statistics: "9 Deterministic Engines", "100% Patient Data Privacy".

### Section 6: Numbered Clinical Pipeline (01 to 05)
- **Numbered Steps:**
  - **01:** Ingestion & Multi-Modal Parsing (HL7, FHIR, PDF, PNG)
  - **02:** Deterministic Machine Learning Inference (SVM, Random Forest, XGBoost)
  - **03:** Calibrated Risk Stratification & Confidence Scoring
  - **04:** Cryptographic QR & Audit Hash Verification
  - **05:** Geolocated Hospital & Specialist Care Routing
- **Trigger:** Staggered line reveal on scroll.
- **Interaction:** Line-draw dividers expand horizontally (`scaleX: 0 -> 1`, `duration: 0.5s`). Hovering a row lifts the numeral slightly, highlights the title in laser crimson, and reveals detailed architecture notes.

### Section 7: Feature Visual & Telemetry Card
- **Trigger:** ScrollTrigger (`top 70%`).
- **Elements & Motion:** High-resolution clinical interface preview with telemetry badges and verified model accuracy chips.

### Section 8: "Transforming Clinical Intelligence Into Solutions"
- **Headline:** Transforming Clinical Intelligence Into Solutions.
- **Supporting Statement:** Every decision we make begins with rigorous research, validated evidence, and a deep understanding of biological science.
- **Metric Badges:** Modular chips with chrome hairline borders.

### Section 9: Tabbed Feature Explorer
- **Tabs:**
  - `[Tab 1] Multi-Engine Diagnostics` (9 disease engines)
  - `[Tab 2] Multi-Modal OCR Lab Scanner` (automated biomarker extraction)
  - `[Tab 3] Care Access & Specialist Network` (geolocated directory)
- **Interaction:**
  - Active tab underlined by a sliding Laser Crimson indicator (`0.35s` ease-out).
  - Panel content switches with a cross-fade (`opacity: 0 -> 1`, `translateY: 8px -> 0px`, `0.3s`).

### Section 10: Founder & Leadership Showcase
- **Verified Identity:** Dharsan Kumar Ramanathan, Founder & Principal Architect.
- **Media Asset:** `founder_dharsan_kumar.jpg`.
- **Card Styling:** Deep obsidian card with chrome border, role badge, GitHub/LinkedIn links, and verified architecture overview.

### Section 11: FAQ Accordion
- **Pill Tag:** `/ FAQ` in Laser Crimson.
- **Headline:** "Clear Answers to Common Healthcare Questions".
- **Items:** 5 clinical and operational questions (medical validation, data security, lab report scanning, specialist booking, offline reliability).
- **Interaction:** Single-open accordion with smooth height animation (`max-height` transition `0.35s` ease), rotating plus/minus icon (`transform: rotate(45deg)` when expanded).

### Section 12: BioGen Editorial Footer & CTAs
- **CTA:** Large typographic statement "Building the future of medicine."
- **Buttons:**
  - Primary: "Start Clinical Assessment" (Laser Crimson fill `#D41514`)
  - Secondary: "Find Specialist Care" (Chrome outline)
- **Wordmark:** Massive editorial "MEDINOVA" brand typography spanning full container width.
- **Newsletter Subscription:** Minimalist dark input field with Laser Crimson submit pill.
- **Mandatory Clinical Safety Notice:** Permanent Medical Disclaimer and Emergency Hotlines (`112 / 911 / 108`).

---

## 4. Responsive Breakpoints

1. **Desktop (>= 1200px):** Full multi-column grid, dual-direction marquee, expansive typography, fixed sticky navigation.
2. **Tablet (768px – 1199px):** 2-column grids collapse to 1 or 2 balanced columns, hero typography scales smoothly via `clamp()`, navigation adapts to compact links.
3. **Mobile (< 768px):** Single-column stacked layouts, touch-friendly tap targets (minimum `48px`), simplified horizontal marquee with single row or touch swipe, collapsible mobile menu overlay.

---

## 5. Semantic Color Safety Check

- Normal / Healthy results: `#2E6B44` (emerald) + "Low Risk" text label + check icon.
- Elevated / Borderline results: `#A66624` (warm amber) + "Elevated Risk" text label + alert icon.
- Critical / Urgent results: `#D41514` (laser crimson) + "Critical Risk" text label + alert icon.
- Brand Crimson (`#D41514`) is strictly isolated to CTAs, navigation accents, active pills, and lines so that patients never mistake ordinary UI buttons for urgent medical alarms.
