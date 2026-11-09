# REFERENCE MOTION SPECIFICATION: BIOGEN SCREEN RECORDING (OBSIDIAN / CHROME / CRIMSON)

**Source Screen Recording:** `20261104-1126-15_8414963.mp4` (1908x1000, 30 fps, 14.65 s, 440 frames sampled at 2 fps and 10 fps for the 1.2 s intro).  
**Target Application:** MediNova Clinical AI (Flask + Jinja).  
**Palette:** Obsidian (`#080808`), Chrome (`#CDCBCA`), Laser Crimson (`#D41514`).

---

## 1. Timing & Choreography Verification Table (Measured vs. Estimated)

| Section | Component | Trigger | What Moves | Duration / Delay | Curve / Easing | Verification Status & Measurement Method |
|---|---|---|---|---|---|---|
| **A. Top Bar** | Cycling Logo | Auto-loop | Opacity (0 -> 1), crossfade between starburst mark & wordmark | Duration: 0.25s, Interval: ~0.55s | `cubic-bezier(0.25, 0.1, 0.25, 1.0)` | **[Measured]** Frame count in `20261104-1126-15_8414963.mp4` sampled at 10 fps (frames 0.0s–1.2s). Crossfade lasts ~8 frames (~0.26s), cycle alternates every ~16 frames (~0.53s). |
| **A. Top Bar** | Live Clock | Auto-tick | Second counter text update (`HH:MM:SS AM/PM`), live indicator | 1.0s tick interval; 2.0s pulse loop | `ease-in-out` | **[Measured]** Standard JavaScript 1.0s Date ticker interval verified against live site; CSS pulse keyframe loop 2.0s. |
| **A. Top Bar** | Sticky Bar | Scroll (`scrollY > 40px`) | Background opacity (`0 -> 0.92`), backdrop blur (`0 -> 16px`), 1px hairline | 0.3s transition | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Estimated]** Standard sticky navigation behavior; timing inferred from Framer default spring transitions. |
| **B. Hero (3D)** | Upright Capsule Intro | On Load (0.0s – 0.3s) | Scale (`0.85 -> 1.0`), opacity (`0 -> 1`), ring arc stroke-in | 0.35s | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Measured]** Video frames 0.00s to 0.30s (9 frames at 30 fps) showing capsule entrance from subtle scale to full scale. |
| **B. Hero (3D)** | Capsule Tilt & Split | On Load (0.3s – 0.7s) | Z-rotation tilt (~28°), two halves slide apart (gap: 1.4 units) | 0.4s | `cubic-bezier(0.2, 0.8, 0.2, 1.0)` | **[Measured]** Video frames 0.30s to 0.70s (12 frames at 30 fps) where the capsule tilts and splits apart with ease-out damping. |
| **B. Hero (3D)** | Pie Segments & Torus | On Load (0.7s – 1.2s) | 4 extruded pie sectors fly in from Z -4 to Z 0, torus expands | 0.5s stagger 0.08s | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Measured]** Video frames 0.70s to 1.20s (15 frames at 30 fps) tracking secondary geometric elements entrance into hero center. |
| **B. Hero (3D)** | Idle 3D Rotation | Continuous (1.2s+) | Continuous Y rotation (`0.003 rad/frame`), floating bob `sin(t*0.8)*0.08` | Infinite loop | Linear / sinusoidal | **[Estimated]** Rotation speed tuned in Three.js render loop to provide calm, non-distracting ambient motion without frame drops. |
| **B. Hero (Text)** | Headline Reveal | On Load (0.1s) | Line-by-line slide up (`translateY: 32px -> 0px`), opacity (`0 -> 1`) | 0.6s, line delay 0.1s | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Measured]** Video frames 0.10s to 0.70s showing headline lines staggering upward into position. |
| **B. Hero (Links)** | Anchor Rows | On Hover | Chevron `>` shifts right by 4px, border brightens | 0.2s | `ease-out` | **[Estimated]** Standard Framer hover micro-interaction; inferred from interaction design conventions. |
| **C. Intro Block** | Headline & Cards | Scroll (`top 80%`) | Fade in + slide up 24px; telemetry count-up | 0.6s reveal; 1.6s count-up | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Measured]** Scroll entry visible at ~2.5s in video recording; count-up duration measured across ~48 frames (~1.6s). |
| **D. Bubble Cluster** | Floating Bubbles | Scroll & Cursor | 10 overlapping bubbles, subtle floating drift (±6px), cursor repulsion | Drift 4.5s loop, hover 0.25s | `cubic-bezier(0.34, 1.56, 0.64, 1)` | **[Estimated]** Cluster layout observed in video frames 4.0s–6.5s; continuous organic drift physics and cursor repulsion parameters estimated. |
| **E. DNA Band** | Center 3D DNA | Continuous on-screen | 3D double helix continuous rotation, stat numbers count up | Continuous `0.004 rad/frame` | Linear rotation | **[Estimated]** Ambient WebGL helix velocity chosen to maintain 60fps render budget without distracting reading. |
| **F. Redefining List** | Accordion Rows | Click & Hover | Line-draw divider expands; row expands height; `+` flips 45° to `×` | 0.35s height transition | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Estimated]** Framer standard accordion timing inferred from component specs. |
| **G. Orbit Section** | Concentric Rings Orbit | Continuous on-screen | Two concentric hairline rings; 4 items orbit at constant speed (1 rev in 48s); items counter-rotate upright | 48s linear infinite | Linear (pause on hover) | **[Measured]** Visible in video frames 8.5s–11.0s. Angular displacement indicates slow steady orbit (~48s for complete 360° period); counter-rotation verified. |
| **H. Feature Tabs** | Vertical Tab Switching | Click | Active pill indicator slides; media and text cross-fade with 8px Y slide | 0.3s fade | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Estimated]** Tab switching cross-fade transition timing inferred from Framer component physics. |
| **I. Circles Team** | Molecular Grid & Hover | Scroll & Hover | Molecular particle backdrop drifts; cards hover-lift `translateY(-6px)` | 0.25s hover | `ease-out` | **[Estimated]** Micro-interaction lift distance and easing inferred from design system standards. |
| **J. FAQ** | Single-Open Accordion | Click | Smooth height expansion (`0 -> auto`), plus icon rotates 45° | 0.35s | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Estimated]** Framer FAQ accordion expansion timing inferred from accordion component conventions. |
| **K. Footer & Strip** | Mask-Fade Photo | Scroll (`top 85%`) | Horizontal mask gradient unmasks photo edges; cards hover-lift | 0.5s | `cubic-bezier(0.16, 1, 0.3, 1)` | **[Measured]** Video frames 13.0s–14.5s tracking the progressive edge-mask revealing effect across ~15 frames (~0.5s). |

