# 0171 — A Compact Display Style

**Date**: 2026-12-08
**Status**: ✅ implemented

---

## Background

The interface draws its controls at the sizes of the component library: 14 to 16 px type, controls 32 px high, generous padding, and a view rail of 84 px with an icon and a two-line label on each button. Desktop engineering software draws the same kind of interface with the system font at about 12 to 13 px, controls about 22 px high, tree rows about 20 px high and icons of 16 px.

## Decision

**1. The display style is a setting.** The settings of the title bar offer Standard and Compact. Standard is the interface as it was and is the default. The choice is kept in the browser under `sim_prefs` as `density`.

**2. Compact** draws the same interface in the same font as Standard, with the compact algorithm of the component library, controls 24 px high, a line height of 1.4, corners of 3 px, tree rows 20 px high, tabs with less padding, a lower title bar, and a view rail of 36 px whose buttons are icons of 16 px with the label in the tip.

**3. Each style keeps its own font size.** Compact starts at 14 px and Standard at 16 px; the font size buttons change the size of the style in use, kept as `compactFontSize` and `fontSize`. Switching back finds the other style as it was. `lm_font_size`, which the game shares, holds the standard size only.

**4. Components read the style** from `DensityContext` (`gui/src/core/density.ts`); the root of the page carries `data-density`. Sizes written relative to the font size follow either style by themselves.

**5. A field that holds a fixed number of characters is as wide as those characters plus its padding.** The start and end dates are `calc(10ch + 22px)` wide, so they hold a date at every font size.

## Scope of impact

- New: `gui/src/core/density.ts`, `gui/e2e/specs/regression-density.spec.ts`.
- Changed: `App.tsx`, the theme, the settings and the title bar; `ViewRail.tsx`; the date fields of `SimControlBar.tsx`; the locales gain `settings.style`, `settings.style_standard`, `settings.style_compact`.
- Not changed: the views, the plugins, the backend.

## Result

- The typeface stays the same in both styles. Chinese is drawn in Noto Sans SC where it is installed, a variable font without hinting for small sizes, so below 14 px its strokes fall between pixels; 14 px is the smallest size at which it reads cleanly on a 96 dpi screen, and Compact starts there.

- In the compact style the same screen shows about half again as many rows of the model tree and a toolbar on one line.
- The unit tests, 33, and the end-to-end specs, 26, pass.
