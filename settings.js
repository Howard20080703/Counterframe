(() => {
  const el = id => document.getElementById(id);
  const locale = CounterframeLocale;
  const local = location.protocol === 'http:' && location.hostname === '127.0.0.1';
  const instagram = new URLSearchParams(location.search).get('board') === 'instagram';
  el('instagramControls').hidden = !instagram;
  el('youtubeControls').hidden = instagram;
  if (instagram) {
    el('youtubeBoardLink').removeAttribute('aria-current');
    el('instagramBoardLink').setAttribute('aria-current', 'page');
    el('previewBoard').dataset.metric = el('motionBoard').dataset.metric = 'followers';
  }
  const form = el('styleForm'), preview = CounterframeView.mount(el('previewBoard'), showTypeface, showTitleTypeface);
  const boardURL = new URL(instagram ? '/board/instagram' : '/board', local ? location.origin : 'http://127.0.0.1:5091').href;
  const templates = {
    float: {ink:'#ffffff', paper:'#008000', borderColor:'#696969', border:0, shadowStrength:100},
    plate: {ink:'#ffffff', paper:'#23353a', borderColor:'#466069', border:1, shadowStrength:0},
    classic: {ink:'#ffffff', paper:'#008000', borderColor:'#696969', border:20, shadowStrength:0}
  };
  const colors = ['ink','paper','borderColor'];
  const styleColors = [...colors,'inkEnd','paperEnd','outlineColor'];
  const effectControls = ['opacity','paperOpacity','shadowStrength'];
  const styleNumbers = ['height','border','outline','inkAngle','paperAngle','duration','titleScale', ...effectControls];
  const styleChoices = ['inkFill','paperFill','motion','fitMode','titleMode','titleText'];
  const fontSelect = el('studioFont'), titleFont = el('titleFont');
  const weightSelect = el('weight'), axisWeight = el('axisWeight');
  const familyByName = new Map(), faceByName = new Map();
  let requestedWeight = 700, fontVariant = '';
  let fontListReady = false, savedTypeface = null, savedTitleTypeface = null, displayedTypeface, fontCatalog = [];
  let demoView, demoTimer;
  let customIcon = '', dirty = false, styleRevision = '', saving = false;
  let sourceNote = '';
  let latestShortcut, preferenceEpoch = 0, shortcutRevision = '', shortcutDirty = false, shortcutSaving = false;
  let iconLoad = 0, lookup = null, manualUpdated = null, studioPending = false;
  let sourceRevision = '', sourceRequest = 0, manualDraftRevision = '', studioError = '', studioNotice = '';
  let direct = null, directError = '', connecting = false, platform = '';
  let deskPrefs = {theme:'system', language:'system'}, interfaceRevision = '', interfaceSaving = false;
  const systemDark = matchMedia('(prefers-color-scheme: dark)');
  function say(id, text, state = '') {
    const node = el(id);
    locale.write(node, text);
    node.dataset.state = state;
  }
  function setting(name) { return form.elements.namedItem(name).value; }
  function updatePreviewNote() {
    say('previewNote', dirty && !el('previewBoard').hidden ? '正在預覽草稿，套用後會更新 OBS。' : sourceNote);
  }
  function readStyle() {
    const mode = el('iconMode').value;
    const style = {template:setting('template'), font:fontSelect.value, fontVariant, weight:requestedWeight, titleFont:titleFont.value,
      icon:mode === 'people' ? 'people' : mode === 'custom' ? customIcon : ''};
    for (const key of [...styleColors, ...styleChoices]) style[key] = el(key).value;
    for (const key of styleNumbers) {
      const input = el(key);
      style[key] = Number(input.value || input.defaultValue);
      if (input.disabled && input.type === 'number' &&
          (!Number.isInteger(style[key]) || style[key] < +input.min || style[key] > +input.max)) {
        style[key] = Number(input.defaultValue);
      }
    }
    return style;
  }
  el('replayMotion').onclick = () => {
    clearTimeout(demoTimer);
    el('motionStage').hidden = false;
    if (!demoView) demoView = CounterframeView.mount(el('motionBoard'));
    paintDraft();
    demoView.clear(); demoView.showCount(9999n);
    const hold = Math.max(100, Math.min(1200, readStyle().duration)) + 260;
    demoTimer = setTimeout(() => {
      demoView.showCount(10000n);
      demoTimer = setTimeout(() => demoView.showCount(9999n), hold);
    }, 250);
  };
  const fontKey = name => (name || '').normalize('NFC').toLowerCase();
  function fontFamily(name) {
    const key = fontKey(name), family = familyByName.get(key), direct = faceByName.get(key);
    if (family && direct && fontKey(family.family) !== key &&
        [direct.postscript, direct.full].some(value => value && fontKey(value) === key)) return null;
    return family;
  }
  function chooseFont(select, selected) {
    const key = fontKey(selected);
    const family = fontFamily(selected);
    if (family) selected = family.family;
    if (selected && !Array.from(select.options).some(option => option.value === selected)) {
      const face = faceByName.get(key);
      select.add(new Option((face ? face.label + ' · ' + selected : selected) + locale.text('（已儲存）'), selected));
    }
    select.value = selected;
  }
  function displayFonts(fonts) {
    fontCatalog = fonts;
    const selected = fontSelect.value, selectedTitle = titleFont.value;
    const collator = new Intl.Collator(locale.locale, {numeric:true});
    const entries = fonts.map(item => typeof item === 'string' ? {family:item, label:item, faces:[]} : item)
      .sort((a, b) => collator.compare(a.label || a.family, b.label || b.family));
    const chinese = document.createElement('optgroup'), other = document.createElement('optgroup');
    chinese.label = locale.text('支援「訂閱人數」的字體');
    other.label = locale.text('其他本機字體');
    fontSelect.replaceChildren(new Option(locale.text('系統預設字體'),''));
    titleFont.replaceChildren(new Option(locale.text('跟隨數字字體'),''));
    for (const entry of entries) {
      const {family, label, faces} = entry;
      familyByName.set(fontKey(family), entry);
      for (const alias of [label, ...(entry.aliases || [])].filter(Boolean)) {
        if (!familyByName.has(fontKey(alias))) familyByName.set(fontKey(alias), entry);
      }
      for (const face of faces) {
        const descriptor = {...face, family, label};
        for (const alias of face.aliases || []) {
          if (!faceByName.has(fontKey(alias))) faceByName.set(fontKey(alias), descriptor);
        }
        for (const name of [face.full, face.postscript].filter(Boolean)) faceByName.set(fontKey(name), descriptor);
      }
      let title = label && label !== family ? label + '（' + family + '）' : family;
      titleFont.add(new Option(title, family));
      if (faces.length && faces.every(face => face.digits === false)) title += ' · ' + locale.text('數字需補字');
      (faces.some(face => face.chinese) ? chinese : other).append(new Option(title, family));
    }
    for (const group of [chinese, other]) if (group.children.length) fontSelect.append(group);
    fontListReady = true;
    chooseFont(fontSelect, selected);
    chooseFont(titleFont, selectedTitle);
    displayWeights();
    paintDraft();
    if (displayedTypeface) showTypeface(displayedTypeface);
  }
  const faceName = face => face?.postscript || face?.full || '';
  const variableWeight = face => face?.weightMin > 0 && face.weightMax > face.weightMin;
  function effectiveWeight(face, weight) {
    return variableWeight(face) ? Math.max(face.weightMin, Math.min(face.weightMax, weight)) : face.weight || 400;
  }
  function selectedFace(name, weight, saved = savedTypeface, variant = '') {
    const key = fontKey(name), family = fontFamily(name);
    if (!family?.faces.length) {
      const face = faceByName.get(key) || (saved?.name === name ? saved.face : null);
      return face ? {...face, effectiveWeight:effectiveWeight(face, weight)} : null;
    }
    const pin = variant && family.faces.find(face => [face.postscript, face.full]
      .some(value => value && fontKey(value) === fontKey(variant)));
    function rank(face) {
      const w = effectiveWeight(face, weight);
      const group = 400 <= weight && weight <= w && w <= 500 ? 0 :
        (weight <= 500 && w <= weight || weight > 500 && w >= weight ? 1 : 2);
      return [Number(!!face.italic), group, Math.abs(w-weight), Math.abs(face.weight-weight),
        Number(variableWeight(face)), Object.keys(face.axisValues || {}).filter(tag => tag !== 'wght').length];
    }
    const face = pin || family.faces.reduce((best, next) => {
      const a = rank(best), b = rank(next);
      const difference = a.findIndex((value,index) => value !== b[index]);
      return difference >= 0 && b[difference] < a[difference] ? next : best;
    });
    return {...face, family:family.family, label:family.label, effectiveWeight:effectiveWeight(face, weight)};
  }
  function displayWeights() {
    const face = selectedFace(fontSelect.value, requestedWeight, savedTypeface, fontVariant);
    const choices = fontFamily(fontSelect.value)?.faces || (face ? [face] : []);
    const options = choices.map(item => {
      const name = item.styleName || item.full || locale.text(item.italic ? '斜體' : '正體');
      return {face:item, name, weight:item.weight, value:faceName(item)};
    });
    // Some systems expose a variable font as one face even when its fvar table
    // names several weights. Keep each style's named options next to static faces.
    const variantGroup = item => JSON.stringify([item.italic, item.weightMin, item.weightMax, item.axisValues]);
    for (const item of choices) {
      for (const named of item.namedWeights || []) {
        if (options.some(option => option.weight === named.weight && variantGroup(option.face) === variantGroup(item))) continue;
        options.push({face:item, name:named.name, weight:named.weight, value:faceName(item) + '#' + named.weight});
      }
    }
    options.sort((a,b) => a.weight-b.weight || Number(a.face.italic)-Number(b.face.italic));
    const labels = options.map(item => item.name + ' · ' + item.weight);
    weightSelect.replaceChildren(...options.map((item, i) => {
      const label = labels.indexOf(labels[i]) === labels.lastIndexOf(labels[i])
        ? labels[i] : labels[i] + ' (' + faceName(item.face) + ')';
      const option = new Option(label, item.value);
      option.dataset.face = faceName(item.face);
      option.dataset.weight = item.weight;
      return option;
    }));
    const named = options.find(option => faceName(option.face) === faceName(face) && option.weight === requestedWeight);
    weightSelect.value = named?.value || faceName(face);
    el('weightFaceField').hidden = weightSelect.disabled = !choices.length;
    const variable = variableWeight(face);
    el('weightAxisField').hidden = axisWeight.disabled = !!choices.length && !variable;
    axisWeight.min = variable ? face.weightMin : 1;
    axisWeight.max = variable ? face.weightMax : 1000;
    axisWeight.value = face ? effectiveWeight(face, requestedWeight) : requestedWeight;
    locale.write(el('weightAxisLabel'), variable ? '可變字重' : '字重');
    el('axisRange').textContent = variable ? ' (' + face.weightMin + '–' + face.weightMax + ')' : '';
    el('namedWeights').replaceChildren(...(face?.namedWeights || []).map(item => new Option(item.name, item.weight)));
  }
  function showTypeface(typeface) {
    displayedTypeface = typeface;
    const {family, weight, face, status, axes} = typeface;
    const sample = el('fontSample');
    sample.style.fontFamily = family;
    sample.style.fontWeight = weight;
    sample.style.fontStyle = face?.italic ? 'italic' : 'normal';
    sample.style.fontSynthesis = face ? 'none' : '';
    sample.style.fontVariationSettings = axes;
    let note = '';
    if (status === 'unavailable') note = '此字型在預覽中無法載入。請改選可顯示的字體，或確認其嵌入權限。';
    else if (fontListReady && fontSelect.value && !familyByName.has(fontKey(fontSelect.value)) && !face) {
      note = '本機字體清單中找不到已儲存的字體，可重新選取。';
    } else if (face) {
      const missing = [face.digits === false && '數字', face.chinese === false && '「訂閱人數」'].filter(Boolean);
      if (missing.length) note = '部分' + missing.join('與') + '字形會由備用字體補上。';
    }
    say('fontCoverage', note);
    fitPreview();
  }
  function showTitleTypeface({family, weight, face, status, axes}) {
    const input = el('titleText');
    input.style.fontFamily = family;
    input.style.fontWeight = weight;
    input.style.fontStyle = face?.italic ? 'italic' : 'normal';
    input.style.fontVariationSettings = axes;
    const failed = status === 'unavailable';
    el('titleFontStatus').hidden = !failed;
    say('titleFontStatus', failed ? '無法載入標題字體，已使用備用字體。' : '');
    fitPreview();
  }
  function fitPreview() {
    for (const card of [el('previewBoard'),el('motionBoard')]) {
      if (!card.offsetWidth || !card.offsetHeight) continue;
      const box = card.parentElement;
      const cap = card.id === 'previewBoard' && el('fitMode').value === 'contain' ? Infinity : 1;
      const scale = Math.min(cap, (box.clientWidth - 32) / card.offsetWidth, (box.clientHeight - 16) / card.offsetHeight);
      card.style.setProperty('--preview-scale', Math.max(0, scale));
    }
  }
  function paintDraft() {
    const style = readStyle();
    const hasPaper = style.template !== 'float';
    for (const key of effectControls) {
      const percent = style[key] + '%';
      el(key + 'Value').value = percent;
      el(key).setAttribute('aria-valuetext', percent);
    }
    const invalidTitle = [...style.titleText].length > 80 ||
      /[\p{C}\p{Zl}\p{Zp}]/u.test(style.titleText.replace(/[\u200c\u200d]/g, ''));
    el('titleText').setCustomValidity(invalidTitle ? locale.text('標題限 80 個字，請使用單行可見文字。') : '');
    el('transparentNote').hidden = hasPaper;
    const visible = {background:hasPaper, inkGradient:style.inkFill === 'gradient',
      paperGradient:hasPaper && style.paperFill === 'gradient'};
    for (const label of form.querySelectorAll('[data-for]')) {
      label.hidden = !visible[label.dataset.for];
      label.querySelector('input,select').disabled = label.hidden;
    }
    el('duration').disabled = style.motion === 'none';
    el('titleHiddenNote').hidden = style.titleMode !== 'hide';
    el('outlineColor').disabled = style.outline === 0;
    el('iconUpload').hidden = el('iconMode').value !== 'custom';
    const size = Number.isFinite(style.height) ? Math.min(400,Math.max(16,style.height)) : 72;
    const draft = {...style,height:size,border:Math.min(96,Math.max(0,style.border || 0))};
    const face = selectedFace(style.font, style.weight, savedTypeface, style.fontVariant);
    const captionFace = style.titleFont ? selectedFace(style.titleFont, style.weight, savedTitleTypeface) : face;
    preview.paint(draft, face, captionFace);
    demoView?.paint(draft, face, captionFace);
    say('previewSize', size + ' px');
    say('dirtyStatus', dirty ? '尚未套用' : '');
    updatePreviewNote();
    fitPreview();
  }
  function populate(style, fontFace, titleFace) {
    savedTypeface = {name:style.font, weight:style.weight || 700, face:fontFace};
    savedTitleTypeface = {name:style.titleFont, weight:style.weight || 700, face:titleFace};
    form.elements.namedItem('template').value = style.template || 'classic';
    chooseFont(fontSelect, style.font || '');
    chooseFont(titleFont, style.titleFont || '');
    requestedWeight = style.weight || 700;
    fontVariant = style.fontVariant || '';
    displayWeights();
    for (const key of [...styleColors,...styleNumbers,...styleChoices]) {
      const input = el(key);
      input.value = style[key] ?? (input.tagName === 'SELECT' ?
        Array.from(input.options).find(option => option.defaultSelected)?.value ?? input.options[0].value : input.defaultValue);
    }
    if (style.shadowStrength == null) el('shadowStrength').value = templates[setting('template')].shadowStrength;
    customIcon = (style.icon || '').startsWith('data:') ? style.icon : '';
    el('iconMode').value = style.icon === 'people' ? 'people' : customIcon ? 'custom' : 'none';
    el('icon').value = '';
    paintDraft();
  }
  async function api(path, data, revision) {
    const options = {cache:'no-store', signal:AbortSignal.timeout(path === 'state' ? 3000 : 12000)};
    if (instagram && path === 'state') path = 'state/instagram';
    if (instagram && path === 'style') path = 'instagram/style';
    if (data !== undefined) Object.assign(options, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    if (revision) options.headers['If-Match'] = revision;
    let response;
    try { response = await fetch('/api/' + path, options); }
    catch { throw Error('無法連線本機服務，請確認 Counterframe 正在執行後重試。'); }
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = body.message || body.error;
      const error = Error(typeof detail === 'string' ? detail : '本機服務回傳 HTTP ' + response.status + '。請檢查輸入後重試。');
      error.status = response.status;
      throw error;
    }
    return body;
  }
  const tabs = [el('sourceTab'),el('styleTab')];
  const prefsPanel = el('prefsPanel'), openPrefs = el('openPrefs');
  openPrefs.onclick = () => prefsPanel.showModal();
  el('closePrefs').onclick = () => prefsPanel.close();
  prefsPanel.addEventListener('close', () => openPrefs.focus({preventScroll:true}));
  prefsPanel.addEventListener('click', event => {
    if (event.target !== prefsPanel) return;
    const box = prefsPanel.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) prefsPanel.close();
  });
  function selectTab(tab) {
    if (tab.getAttribute('aria-selected') !== 'true') cancelLookup();
    for (const button of tabs) {
      const chosen = button === tab;
      button.setAttribute('aria-selected',String(chosen));
      button.tabIndex = chosen ? 0 : -1;
      el(button.getAttribute('aria-controls')).hidden = !chosen;
    }
  }
  for (const [index, tab] of tabs.entries()) {
    tab.onclick = () => selectTab(tab);
    tab.onkeydown = event => {
      if (!['ArrowRight','ArrowLeft','Home','End'].includes(event.key)) return;
      event.preventDefault();
      const next = tabs[event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 :
        (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
      selectTab(next); next.focus();
    };
  }
  el('editTitle').onclick = () => {
    selectTab(el('styleTab'));
    el('titleText').focus();
  };
  const draftKey = instagram ? 'cf-instagram-draft' : 'cf-youtube-draft';
  let returningDraft = null;
  try {
    returningDraft = JSON.parse(sessionStorage.getItem(draftKey));
    sessionStorage.removeItem(draftKey);
  } catch { /* A new window can start with empty session storage. */ }
  const otherBoard = el(instagram ? 'youtubeBoardLink' : 'instagramBoardLink');
  el(instagram ? 'instagramBoardLink' : 'youtubeBoardLink').onclick = event => event.preventDefault();
  otherBoard.onclick = event => {
    if (saving || interfaceSaving || shortcutSaving || igPanel?.pending) { event.preventDefault(); return; }
    if (!dirty && !shortcutDirty) return;
    try {
      sessionStorage.setItem(draftKey, JSON.stringify({
        style:dirty ? readStyle() : null, revision:styleRevision,
        channel:shortcutDirty ? studioChannel.value : null, tab:tabs.find(t => t.getAttribute('aria-selected') === 'true').id
      }));
    } catch {
      event.preventDefault();
      say('switchStatus','請先儲存草稿，再切換看板。','error');
    }
  };
  const { channelId } = CounterframeStudio;
  function remembered(key) {
    try { return localStorage.getItem('counterframe-' + key) || ''; } catch { return ''; }
  }
  function remember(key, value) {
    try {
      if (value) localStorage.setItem('counterframe-' + key, value);
      else localStorage.removeItem('counterframe-' + key);
      return true;
    } catch { return false; }
  }
  const studioChannel = el('studioChannel');
  function showShortcut(id, label = '') {
    studioChannel.value = id;
    el('studioCurrent').hidden = !id;
    say('studioCurrent',id ? '我的頻道　' + (label || id) : '');
    el('forgetStudio').hidden = !id;
  }
  showShortcut('');
  studioChannel.oninput = () => { cancelLookup(); shortcutDirty = true; say('studioShortcutStatus',''); };
  async function saveShortcut(id) {
    if (!shortcutRevision || shortcutSaving) return false;
    const raw = studioChannel.value.trim();
    let label = id && latestShortcut?.channel === id ? latestShortcut.label : '';
    if (id && raw && !channelId(raw)) {
      try {
        const match = decodeURIComponent(raw).match(/(?:^|\/)(@[^/?#\s]+)(?:[/?#]|$)/u);
        if (match) label = match[1];
      } catch { /* A verified channel ID is always available for display. */ }
    }
    shortcutSaving = true;
    el('saveStudio').disabled = el('forgetStudio').disabled = studioChannel.disabled = true;
    try {
      const result = await api('shortcut',{channel:id,label},shortcutRevision);
      preferenceEpoch++;
      shortcutRevision = result.revision;
      latestShortcut = {channel:id,label};
      shortcutDirty = false;
      el('reloadShortcut').hidden = true;
      showShortcut(id,label);
      studioError = ''; studioNotice = ''; studioFeedback();
      say('studioShortcutStatus',id ? '頻道已儲存到本機工作台。' : '已清除頻道。');
      return true;
    } catch (error) {
      if (error.status === 412) el('reloadShortcut').hidden = false;
      say('studioShortcutStatus',error.message,'error');
      return false;
    } finally {
      shortcutSaving = false;
      el('saveStudio').disabled = el('forgetStudio').disabled = studioChannel.disabled = false;
    }
  }
  function cancelLookup() {
    if (!lookup) return;
    lookup = null;
    el('saveStudio').disabled = false;
    say('studioShortcutStatus','');
  }
  async function saveAndConnect() {
    cancelLookup();
    const raw = studioChannel.value.trim();
    if (!raw || connecting || shortcutSaving) return;
    const request = {};
    lookup = request;
    el('saveStudio').disabled = true;
    try {
      let id = channelId(raw);
      if (!id) {
        say('studioShortcutStatus','正在查詢 YouTube 頻道代稱…');
        id = (await api('resolve-channel',{channel:raw})).channel;
      }
      if (lookup !== request) return;
      if (!id || channelId(id) !== id) throw Error('YouTube 未回傳有效頻道 ID。');
      if (await saveShortcut(id)) {
        el('studioShortcut').open = false;
        await changeDirect(true);
      }
    } catch (error) {
      if (lookup === request) say('studioShortcutStatus',error.message,'error');
    } finally {
      if (lookup === request) {lookup = null; el('saveStudio').disabled = false;}
    }
  }
  function studioFeedback() {
    el('startStudio').disabled = studioPending || !sourceRevision;
    el('stopStudio').hidden = manualUpdated === null;
    el('stopStudio').disabled = studioPending || !sourceRevision;
    const when = manualUpdated === null ? '' : new Date(manualUpdated).toLocaleTimeString(locale.locale);
    const status = when ? '上次手動更新於 ' + when + '。' : studioNotice;
    say('studioStatus',studioError || (studioPending ? '正在更新…' : status),studioError ? 'error' : '');
  }
  const manual = el('manualCount');
  manual.oninput = () => {
    if (!manual.value) manualDraftRevision = '';
    else if (!manualDraftRevision) manualDraftRevision = sourceRevision;
    studioError = ''; studioFeedback();
  };
  async function changeManual(hide) {
    if (!sourceRevision || studioPending) return;
    studioPending = true; studioError = ''; studioNotice = ''; studioFeedback();
    try {
      await api(hide ? 'manual/stop' : 'manual',hide ? {} : {count:manual.value},
        hide ? sourceRevision : manualDraftRevision || sourceRevision);
      manual.value = ''; manualDraftRevision = '';
      await fetchSource();
      if (hide) studioNotice = '已隱藏看板數字。';
    } catch (error) {
      studioError = error.message;
      if (error.status === 412) {
        await fetchSource();
        manualDraftRevision = sourceRevision;
      }
    } finally { studioPending = false; studioFeedback(); }
  }
  el('manualForm').onsubmit = event => { event.preventDefault(); changeManual(false); };
  el('stopStudio').onclick = () => changeManual(true);
  el('studioChannelForm').onsubmit = event => {event.preventDefault(); saveAndConnect();};
  el('forgetStudio').onclick = () => { cancelLookup(); saveShortcut(''); };
  const obsDetails = el('obsSetup');
  obsDetails.open = remembered('obs-setup') !== 'done';
  if (local && location.port !== '5091') {
    el('portNotice').hidden = false;
    say('portNotice','此工作台使用連接埠 ' + location.port + '。要在 OBS 使用這個看板，請複製下方網址。');
  }
  el('boardURL').value = el('openBoard').href = boardURL;
  el('boardURL').onclick = event => event.target.select();
  el('copyURL').onclick = async () => {
    try {
      if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(boardURL);
      else { el('boardURL').select(); if (!document.execCommand('copy')) throw Error(); }
      remember('obs-setup','done');
      say('copyStatus','已複製網址。');
    } catch {
      el('boardURL').focus(); el('boardURL').select();
      say('copyStatus','已選取網址，請使用系統複製快捷鍵。');
    }
  };

  function directFeedback() {
    const statuses = {
      searching:'正在啟動背景瀏覽器…',
      waiting:'正在等候 Studio 提供這個頻道的完整讀數。如果持續等候，請確認登入的 Google 帳戶有頻道權限。',
      signin:'背景瀏覽器需要登入。按「登入 Google 帳戶」會開啟 Google 登入視窗。',
      opening_signin:'正在開啟 Google 帳戶選擇視窗…',
      signing_in:'請在 Google 完成驗證，再回來按「已登入，開始背景讀取」。Counterframe 會關閉專用登入瀏覽器並接回 Studio。',
      closing_signin:'正在關閉專用登入瀏覽器，稍後會從背景連接 Studio。',
      close_login_manually: platform === 'darwin' ? '請回到 Counterframe 專用的 Google 登入視窗，按 ⌘Q 結束該瀏覽器。關閉後會自動接回 Studio。' :
        '請關閉 Counterframe 專用的 Google 登入瀏覽器。關閉後會自動接回 Studio。',
      unavailable:'請先安裝 Google Chrome 或 Microsoft Edge，然後按「重新連接」。',
      unsupported:'YouTube 顯示瀏覽器相容性頁面，背景讀取暫時無法取得訂閱數。即使已登入，也可能遇到此限制。',
      live:'正在背景讀取你的 YouTube Studio 完整訂閱數。',
      unstable:'工作室的數字正在變動，等待顯示穩定。',
      error:'背景讀取中斷。請重新連接，或登入可管理這個頻道的 Google 帳戶。'
    };
    const running = Boolean(direct);
    const retryable = ['error','unavailable','unsupported','waiting','signin'].includes(direct?.status);
    locale.write(el('connectStudio'), running ? '重新連接' : latestShortcut?.channel ? '開始背景讀取' : '設定 YouTube 頻道');
    el('connectStudio').hidden = running && !retryable && latestShortcut?.channel === direct.channel;
    el('connectStudio').classList.toggle('primary', !running || ['error','unavailable'].includes(direct?.status));
    el('connectStudio').disabled = connecting || !sourceRevision;
    el('disconnectStudio').hidden = !running;
    el('disconnectStudio').disabled = connecting;
    el('signInStudio').hidden = !direct?.canSignIn;
    el('signInStudio').disabled = connecting;
    el('signInStudio').classList.toggle('primary', direct?.status === 'signin');
    el('finishSignIn').hidden = direct?.status !== 'signing_in';
    el('finishSignIn').disabled = connecting;
    say('directStatus',directError || (connecting ? '正在處理連線…' : statuses[direct?.status] || ''),
      directError || direct?.status === 'error' ? 'error' : '');
  }
  async function changeDirect(start) {
    if (!sourceRevision || connecting) return;
    if (start && !latestShortcut?.channel) {
      el('studioShortcut').open = true;
      studioChannel.focus();
      return;
    }
    connecting = true; directError = ''; directFeedback();
    try {
      await api(start ? 'direct/start' : 'direct/stop',start ? {channel:latestShortcut.channel} : {},sourceRevision);
      await fetchSource();
    } catch (error) { directError = error.message; }
    finally {connecting = false; directFeedback();}
  }
  el('connectStudio').onclick = () => changeDirect(true);
  el('disconnectStudio').onclick = () => changeDirect(false);
  el('signInStudio').onclick = async () => {
    if (connecting || !direct?.canSignIn) return;
    connecting = true; directError = ''; directFeedback();
    try {
      await api('direct/signin', {}, sourceRevision);
      await fetchSource();
    } catch (error) { directError = error.message; }
    finally { connecting = false; directFeedback(); }
  };
  el('finishSignIn').onclick = async () => {
    if (connecting || direct?.status !== 'signing_in') return;
    connecting = true; directError = ''; directFeedback();
    try {
      await api('direct/finish-signin', {}, sourceRevision);
      await fetchSource();
    } catch (error) { directError = error.message; }
    finally { connecting = false; directFeedback(); }
  };
  const igPanel = instagram ? CounterframeInstagram.mount({el, say, locale, api, fetchSource}) : null;
  function updateSource(state, offline = false) {
    if (igPanel) {
      const ig = state.instagram;
      const active = state.active === true && /^\d{1,16}$/.test(state.count);
      if (ig?.revision !== sourceRevision || !active) preview.clear();
      sourceRevision = ig?.revision || '';
      el('previewBoard').hidden = !active;
      el('previewEmpty').hidden = active;
      if (active) preview.showCount(BigInt(state.count));
      sourceNote = igPanel.render(ig, offline);
      updatePreviewNote();
      fitPreview();
      return;
    }
    if (state.sourceRevision !== sourceRevision) preview.clear();
    sourceRevision = state.sourceRevision || '';
    manualUpdated = state.manualUpdated ?? null;
    direct = state.direct || null;
    platform = state.platform || '';
    studioFeedback(); directFeedback();
    const active = state.active === true && typeof state.count === 'string' && /^\d{1,15}$/.test(state.count);
    el('previewBoard').hidden = !active;
    el('previewEmpty').hidden = active;
    if (active) {
      preview.showCount(BigInt(state.count));
      say('previewBadge', direct ? 'Studio 即時讀數' : '手動數字', direct ? 'live' : '');
      sourceNote = direct?.status === 'unstable' ? '等待 Studio 確認最新讀數。' :
        direct ? '與 OBS 看板同步。' : '手動模式，數字會維持到下次輸入。';
    } else {
      preview.clear();
      const empty = offline ? '本機服務未連線' : !sourceRevision ? '正在連接本機服務…' :
        direct?.status === 'signing_in' ? '請在 Google 完成登入後返回' :
        direct?.status === 'closing_signin' ? '正在接回背景讀取' :
        direct?.status === 'close_login_manually' ? '等候專用登入瀏覽器關閉' :
        direct?.status === 'opening_signin' ? '正在開啟 Google 帳戶選擇視窗…' :
        direct?.status === 'signin' ? 'Studio 要求 Google 驗證' :
        direct?.status === 'unavailable' ? '等候安裝瀏覽器' :
        direct?.status === 'unsupported' ? 'YouTube 未提供背景讀數' :
        direct?.status === 'error' ? '暫時讀不到即時訂閱數' :
        direct ? '等候 Studio 即時讀數' : '尚未連接數字來源';
      say('previewEmpty', empty);
      const loginBadge = {signin:'需要驗證', opening_signin:'開啟登入', signing_in:'登入視窗已開啟',
        closing_signin:'連接中', close_login_manually:'等候關閉登入視窗'};
      say('previewBadge', offline ? '離線' : loginBadge[direct?.status] || (sourceRevision ? '等候讀數' : '連線中'), offline ? 'error' : '');
      sourceNote = offline ? '工作台會自動重新連線。' : sourceRevision ? '取得數字後會同步顯示於 OBS。' : '';
    }
    updatePreviewNote();
    fitPreview();
  }

  async function fetchSource() {
    const request = ++sourceRequest;
    try {
      const state = await api('state');
      if (request !== sourceRequest) return null;
      updateSource(state);
      say('serviceStatus','本機服務已連線','live');
      return state;
    } catch (error) {
      if (request === sourceRequest) {
        updateSource({}, true);
        say('serviceStatus','本機服務未連線','error');
      }
      throw error;
    }
  }

  function edit() {
    dirty = true; say('fontStatus',''); paintDraft();
  }
  form.addEventListener('input', event => {
    if (event.target === fontSelect) {
      fontVariant = '';
      const face = selectedFace(fontSelect.value, requestedWeight);
      if (face) requestedWeight = effectiveWeight(face, requestedWeight);
      displayWeights();
    } else if (event.target === weightSelect) {
      const option = weightSelect.selectedOptions[0];
      if (!option) return;
      fontVariant = option.dataset.face;
      requestedWeight = Number(option.dataset.weight);
      displayWeights();
    } else if (event.target === axisWeight && axisWeight.validity.valid) {
      requestedWeight = axisWeight.valueAsNumber;
      fontVariant = weightSelect.selectedOptions[0]?.dataset.face || '';
    }
    if (['titleText','titleFont','titleScale'].includes(event.target.id) &&
        el('titleMode').value === 'auto' && setting('template') !== 'plate') el('titleMode').value = 'show';
    if (event.target.name === 'template') {
      const preset = templates[event.target.value];
      el('inkFill').value = el('paperFill').value = 'solid';
      for (const key of [...colors,'border','shadowStrength']) el(key).value = preset[key];
    }
    if (event.target !== el('icon')) edit();
  });
  el('icon').onchange = async () => {
    const file = el('icon').files[0];
    if (!file) return;
    const version = ++iconLoad;
    if (!['image/png','image/jpeg','image/webp'].includes(file.type) || file.size > 262144) {
      el('icon').value = ''; say('fontStatus','請選擇 256 KiB 以內的 PNG、JPEG 或 WebP。','error'); return;
    }
    el('apply').disabled = true;
    try {
      const reader = new FileReader();
      const url = await new Promise((ok,fail) => { reader.onload = () => ok(reader.result); reader.onerror = fail; reader.readAsDataURL(file); });
      if (version === iconLoad) { customIcon = url; edit(); }
    } catch { say('fontStatus','無法讀取圖示，請重新選擇圖片。','error'); }
    finally { if (version === iconLoad) el('apply').disabled = saving; }
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (saving || !styleRevision) return;
    const style = readStyle();
    if (el('iconMode').value === 'custom' && !customIcon) { say('fontStatus','請先選擇圖示檔案。','error'); el('icon').focus(); return; }
    saving = el('apply').disabled = true;
    try {
      const result = await api('style',style,styleRevision);
      preferenceEpoch++;
      styleRevision = result.revision;
      dirty = JSON.stringify(readStyle()) !== JSON.stringify(style);
      el('reloadStyle').hidden = true;
      paintDraft(); say('fontStatus','外觀已套用到本機看板。');
    } catch (error) {
      if (error.status === 412) el('reloadStyle').hidden = false;
      say('fontStatus',error.message,'error');
    }
    finally { saving = el('apply').disabled = false; }
  };
  function syncPreferences(state) {
    if (!interfaceSaving && interfaceRevision !== state.interfaceRevision && state.interface) {
      interfaceRevision = state.interfaceRevision;
      applyInterface(state.interface);
    }
    if (!saving && styleRevision !== state.styleRevision) {
      if (dirty) {
        el('reloadStyle').hidden = false;
        say('fontStatus','另一個工作台已更新外觀。載入最新外觀會取代這裡的草稿。');
      } else {
        styleRevision = state.styleRevision;
        populate(state.style, state.fontFace, state.titleFontFace);
        el('reloadStyle').hidden = true;
      }
    }
    if (!instagram && !shortcutSaving && shortcutRevision !== state.shortcutRevision) {
      if (shortcutDirty) {
        el('reloadShortcut').hidden = false;
        say('studioShortcutStatus','另一個工作台已更新頻道。載入最新頻道會取代這裡的輸入。');
      } else {
        shortcutRevision = state.shortcutRevision;
        latestShortcut = state.shortcut;
        showShortcut(latestShortcut?.channel || '', latestShortcut?.label);
        el('reloadShortcut').hidden = true;
        studioFeedback(); directFeedback();
      }
    }
    if (returningDraft && styleRevision) {
      const draft = returningDraft;
      returningDraft = null;
      if (draft.style) {
        dirty = true;
        el('reloadStyle').hidden = draft.revision === styleRevision;
        styleRevision = draft.revision;
        populate(draft.style);
      }
      if (!instagram && draft.channel !== null) { studioChannel.value = draft.channel; shortcutDirty = true; }
      if (tabs.includes(el(draft.tab))) selectTab(el(draft.tab));
    }
  }
  async function reloadPreference(style) {
    try {
      const state = await api('state');
      preferenceEpoch++;
      if (style) {
        iconLoad++;
        el('apply').disabled = false;
        dirty = false; styleRevision = ''; say('fontStatus','已載入最新外觀。');
      } else {
        cancelLookup();
        shortcutDirty = false; shortcutRevision = ''; say('studioShortcutStatus','已載入最新頻道。');
      }
      syncPreferences(state);
    } catch (error) { say(style ? 'fontStatus' : 'studioShortcutStatus',error.message,'error'); }
  }
  el('reloadStyle').onclick = () => reloadPreference(true);
  el('reloadShortcut').onclick = () => reloadPreference(false);
  function applyTheme() {
    document.documentElement.dataset.theme = deskPrefs.theme === 'system'
      ? (systemDark.matches ? 'dark' : 'light') : deskPrefs.theme;
  }
  function applyInterface(prefs) {
    deskPrefs = prefs;
    applyTheme();
    const oldLanguage = locale.locale;
    locale.apply(prefs.language);
    if (oldLanguage !== locale.locale && fontListReady) displayFonts(fontCatalog);
    for (const radio of document.getElementsByName('deskTheme')) radio.checked = radio.value === prefs.theme;
    el('deskLanguage').value = prefs.language;
    el('interfacePrefs').disabled = !interfaceRevision || interfaceSaving;
    window.webkit?.messageHandlers?.cfInterface?.postMessage({theme:prefs.theme, language:prefs.language});
  }
  async function saveInterface() {
    if (!interfaceRevision || interfaceSaving) return;
    const focused = document.activeElement;
    let restoreFocus = el('interfacePrefs').contains(focused) && focused.matches(':focus-visible');
    const cancelRestore = () => { restoreFocus = false; };
    if (restoreFocus) document.addEventListener('pointerdown', cancelRestore, true);
    const saved = deskPrefs;
    const next = {theme:document.querySelector('[name="deskTheme"]:checked').value, language:el('deskLanguage').value};
    interfaceSaving = true;
    applyInterface(next);
    say('prefsStatus','正在儲存偏好設定…');
    try {
      const result = await api('interface', next, interfaceRevision);
      preferenceEpoch++;
      interfaceRevision = result.revision;
      say('prefsStatus','偏好設定已儲存。');
    } catch (error) {
      applyInterface(saved);
      if (error.status === 412) interfaceRevision = '';
      say('prefsStatus',error.message,'error');
    } finally {
      interfaceSaving = false;
      el('interfacePrefs').disabled = !interfaceRevision;
      document.removeEventListener('pointerdown', cancelRestore, true);
      if (restoreFocus && document.hasFocus() && document.activeElement === document.body &&
          prefsPanel.open && !focused.matches(':disabled')) focused.focus({preventScroll:true});
    }
  }
  el('interfacePrefs').addEventListener('change', saveInterface);
  systemDark.addEventListener('change', applyTheme);
  window.addEventListener('languagechange', () => applyInterface(deskPrefs));
  applyInterface(deskPrefs);
  async function refresh() {
    const epoch = preferenceEpoch;
    try {
      const state = await fetchSource();
      if (!state || epoch !== preferenceEpoch) return;
      syncPreferences(state);
      form.inert = el('studioChannelForm').inert = false;
    } catch { /* fetchSource displays the current connection status. */ }
    finally { setTimeout(refresh,1000); }
  }
  updateSource({}); paintDraft();
  const resize = new ResizeObserver(fitPreview);
  for (const id of ['viewport','previewBoard','motionStage','motionBoard']) resize.observe(el(id));
  if (!local) {
    el('offline').hidden = false;
    for (const id of ['connectStudio','startStudio','saveStudio','apply']) el(id).disabled = true;
    say('serviceStatus','請開啟本機工作台','error'); return;
  }
  api('fonts').then(({fonts}) => {
    displayFonts(fonts);
  }).catch(() => { say('fontStatus','暫時無法取得字體清單，可沿用目前字體。'); });
  form.inert = el('studioChannelForm').inert = true;
  refresh();
})();
