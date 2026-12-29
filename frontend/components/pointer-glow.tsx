'use client';

import { useEffect } from 'react';

/** Adds a pointer-following blue spotlight to elements marked for the shared glow effect. */
export function PointerGlow() {
  useEffect(() => {
    let active: HTMLElement | null = null;

    const onMove = (event: PointerEvent) => {
      if (event.pointerType === 'touch') return;
      const target = event.target instanceof Element
        ? event.target.closest<HTMLElement>('.theme-hover-card, .theme-hover-button')
        : null;
      if (active && active !== target) active.removeAttribute('data-glow-active');
      active = target;
      if (!active) return;
      const bounds = active.getBoundingClientRect();
      active.style.setProperty('--pointer-x', `${event.clientX - bounds.left}px`);
      active.style.setProperty('--pointer-y', `${event.clientY - bounds.top}px`);
      active.setAttribute('data-glow-active', '');
    };

    const onLeave = (event: PointerEvent) => {
      if (!active) return;
      const related = event.relatedTarget instanceof Element
        ? event.relatedTarget.closest('.theme-hover-card, .theme-hover-button')
        : null;
      if (related !== active) {
        active.removeAttribute('data-glow-active');
        active = null;
      }
    };

    document.addEventListener('pointermove', onMove);
    document.addEventListener('pointerout', onLeave);
    return () => {
      document.removeEventListener('pointermove', onMove);
      document.removeEventListener('pointerout', onLeave);
    };
  }, []);

  return null;
}
