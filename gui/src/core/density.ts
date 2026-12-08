// density.ts — the display style of the interface: standard, or compact as in desktop engineering software.
//
// Compact draws the same interface in the same font with 14 px type, controls 24 px high, tree
// rows 20 px high and a rail of icons without labels. It is a setting of the browser (sim_prefs), with its own font
// size, so switching back finds the standard style as it was.

import { createContext, useContext } from 'react';

export type Density = 'standard' | 'compact';

export const DENSITIES: Density[] = ['standard', 'compact'];

export const DensityContext = createContext<Density>('standard');

export const useDensity = (): Density => useContext(DensityContext);

// the font size a style starts with before the user changes it
export const DEFAULT_FONT_SIZE: Record<Density, number> = { standard: 16, compact: 14 };

// the font of the interface, the same in both styles: compact changes sizes and spacing, never the typeface
export const FONT_FAMILY = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans SC", sans-serif';
