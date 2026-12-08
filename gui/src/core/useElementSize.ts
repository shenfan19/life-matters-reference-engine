// useElementSize.ts — the drawn size of an element, kept up to date.
//
// A canvas chart is drawn for one size. When the element changes size, because the window or a pane was resized,
// or because it was hidden and is shown again (a project tab in the background has a size of zero), the chart has
// to be drawn again. A chart puts the size this hook returns among the dependencies of its drawing effect.

import { useEffect, useState, type RefObject } from 'react';

export function useElementSize(ref: RefObject<HTMLElement | null>): { w: number; h: number } {
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(entries => {
      const r = entries[0]?.contentRect;
      if (!r) return;
      const w = Math.round(r.width);
      const h = Math.round(r.height);
      setSize(prev => (prev.w === w && prev.h === h ? prev : { w, h }));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return size;
}
