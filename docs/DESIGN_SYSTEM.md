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

### 2.1 Core Palette

| Token | Hex / Value | Semantic Role |
|---|---|---|
| `--obsidian` | `#080808` | Primary clinical canvas background |
| `--obsidian-lift` | `#121212` | Elevated surface (cards, dialogs, drawers) |
| `--obsidian-surface` | `#181818` | Interactive cards, input backgrounds |
| `--obsidian-highlight` | `#222222` | Hovered items, table headers, elevated wells |
| `--chrome` | `#CDCBCA` | Primary body typography, high-contrast labels |
| `--chrome-bright` | `#FFFFFF` | Headlines, primary metrics, active states |
| `--chrome-dim` | `rgba(205, 203, 202, 0.7)` | Secondary metadata, helper text, units |
| `--chrome-muted` | `rgba(205, 203, 202, 0.4)` | Disabled text, subtle borders |
| `--crimson` | `#D41514` | Primary brand accent, primary buttons, focal points |
| `--crimson-glow` | `rgba(212, 21, 20, 0.25)` | Focus-visible rings, laser pulse effects |
| `--crimson-subtle` | `rgba(212, 21, 20, 0.12)` | Subtle alert backings, active nav badges |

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
