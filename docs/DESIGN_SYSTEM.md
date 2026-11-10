# MEDINOVA CLINICAL OS — DESIGN SYSTEM SPECIFICATION

## 1. Vision & Core Philosophy

**MediNova Clinical OS** is a high-precision, AI-native clinical operating system and diagnostic workstation. It is engineered specifically for clinical decision support, providing rapid triage, diagnostic inference, report scanning, and encrypted verification without visual distraction or cognitive fatigue.

The visual language is grounded in:
1. **Clinical Darkness (Obsidian `#080808`):** Deep, distraction-free surfaces that reduce eye strain during extended clinical shifts and high-contrast diagnostic evaluations.
2. **Metallic Neutrality (Chrome `#CDCBCA`):** Legible, balanced typography and subtle borders that convey laboratory precision.
3. **Emergency Priority (Laser Crimson `#D41514`):** Deliberate accent coloring reserved for critical highlights, active focal states, key action buttons, and elevated clinical alerts.

---

## 2. Color Palette & Token System

All color tokens are organized under CSS `@layer tokens` in `static/css/tokens.css`.

### 2.1 Core Palette (Immersive Clinical Intelligence)

| Token | Hex / Value | Semantic Role |
|---|---|---|
| `--obsidian` | `#080B10` | Primary clinical canvas background |
| `--deep-charcoal` | `#11151D` | Elevated surfaces and panels |
| `--glass-surface` | `#191F2A` | Translucent glass panels (`rgba(25, 31, 42, 0.72)`) |
| `--electric-blue` | `#164CFF` | Primary interface accent, interactive controls, active pills |
| `--electric-blue-subtle` | `rgba(22, 76, 255, 0.15)` | Active glow, hover tints, selection rings |
| `--laser-crimson` | `#D41514` | Medical highlights, anatomical visualization, alerts |
| `--laser-crimson-subtle` | `rgba(212, 21, 20, 0.15)` | Anatomical glow, focal risk pulses |
| `--chrome-silver` | `#CDCBCA` | Typography, borders, icons, secondary labels |
| `--muted-silver` | `#9299A7` | Helper text, secondary units, inactive states |
| `--soft-white` | `#F4F5F7` | Headlines, primary data values, key metrics |

### 2.2 Semantic Clinical Status Tokens (WCAG 2.2 AA)

To prevent misinterpretation, clinical severity badges MUST NEVER rely on color alone. Each status pairs a semantic color with a dedicated icon and explicit text label.

| Status | Color | RGB Value | Icon | Required Text Label |
|---|---|---|---|---|
| **Low / Safe** | Emerald | `#10B981` (`--status-low`) | Shield Check / Checkmark | "Low Risk" / "Negative" / "Normal" |
| **Elevated / Moderate** | Amber | `#F59E0B` (`--status-moderate`) | Warning Triangle / Exclamation | "Moderate Risk" / "Observation Required" |
| **High / Critical** | Laser Crimson | `#D41514` (`--status-high`) | Siren / Alert Triangle | "High Risk" / "Critical Anomaly Detected" |
| **Neutral / Info** | Chrome Cyan | `#38BDF8` (`--status-info`) | Info Circle | "Informational" / "In Review" |

---

## 3. Typography Hierarchy

MediNova Clinical OS utilizes a responsive, fluid typographic scale based on system sans-serif stacks optimized for legibility in clinical environments.

```css
--font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
--font-mono: 'JetBrains Mono', 'Fira Code', 'SF Mono', Consolas, monospace;
```

### Typographic Scale

- **Display (Hero Headline):** `clamp(2.5rem, 6vw, 4.5rem)`, 800 weight, letter-spacing `-0.03em`.
- **H1 (Section Header):** `clamp(1.75rem, 3.5vw, 2.5rem)`, 700 weight, letter-spacing `-0.02em`.
- **H2 (Module Title / Card Header):** `1.5rem` (24px), 600 weight, letter-spacing `-0.01em`.
- **H3 (Subheader / Stat Label):** `1.125rem` (18px), 600 weight.
- **Body Regular:** `1rem` (16px), 400 weight, line-height 1.6.
- **Body Small / Captions:** `0.875rem` (14px), 400 weight, line-height 1.5.
- **Data & Telemetry (Monospace):** `0.8125rem` (13px), 500 weight, letter-spacing `0.02em`.

---

## 4. Layout Architecture & CSS `@layer`

Stylesheets are structured into cascading `@layer` tiers to guarantee strict precedence and eliminate specificity wars:

```css
@layer tokens, base, layout, components, utilities;
```

1. **`tokens.css` (`@layer tokens`):** CSS custom properties for color, spacing, radius, transitions, elevation.
2. **`base.css` (`@layer base`):** Reset, typography, body rules, focus-visible outlines.
3. **`layout.css` (`@layer layout`):** Shell, grid systems, responsive containers, page wrappers.
4. **`components.css` (`@layer components`):** Clinical cards, form controls, buttons, tables, badges, toast notifications.
5. **`navigation.css` (`@layer components`):** Pinned clinical top bar, Command Palette dialog, mobile bottom bar.
6. **`animations.css` (`@layer utilities`):** Performance-tuned transitions, scan beam animations, reduced motion fallbacks.
7. **`responsive.css` (`@layer utilities`):** Breakpoint overrides (1440px desktop, 768px tablet, 390px mobile).

---

## 5. Components & Design Patterns

### 5.1 Form Controls
- **Surface:** `var(--obsidian-surface)` (`#181818`) with `1px solid rgba(205, 203, 202, 0.15)`.
- **Text:** `var(--chrome-bright)` (`#FFFFFF`) with clear, high-contrast labels.
- **Focus State:** `border-color: var(--crimson); outline: none; box-shadow: 0 0 0 3px rgba(212, 21, 20, 0.25);`.
- **Error State:** `border-color: var(--crimson); background: rgba(212, 21, 20, 0.05);`.

