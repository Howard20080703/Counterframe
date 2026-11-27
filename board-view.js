'use strict';

// The editor and OBS render the same view. Each caller owns its data source.
const CounterframeView = {
  mount(element, onTypeface, onTitleTypeface) {
    element.classList.add('counter-card');
    element.innerHTML = `
      <svg class="counter-people" viewBox="0 0 40 40" fill="currentColor" aria-hidden="true">
        <circle cx="16" cy="12" r="6.5"/><path d="M3 32v-3c0-6 6-10 13-10s13 4 13 10v3z"/>
        <circle cx="29" cy="14" r="4.5"/><path d="M29 21c5 0 9 3 9 7v3h-6v-2c0-3-1-6-3-8z"/>
      </svg>
      <span class="counter-type"><span class="counter-label">訂閱人數</span><output class="counter-digits"></output></span>`;
    const people = element.querySelector('svg'), image = new Image();
    image.className = 'counter-image';
    image.alt = '';
    image.hidden = true;
    people.after(image);
    image.onload = () => { image.hidden = !image.hasAttribute('src'); };
    image.onerror = () => { image.hidden = true; };
    const digits = element.querySelector('output'), title = element.querySelector('.counter-label');
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    const format = new Intl.NumberFormat('en-US');
    let value = null, settle = 0, motion = 'roll', duration = 450;
    function bindTypeface(target, notify) {
      let fontKey, activeFace, timer, activeWeight, appliedFamily, appliedStatus;
      return function setTypeface(name, weight, face, caption = null) {
        const variable = face?.weightMax > face?.weightMin;
        const effective = face?.effectiveWeight ?? (variable ? Math.max(face.weightMin, Math.min(face.weightMax, weight)) : face?.weight ?? weight);
        const key = JSON.stringify([name, face?.postscript, face?.full, face?.url, face?.weightMin, face?.weightMax, face?.italic, face?.axisValues, caption]);
        const quote = text => '"' + text.replace(/["\\]/g, '\\$&') + '"';
        const apply = (family, status) => {
          appliedFamily = family;
          appliedStatus = status;
          target.style.fontFamily = family;
          target.style.fontWeight = activeWeight;
          target.style.fontStyle = face?.italic ? 'italic' : 'normal';
          target.style.fontSynthesis = face ? 'none' : '';
          const axes = Object.entries(face?.axisValues || {}).filter(([tag, value]) =>
            (!variable || tag !== 'wght') && /^[A-Za-z0-9 ]{4}$/.test(tag) && Number.isFinite(value));
          target.style.fontVariationSettings = axes.map(([tag, value]) => quote(tag) + ' ' + value).join(', ') || 'normal';
          notify?.({family, weight:activeWeight, face, status, axes:target.style.fontVariationSettings});
        };
        if (key === fontKey) {
          if (activeWeight !== effective) {
            activeWeight = effective;
            apply(appliedFamily, appliedStatus);
          }
          return;
        }
        fontKey = key;
        activeWeight = effective;
        clearTimeout(timer);
        if (activeFace) document.fonts.delete(activeFace);
        activeFace = null;
        const families = [...new Set([face?.family, name].filter(Boolean))].map(quote);
        const fallback = [...families, 'system-ui', 'sans-serif'].join(', ');
        const names = [face?.postscript, face?.full, ...(face?.aliases || [])].filter(Boolean);
        if (!names.length) { apply(fallback, 'default'); return; }
        const sources = [...new Set(names)].map(value => 'local(' + quote(value) + ')');
        const url = face.url && new URL(face.url, location.href);
        if (url && url.origin === location.origin) {
          if (caption !== null) url.searchParams.set('title', caption);
          const file = 'url(' + quote(url.href) + ')';
          if (variable) sources.unshift(file);
          else sources.push(file);
        }
        // A face name can differ from its CSS family, especially in font collections.
        const alias = 'Counterframe ' + element.id + (caption === null ? ' digits ' : ' title ') + (face.postscript || face.full);
        apply(fallback, 'loading');
        const load = () => {
          try {
            const loaded = new FontFace(alias, sources.join(', '), {
              weight: variable ? face.weightMin + ' ' + face.weightMax : String(face.weight || 400),
              style: face.italic ? 'italic' : 'normal'
            });
            activeFace = loaded;
            loaded.load().then(() => {
              if (activeFace !== loaded) return;
              document.fonts.add(loaded);
              apply(quote(alias) + ', ' + fallback, 'ready');
            }, () => { if (activeFace === loaded) apply(fallback, 'unavailable'); });
          } catch { apply(fallback, 'unavailable'); }
        };
        if (caption !== null) timer = setTimeout(load, 180);
        else load();
      };
    }
    const setDigitsTypeface = bindTypeface(element, onTypeface);
    const setTitleTypeface = bindTypeface(title, onTitleTypeface);

    function alignGradient() {
      if (digits.dataset.fill !== 'gradient' || !digits.offsetWidth) return;
      // All faces sample the same gradient across the complete number, including commas.
      digits.style.setProperty('--run-width', digits.offsetWidth + 'px');
      for (const slot of digits.children) slot.style.setProperty('--ink-x', -slot.offsetLeft + 'px');
    }
    new ResizeObserver(alignGradient).observe(digits);
    function render(before, after) {
      clearTimeout(settle);
      const animate = before !== null;
      const to = format.format(after), from = animate ? format.format(before) : '';
      const columns = Math.max(to.length, from.length);
      const oldText = from.padStart(columns), newText = to.padStart(columns);
      const row = document.createDocumentFragment();
      digits.dataset.direction = animate && after < before ? 'down' : 'up';
      digits.dataset.motion = motion;
      for (let i = 0; i < columns; i++) {
        const slot = document.createElement('span');
        slot.className = 'count-slot';
        slot.setAttribute('aria-hidden', 'true');
        const changed = animate && oldText[i] !== newText[i];
        if (changed) {
          const old = document.createElement('span');
          old.className = 'count-face leaving';
          old.textContent = oldText[i].trim();
          slot.append(old);
          // The units column leads when a carry or borrow changes several places.
          slot.style.setProperty('--delay', Math.min(60, (columns - i - 1) * 14) + 'ms');
        }
        const face = document.createElement('span');
        face.className = changed ? 'count-face arriving' : 'count-face';
        face.textContent = newText[i].trim();
        slot.append(face);
        row.append(slot);
      }
      digits.replaceChildren(row);
      digits.setAttribute('aria-label', to + (element.dataset.metric === 'followers' ? ' 人追蹤' : ' 人訂閱'));
      alignGradient();
      if (animate) settle = setTimeout(() => render(null, after), duration + 70);
    }
    function clear() {
      clearTimeout(settle);
      value = null;
      digits.replaceChildren();
      digits.removeAttribute('aria-label');
    }
    function showCount(number) {
      if (value === number) return;
      const before = value;
      value = number;
      render(motion === 'none' || reduced.matches || document.hidden ? null : before, number);
    }
    function paint(style, fontFace, titleFontFace) {
      const layout = ['float','plate','classic'].includes(style.template) ? style.template : 'classic';
      const newMotion = style.motion || 'roll', newDuration = style.duration || 450;
      const motionChanged = newMotion !== motion || newDuration !== duration;
      motion = newMotion;
      duration = newDuration;
      element.dataset.layout = layout;
      const weight = style.weight || 700;
      setDigitsTypeface(style.font, weight, fontFace);
      const caption = style.titleText ?? '訂閱人數';
      const mode = style.titleMode || 'auto';
      title.hidden = !caption.trim() || mode === 'hide' || (mode === 'auto' && layout !== 'plate');
      if (title.textContent !== caption) title.textContent = caption;
      title.style.fontSize = Math.max(10, Math.min(100, style.titleScale || 21)) + '%';
      setTitleTypeface(title.hidden ? '' : style.titleFont || style.font, weight,
        title.hidden ? null : titleFontFace || (!style.titleFont ? fontFace : null), title.hidden ? null : caption);
      element.style.color = style.ink || '';
      element.style.opacity = (style.opacity ?? 100) / 100;
      const strength = (style.shadowStrength ?? (layout === 'float' ? 100 : 0)) / 100;
      const shadowColor = `rgba(23,41,46,${strength})`;
      element.style.setProperty('--digit-shadow', strength === 0 ? 'none' :
        `drop-shadow(0 1px 1.5px ${shadowColor}) drop-shadow(0 0 1px ${shadowColor})`);
      const alpha = Math.round((style.paperOpacity ?? 100) * 255 / 100).toString(16).padStart(2, '0');
      const paper = (style.paper || '#008000') + alpha;
      const gradient = layout !== 'float' && style.paperFill === 'gradient';
      element.style.backgroundColor = layout === 'float' || gradient ? 'transparent' : paper;
      element.style.backgroundImage = gradient
        ? `linear-gradient(${style.paperAngle ?? 90}deg, ${paper}, ${style.paperEnd || '#193c56'}${alpha})` : '';
      element.style.borderColor = style.borderColor || '';
      element.style.borderWidth = (style.border ?? 20) + 'px';
      element.style.fontSize = (style.height ?? 72) + 'px';
      digits.dataset.fill = style.inkFill || 'solid';
      digits.style.setProperty('--ink-gradient', `linear-gradient(${style.inkAngle ?? 90}deg, ${style.ink || '#fff'}, ${style.inkEnd || '#80e8c5'})`);
      digits.style.setProperty('--stroke', (style.outline || 0) + 'px');
      digits.style.setProperty('--stroke-color', style.outlineColor || '#183833');
      digits.style.setProperty('--duration', duration + 'ms');
      people.toggleAttribute('hidden', style.icon !== 'people');
      const source = /^data:image\/(png|jpeg|webp);base64,/.test(style.icon) ? style.icon : null;
      if (source !== image.getAttribute('src')) {
        image.hidden = true;
        if (source) image.src = source;
        else image.removeAttribute('src');
      }
      if (motionChanged && value !== null) render(null, value);
      else alignGradient();
    }
    reduced.addEventListener('change', () => { if (reduced.matches && value !== null) render(null, value); });
    return { digits, paint, showCount, clear };
  }
};