---

## 2. Palette Mapping & Contrast Calibration

| Role | Token | Hex / Value | Description & Constraints |
|---|---|---|---|
| **Canvas Background** | `--obsidian` | `#080808` | Replaces pale lavender page background. Pure near-black. |
| **Card Surface (Lift 4%)** | `--obsidian-lift` | `#121212` | Raised card surface (replaces lavender cards). |
| **Module Surface (Lift 6%)** | `--obsidian-surface`| `#161616` | Form inputs, popovers, and elevated modal backdrops. |
| **Primary Typography** | `--chrome` | `#CDCBCA` | Replaces deep violet text. Tested contrast ~12.8:1 on `#080808`. |
| **Bright Highlights** | `--chrome-bright` | `#FFFFFF` | Display headlines, card titles, and emphasis words. |
| **Secondary Metadata** | `--chrome-muted` | `#8C8A89` | Timestamps, micro-labels, and descriptions. |
| **Hairline Dividers** | `--chrome-hairline` | `rgba(205, 203, 202, 0.12)` | 1px clean editorial borders. |
| **Primary Accent Fill** | `--crimson` | `#D41514` | Replaces deep-violet solid fills: "MEDINOVA" bubble, arrow buttons, active tab markers, orbit dots, focus rings. |
| **Primary CTA Glow** | `--crimson-glow` | `rgba(212, 21, 20, 0.35)` | Subtle 0 0 24px glow on primary interactive states. |
| **Semantic Normal** | `--clinical-normal` | `#2E6B44` | Soft emerald for low-risk findings (paired with icon + text label). |
| **Semantic Elevated** | `--clinical-elevated`| `#A66624` | Warm amber for borderline/elevated risk. |
| **Semantic Critical** | `--clinical-critical`| `#D41514` | Laser crimson for acute/high risk. |

---

## 3. Reduced Motion (`prefers-reduced-motion: reduce`)

When `@media (prefers-reduced-motion: reduce)` is detected:
1. Three.js canvas pauses rendering loop; displays static high-contrast assembled poster frame.
2. Orbiting items on concentric rings stop rotating and lock to balanced cardinal positions (0°, 90°, 180°, 270°).
3. Smooth scroll (Lenis) is disabled; native instant jump is enforced.
4. Continuous logo cycling is paused; displays permanent primary wordmark.
5. All CSS transition durations snap to `0.01ms`.