### 5.2 Command Palette (`Ctrl+K / Cmd+K`)
- Native HTML `<dialog id="clinical-command-palette">`.
- Backdrop filter with `backdrop-filter: blur(8px); background: rgba(8, 8, 8, 0.85);`.
- Instant search across all 9 diagnostic modules, universal report workstation, hospitals directory, appointment booking, and emergency triage.
- Fully accessible keyboard navigation (`Up`, `Down`, `Enter`, `Escape`).

### 5.3 Live Chennai Time Clock
- Pinned to the top navigation bar (`#clinical-clock` / `#biogenClockText`).
- Synchronized to Indian Standard Time (IST / Asia/Kolkata).
- Features a subtle pulsating indicator (`--crimson`).

---

## 6. Accessibility & Motion Rules (WCAG 2.2 AA)

1. **Contrast Ratios:** All primary text and interactive elements meet or exceed 4.5:1 against Obsidian backgrounds. High-contrast labels achieve 7:1+.
2. **Focus Indicators:** Explicit, highly visible focus rings (`3px solid rgba(212, 21, 20, 0.35)`) are rendered on all interactive elements.
3. **`prefers-reduced-motion` Compliance:**
   - Any animation, transition, continuous pulse, or Three.js camera motion is automatically disabled when the user system preference is set to `prefers-reduced-motion: reduce`.
   - The 3D hero canvas renders a static fallback with 0 physics orbits or idle spin.
4. **Screen Reader Landmarks:**
   - Skip to main content link (`.clinical-skip-link`).
   - Semantic `<header>`, `<main>`, `<nav>`, `<aside>`, `<footer>`, and `<dialog>` tags.

---

## 7. Medical Disclaimer & Regulatory Boundaries

In accordance with clinical safety guidelines:
- Every page includes a persistent regulatory banner: *"MediNova is an AI Decision-Support System intended for clinical triage assistance. Outputs do not constitute autonomous medical diagnoses and must be reviewed by a licensed medical practitioner."*
- Unverified marketing statistics ("99.4%", "< 50ms", "100% Zero-Retention", and fabricated model accuracy percentages) are strictly forbidden and eliminated from the platform.

---

## 8. 3D Anatomical Engine & Floating Glass Architecture

### 8.1 Procedural 3D Anatomical Visualizer (`static/js/anatomy-3d.js`)
- Reusable WebGL Three.js procedural organ visualization system with ACESFilmic tone mapping.
- 4-point studio lighting: Electric Blue key (`#164CFF`), Laser Crimson fill (`#D41514`), Chrome rim (`#CDCBCA`), and internal glow.
- Pointer and touch drag rotation, wheel zoom, auto-rotation with smooth damping.
- `IntersectionObserver` auto-pauses WebGL render loops when out of view (conserving 512MB RAM budget on Render).
- `prefers-reduced-motion` renders high-precision static visual angles without rotational loops.

### 8.2 Organ Visual Mapping
1. **Heart (`/heart`):** Ventricles, aortic arch with 3 brachiocephalic branches, vena cava, pulmonary trunk, coronary arteries, cardiac double-pulse rhythm.
2. **Thyroid (`/thyroid`):** Translucent cartilage trachea cylinder with rings, right and left thyroid lobes, central isthmus, thyroid arteries.
3. **Liver (`/liver`):** Asymmetric hepatic wedge, right and left lobes, falciform ligament, inferior gallbladder, portal vein.
4. **Kidneys (`/kidney`):** Bilateral renal cortex, renal artery (Crimson), renal vein (Blue), descending ureters, adrenal gland caps.
5. **Pancreas / Diabetes (`/diabetes`):** C-loop duodenal curve, pancreatic duct of Wirsung, glowing endocrine Islets of Langerhans beta-cell clusters.
6. **Lungs / Pneumonia (`/pneumonia`):** Trachea and carina bifurcation, right 3 lobes, left 2 lobes with cardiac notch, focal Laser Crimson infiltrate highlight.
7. **Cellular / Breast Cancer (`/breast_cancer`):** Mammary lobular architecture, lactiferous ductal tree, microcalcification focal lesion, axillary lymph chain.
8. **Erythrocyte / Malaria (`/malaria`):** Biconcave red blood cell with central pallor indentation, intracellular Plasmodium ring trophozoite with chromatin dot.
9. **Arrhythmia (`/arrhythmia`):** 3D heart with animated 3D ECG ribbon orbit and cardiac conduction nodes (SA and AV nodes).
10. **Retinopathy (`/retinopathy`):** 3D eye globe with transparent cornea dome, iris, pupil, and optic nerve.

### 8.3 Live ECG Waveform Monitor (`static/js/ecg-widget.js`)
- Canvas-based real-time clinical ECG waveform renderer.
- Anatomically grounded P-wave, QRS-complex depolarization spike, and T-wave repolarization.
- Electric Blue waveform trajectory with leading glowing cursor and synchronized BPM readout.

### 8.4 Floating Glass Workspace Layout
- Desktop: 40% 3D anatomical visualization stage (`.clinical-anatomy-column` sticky) + 60% clinical form/information panel (`.clinical-form-column`).
- Mobile: 100% stacked responsive layout with zero horizontal overflow (`scrollWidth <= window.innerWidth`).
- Dashboard (`/dashboard`): Floating glass application container inspired by medical glassmorphism references, including left circular navigation rail, central interactive anatomical stage, right clinical telemetry & schedule cards, and bottom organ selector rail.
