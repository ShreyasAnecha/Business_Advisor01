{
  const root = document.documentElement;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');

  // ---------- the logo travels from the middle of the opening screen to the top left corner ----------
  const logo = document.querySelector('.logo');
  const picture = logo.querySelector('img');
  const slot = document.querySelector('.slot');
  const cue = document.querySelector('.cue');
  // Where the name sits inside the logo picture; the slogan below it is too small to read once docked.
  const NAME = { left: 0.04, top: 0.2, bottom: 0.385 };
  let from, to, shown, frame;

  const measure = () => {
    const width = logo.offsetWidth, height = logo.offsetHeight;
    const box = slot.getBoundingClientRect(), intro = document.querySelector('.intro').offsetHeight;
    const scale = box.width / (width * (1 - NAME.left));
    const middle = (NAME.top + 1 - NAME.bottom) / 2;
    from = { x: (root.clientWidth - width) / 2, y: (intro - height) / 2, scale: 1 };
    to = { x: box.left - width * NAME.left * scale, y: box.top + box.height / 2 - height * middle * scale, scale, travel: intro * 0.62 };
  };
  const target = () => Math.min(1, Math.max(0, scrollY / to.travel));
  const place = (p) => {
    const e = p * p * (3 - 2 * p); // starts and lands gently
    const mix = (key) => from[key] + (to[key] - from[key]) * e;
    logo.style.transform = `translate(${mix('x')}px, ${mix('y')}px) scale(${mix('scale')})`;
    const trim = Math.max(0, (e - 0.55) / 0.45);
    logo.style.clipPath = trim ? `inset(${NAME.top * trim * 100}% 0 ${NAME.bottom * trim * 100}% 0)` : '';
    cue.style.translate = `0 ${p * 30}px`;
    cue.style.visibility = p > 0.5 ? 'hidden' : '';
    root.classList.toggle('docked', p > 0.96);
  };
  const step = () => {
    const goal = target(), gap = goal - shown;
    shown = calm.matches || Math.abs(gap) < 0.001 ? goal : shown + gap * 0.16;
    place(shown);
    frame = shown === goal ? 0 : requestAnimationFrame(step);
  };
  const move = () => { frame ||= requestAnimationFrame(step); };
  const settle = () => { measure(); shown = target(); place(shown); };
  settle();
  addEventListener('scroll', move, { passive: true });
  addEventListener('resize', settle);
  addEventListener('load', settle);

  // Clicking the logo plays the animation again; from further down the page it returns to the top first.
  let plays = 0;
  const replay = () => { picture.src = `/site/assets/logo.svg?play=${++plays}`; };
  logo.addEventListener('click', (event) => {
    event.preventDefault();
    const away = scrollY > 4;
    scrollTo({ top: 0, behavior: calm.matches ? 'auto' : 'smooth' });
    if (away && 'onscrollend' in window) addEventListener('scrollend', () => scrollY < 4 && replay(), { once: true });
    else replay();
  });

  // ---------- light and dark, same rule and same saved name as the web app ----------
  for (const button of document.querySelectorAll('[data-theme-button]')) {
    button.addEventListener('click', () => {
      const dark = root.classList.toggle('dark');
      try { localStorage.setItem('udyog-theme', dark ? 'dark' : 'light'); } catch { /* private browsing */ }
    });
  }

  // ---------- pointer glow on cards ----------
  document.addEventListener('pointermove', (event) => {
    const card = event.target.closest?.('.glow');
    if (!card || event.pointerType === 'touch') return;
    const box = card.getBoundingClientRect();
    card.style.setProperty('--x', `${event.clientX - box.left}px`);
    card.style.setProperty('--y', `${event.clientY - box.top}px`);
  });
}
