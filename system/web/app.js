(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const signalTimeout = (ms) => (typeof AbortSignal !== 'undefined' && AbortSignal.timeout ? AbortSignal.timeout(ms) : undefined);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const promptEl = $('prompt'), audienceEl = $('audience'), minutesEl = $('minutes');
  const composer = $('composer'), generateBtn = $('generate');
  const statusPanel = $('status'), statusKicker = $('statusKicker'), statusTitle = $('statusTitle');
  const stepsEl = $('steps'), progressBar = $('progressBar'), statusMsg = $('statusMsg'), elapsedEl = $('elapsed');
  const resultEl = $('result'), resultTitle = $('resultTitle'), resultMeta = $('resultMeta');
  const frame = $('lessonFrame'), openFull = $('openFull'), downloadHtml = $('downloadHtml');
  const cardsEl = $('cards'), refreshBtn = $('refreshGallery');
  const gallerySearch = $('gallerySearch'), clearSearchBtn = $('galleryClearSearch');
  const galleryCount = $('galleryCount'), sourceFilters = $('sourceFilters'), durationFilters = $('durationFilters');
  const precheckEl = $('precheck');

  let pollTimer = null, clockTimer = null, startedAt = 0;
  let galleryData = [], galleryQuery = '', gallerySource = 'all', galleryDuration = 'all';
  let searchTimer = null, selectedPersonId = null;

  const STEP_FALLBACK = [
    ['cbdb', 'CBDB 人物查证'], ['outline', '课程大纲编排'], ['acts', '分幕讲稿撰写'],
    ['compile', '编译与校验'], ['bundle', '打包交互课件'],
  ];

  function setBusy(busy) {
    generateBtn.disabled = busy;
    generateBtn.querySelector('span').textContent = busy ? '正在生成…' : '生成这堂课';
  }

  function resizePrompt() {
    promptEl.style.height = 'auto';
    promptEl.style.height = Math.min(180, Math.max(60, promptEl.scrollHeight)) + 'px';
  }

  function fmtDuration(ms) {
    const s = Math.round((ms || 0) / 1000);
    return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
  }

  function stopTimers() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    if (clockTimer) { clearInterval(clockTimer); clockTimer = null; }
  }

  function renderStatus(job) {
    statusPanel.hidden = false;
    const failed = ['error','needs_evidence'].includes(job.status);
    statusKicker.textContent = job.status === 'needs_evidence' ? '待补资料' : failed ? '生成失败' : job.status === 'queued' ? '排队中' : '正在生成';
    statusTitle.textContent = `《${job.title || job.topic || job.prompt || ''}》`;
    const steps = Array.isArray(job.steps) && job.steps.length ? job.steps : STEP_FALLBACK.map(([key, label]) => ({ key, label, status: 'pending', message: '' }));
    stepsEl.innerHTML = steps.map((st) => {
      const cls = st.status || 'pending';
      return `<li class="step ${esc(cls)}" title="${esc(st.message || '')}">${esc(st.label)}</li>`;
    }).join('');
    progressBar.style.width = Math.max(0, Math.min(100, Math.round((job.progress || 0) * 100))) + '%';
    statusMsg.textContent = job.message || '';
    statusMsg.style.color = failed ? 'var(--cinnabar)' : '';
  }

  function startPolling(job) {
    stopTimers();
    setBusy(true);
    startedAt = Date.now();
    elapsedEl.textContent = '0';
    renderStatus(job);
    statusPanel.scrollIntoView({ behavior: 'smooth', block: 'center' });
    clockTimer = setInterval(() => {
      elapsedEl.textContent = String(Math.max(0, Math.round((Date.now() - startedAt) / 1000)));
    }, 500);
    const tick = async () => {
      try {
        const r = await fetch('/api/jobs/' + encodeURIComponent(job.id), { cache: 'no-store', signal: signalTimeout(8000) });
        if (!r.ok) throw new Error('任务查询失败');
        const j = await r.json();
        renderStatus(j);
        if (preview(j)) {
          stopTimers(); setBusy(false); statusPanel.hidden = true;
          showJob(j); loadGallery(); return;
        }
        if (['error','needs_evidence'].includes(j.status)) {
          stopTimers(); setBusy(false); return;
        }
        pollTimer = setTimeout(tick, 1300);
      } catch (err) {
        pollTimer = setTimeout(tick, 2500);
      }
    };
    pollTimer = setTimeout(tick, 500);
  }

  function preview(job) {
    return ['done','needs_review','incomplete'].includes(job.status);
  }

  function showJob(job) {
    if (!job || !job.html) return;
    resultTitle.textContent = job.title || job.topic || job.prompt || '交互课件';
    const s = job.stats || {};
    const parts = [];
    if (job.status !== 'done') parts.push(job.message, ...(s.quality?.warnings || []), ...(s.quality?.issues || []).slice(0,3));
    if (s.acts) parts.push(`${s.acts} 幕`);
    if (s.segments) parts.push(`${s.segments} 段`);
    if (s.duration_ms) parts.push(fmtDuration(s.duration_ms));
    if (s.coverage) {
      if (s.coverage.rag) parts.push('检索资料 ' + s.coverage.rag + ' 段');
      parts.push('引用 CBDB ' + s.coverage.cbdb + ' 段', '模型摘要 ' + s.coverage.model + ' 段');
      if (s.coverage.removed) parts.push('已过滤 ' + s.coverage.removed + ' 段');
    } else if (s.grounding) parts.push(s.grounding === 'cbdb' ? '参考 CBDB' : '模型知识');
    if (s.seconds) parts.push(`${Math.round(s.seconds)} 秒生成`);
    if (s.model) parts.push(s.model);
    resultMeta.innerHTML = parts.map((p) => `<span>${esc(p)}</span>`).join('');
    frame.src = job.html;
    openFull.href = job.html;
    downloadHtml.href = job.html;
    resultEl.hidden = false;
    requestAnimationFrame(() => resultEl.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    try { history.replaceState(null, '', '#lesson=' + encodeURIComponent(job.id)); } catch (e) {}
  }

  function showDemo() {
    resultTitle.textContent = '岳飞的北伐之路与风波亭之变';
    resultMeta.innerHTML = ['5 幕', '53 段', '10:00', '原版示例', 'ChronoLens'].map((p) => `<span>${esc(p)}</span>`).join('');
    frame.src = '/demo/ChronoLens.html';
    openFull.href = '/demo/ChronoLens.html';
    downloadHtml.href = '/demo/ChronoLens.html';
    resultEl.hidden = false;
    requestAnimationFrame(() => resultEl.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    try { history.replaceState(null, '', '#demo'); } catch (e) {}
  }

  function coverStyle(seed) {
    const palettes = [
      ['#18594f', '#2f7c6d'], ['#6b4a2a', '#a98245'], ['#7a3324', '#b4553c'],
      ['#2f4858', '#5a7d8c'], ['#4a5d3a', '#7a8f5c'], ['#4b3a63', '#7c6a99'],
    ];
    let h = 0;
    for (const ch of String(seed || '')) h = (h * 31 + ch.codePointAt(0)) >>> 0;
    const [a, b] = palettes[h % palettes.length];
    return `background:linear-gradient(135deg,${a},${b})`;
  }

  const DEMO_COURSE = (() => {
    const title = '岳飞的北伐之路与风波亭之变';
    const prompt = '五幕交互课 · 53 段旁白 · Kokoro 男声 · 3D 沙盘、时间轴、人物关系网与史料检视';
    const meta = '5 幕 · 53 段 · 10:00';
    const course = {
      id: 'demo', demo: true, title, prompt, person: '岳飞', topic: '岳飞北伐风波亭',
      badge: '原版示例', source: 'cbdb', minutes: 10, meta, time: '示例', glyph: '岳',
      cover: coverStyle('岳飞北伐'),
    };
    course.haystack = [title, prompt, course.person, course.topic, course.badge, 'CBDB 锚定', meta, '10 分钟']
      .join(' ').toLowerCase();
    return course;
  })();

  function courseFromJob(j) {
    const s = j.stats || {};
    const grounding = s.grounding || '';
    const source = grounding === 'cbdb' ? 'cbdb' : (grounding === 'model-only' || grounding === 'model') ? 'model' : '';
    const sourceLabel = source === 'cbdb' ? 'CBDB 锚定' : source === 'model' ? '模型知识' : grounding === 'rag' ? '检索资料' : '';
    const badge = j.status === 'incomplete' ? '未完成' : j.status === 'needs_review' ? '待复核'
      : j.status === 'done' ? (grounding === 'rag' ? '检索资料' : grounding === 'cbdb' ? '参考 CBDB' : '模型知识')
        : ['error', 'needs_evidence'].includes(j.status) ? '失败' : '生成中';
    const meta = j.status === 'done'
      ? `${s.acts || '-'} 幕 · ${s.segments || '-'} 段 · ${fmtDuration(s.duration_ms)}`
      : (j.message || '');
    const rawMinutes = j.minutes == null || j.minutes === '' ? NaN : Number(j.minutes);
    const minutes = Number.isFinite(rawMinutes) && rawMinutes > 0 ? Math.round(rawMinutes) : null;
    const actTitles = Array.isArray(j.act_titles) ? j.act_titles.filter(Boolean) : [];
    const title = j.title || j.topic || j.prompt || '未命名课程';
    const glyph = (j.title || j.person || j.topic || '史').trim().charAt(0);
    const haystack = [title, j.person, j.topic, j.prompt, j.summary, ...actTitles, badge, sourceLabel,
      meta, j.audience, minutes ? `${minutes} 分钟` : '', (j.created_at || '').slice(5, 16)]
      .filter(Boolean).join(' ').toLowerCase();
    return {
      id: j.id, demo: false, title, prompt: j.prompt || '', badge, source, sourceLabel,
      minutes, meta, time: (j.created_at || '').slice(5, 16), glyph, cover: coverStyle(j.title || j.prompt),
      haystack, actTitles, summary: j.summary || '',
    };
  }

  function galleryMatches(course, query, source, duration, sourceAvailable, durationAvailable) {
    if (source !== 'all' && sourceAvailable && course.source !== source) return false;
    if (duration !== 'all' && durationAvailable && String(course.minutes ?? '') !== String(duration)) return false;
    if (!query) return true;
    const tokens = query.toLowerCase().split(/\s+/).filter(Boolean);
    return tokens.every((token) => course.haystack.includes(token));
  }

  function galleryFiltered() {
    const sourceAvailable = galleryData.some((c) => c.source === 'cbdb' || c.source === 'model');
    const durationAvailable = galleryData.some((c) => c.minutes != null);
    if (!sourceAvailable && gallerySource !== 'all') gallerySource = 'all';
    if (!durationAvailable && galleryDuration !== 'all') galleryDuration = 'all';
    const items = galleryData.filter((c) => galleryMatches(c, galleryQuery.trim(), gallerySource, galleryDuration,
      sourceAvailable, durationAvailable));
    return { items, sourceAvailable, durationAvailable };
  }

  function syncPills(container, attr, value, available) {
    container.querySelectorAll('.pill').forEach((pill) => {
      const v = pill.dataset[attr];
      const on = v === value;
      pill.classList.toggle('active', on);
      pill.setAttribute('aria-pressed', String(on));
      const disabled = !available && v !== 'all';
      pill.disabled = disabled;
      if (disabled) pill.title = '当前课程数据缺少该字段，已忽略此筛选';
      else pill.removeAttribute('title');
    });
  }

  function bindCourseOpen(card) {
    const open = () => {
      if (card.dataset.demo) return showDemo();
      const id = card.dataset.job;
      if (!id) return;
      fetch('/api/jobs/' + encodeURIComponent(id), { cache: 'no-store', signal: signalTimeout(8000) })
        .then((r) => r.ok ? r.json() : Promise.reject(new Error('not found')))
        .then((j) => {
          if (preview(j)) showJob(j);
          else if (['error', 'needs_evidence'].includes(j.status)) { renderStatus(j); statusPanel.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
          else { startPolling(j); }
        }).catch(() => {});
    };
    card.addEventListener('click', open);
    card.addEventListener('keydown', (e) => { if (e.key === 'Enter') open(); });
  }

  function clearGalleryFilters() {
    galleryQuery = '';
    gallerySource = 'all';
    galleryDuration = 'all';
    if (gallerySearch) gallerySearch.value = '';
    if (clearSearchBtn) clearSearchBtn.hidden = true;
    renderGallery();
    if (gallerySearch) gallerySearch.focus();
  }

  function renderGallery() {
    const { items, sourceAvailable, durationAvailable } = galleryFiltered();
    const total = galleryData.length;
    syncPills(sourceFilters, 'source', gallerySource, sourceAvailable);
    syncPills(durationFilters, 'duration', galleryDuration, durationAvailable);
    if (clearSearchBtn) clearSearchBtn.hidden = !(gallerySearch && gallerySearch.value);
    const filteredNow = galleryQuery.trim() || gallerySource !== 'all' || galleryDuration !== 'all';
    if (galleryCount) {
      galleryCount.innerHTML = total === 0
        ? '共 <b>0</b> 门课'
        : `共 <b>${total}</b> 门课，当前显示 <b>${items.length}</b> 门${filteredNow ? ' <span class="filter-note">· 已筛选</span>' : ''}`;
    }
    const html = [];
    for (const c of items) {
      if (c.demo) {
        html.push(`<article class="card" data-demo="1" tabindex="0">
          <div class="card-cover" style="${c.cover}"><span class="glyph">${esc(c.glyph)}</span><span class="tag">${esc(c.badge)}</span></div>
          <div class="card-body">
            <h3 class="card-title">${esc(c.title)}</h3>
            <p class="card-prompt">${esc(c.prompt)}</p>
            <div class="card-meta"><span>${esc(c.meta)}</span><span>${esc(c.time)}</span></div>
          </div></article>`);
      } else {
        html.push(`<article class="card" data-job="${esc(c.id)}" tabindex="0">
          <div class="card-cover" style="${c.cover}"><span class="glyph">${esc(c.glyph)}</span><span class="tag">${esc(c.badge)}</span></div>
          <div class="card-body">
            <h3 class="card-title">${esc(c.title)}</h3>
            <p class="card-prompt">原始提问 · ${esc(c.prompt)}</p>
            <div class="card-meta"><span>${esc(c.meta)}</span><span>${esc(c.time)}</span></div>
          </div></article>`);
      }
    }
    if (total === 0) {
      html.push('<div class="card empty">还没有生成记录。输入一个历史主题，生成第一堂课吧。</div>');
    } else if (items.length === 0) {
      html.push(`<div class="card empty"><b>没有找到匹配的课程</b><p>换个关键词，或调整来源 / 时长筛选试试。</p><button class="btn ghost small" type="button" data-clear-filters>清空筛选</button></div>`);
    }
    cardsEl.innerHTML = html.join('');
    cardsEl.querySelectorAll('.card').forEach(bindCourseOpen);
    const clearBtn = cardsEl.querySelector('[data-clear-filters]');
    if (clearBtn) clearBtn.addEventListener('click', clearGalleryFilters);
  }

  function renderCards(jobs) {
    galleryData = [DEMO_COURSE, ...jobs.map(courseFromJob)];
    renderGallery();
  }

  async function loadGallery() {
    try {
      const r = await fetch('/api/jobs', { cache: 'no-store' });
      const data = r.ok ? await r.json() : { jobs: [] };
      renderCards((data.jobs || []).filter((j) => preview(j) || j.status === 'running' || j.status === 'queued'));
    } catch (e) {
      renderCards([]);
    }
  }

  function candidateMeta(c) {
    const parts = [];
    if (c.dynasty) parts.push(c.dynasty);
    if (c.birth || c.death) parts.push(`${c.birth || '?'}–${c.death || '?'}`);
    if (Array.isArray(c.native) && c.native.length) parts.push('籍贯：' + c.native.join('、'));
    if (c.identity) parts.push('身份：' + c.identity);
    parts.push('ID ' + c.id);
    return parts.join(' · ');
  }

  function hidePrecheck() {
    precheckEl.hidden = true;
    precheckEl.className = 'precheck';
    precheckEl.innerHTML = '';
  }

  function showPrecheck(data) {
    const ambiguous = data.status === 'ambiguous';
    const candidates = Array.isArray(data.candidates) ? data.candidates : [];
    precheckEl.className = 'precheck' + (ambiguous ? ' ambiguous' : '');
    let body = '';
    if (ambiguous) {
      body += `<div class="precheck-kicker">发现同名人物 · 待确认</div>
        <h2>「${esc(data.name || '')}」有多个同名候选</h2>
        <p>${esc(data.message || '请从候选中选择具体人物后重新提交。')}</p>
        <div class="candidates">${candidates.map((c) => `<button class="candidate" type="button" data-candidate="${esc(c.id)}">
          <span class="candidate-main"><span class="candidate-name">${esc(c.name)}${c.dynasty ? `<small>${esc(c.dynasty)}</small>` : ''}</span>
          <span class="candidate-meta">${esc(candidateMeta(c))}</span></span>
          <span class="candidate-go">选择并生成 →</span></button>`).join('')}</div>`;
    } else {
      const title = data.name ? `未在 CBDB 资料库中匹配到「${esc(data.name)}」` : '未能识别可核验的历史人物';
      body += `<div class="precheck-kicker">人物核验未通过</div>
        <h2>${title}</h2>
        <p>${esc(data.message || '未在当前 CBDB 资料库中匹配到该人物，请核对姓名/别称或换用可核验的历史人物。')}</p>
        <div class="precheck-tip">当前仅依据本地 CBDB 资料库与已收录的检索资料核验人物；这不代表该人物在历史上不存在，可能只是尚未收录或使用了不同名号。请核对姓名 / 别称（字号、常用异名），或换用可核验的历史人物。</div>`;
    }
    body += `<div class="precheck-actions">
      <button class="btn ghost small" type="button" data-precheck-action="edit">修改输入</button>
      <button class="btn ghost small" type="button" data-precheck-action="samples">使用推荐主题</button>
    </div>`;
    precheckEl.innerHTML = body;
    precheckEl.hidden = false;
    requestAnimationFrame(() => precheckEl.scrollIntoView({ behavior: 'smooth', block: 'center' }));
  }

  async function submitGenerate(extra = {}) {
    const text = promptEl.value.trim();
    if (text.length < 2) { promptEl.focus(); promptEl.placeholder = '请先输入一个历史主题，例如：给高中生讲 10 分钟苏轼的贬谪之路'; return; }
    const personId = extra.personId != null ? extra.personId : selectedPersonId;
    setBusy(true);
    statusPanel.hidden = false;
    renderStatus({ status: 'queued', topic: text, message: '提交请求…', progress: 0.02, steps: STEP_FALLBACK.map(([key, label]) => ({ key, label, status: 'pending', message: '' })) });
    try {
      const payload = { prompt: text, audience: audienceEl.value, minutes: Number(minutesEl.value) };
      if (personId != null && personId !== '') payload.person_id = Number(personId);
      const res = await fetch('/api/generate', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: signalTimeout(30000),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        if (data && ['rejected', 'ambiguous'].includes(data.status)) {
          stopTimers(); setBusy(false); statusPanel.hidden = true;
          showPrecheck(data);
          return;
        }
        throw new Error(data.error || `请求失败（HTTP ${res.status}）`);
      }
      hidePrecheck();
      selectedPersonId = null;
      if (preview(data)) {
        statusPanel.hidden = true; setBusy(false); showJob(data); loadGallery();
      } else {
        startPolling(data);
      }
    } catch (err) {
      stopTimers(); setBusy(false);
      precheckEl.querySelectorAll('.candidate').forEach((btn) => { btn.disabled = false; });
      renderStatus({ status: 'error', topic: text, message: err.message || String(err), progress: 0, steps: STEP_FALLBACK.map(([key, label]) => ({ key, label, status: 'pending', message: '' })) });
    }
  }

  composer.addEventListener('submit', (e) => {
    e.preventDefault();
    selectedPersonId = null;
    hidePrecheck();
    submitGenerate();
  });

  precheckEl.addEventListener('click', (e) => {
    const candidate = e.target.closest('[data-candidate]');
    if (candidate) {
      selectedPersonId = Number(candidate.dataset.candidate);
      precheckEl.querySelectorAll('.candidate').forEach((btn) => { btn.disabled = true; });
      submitGenerate({ personId: selectedPersonId });
      return;
    }
    const action = e.target.closest('[data-precheck-action]');
    if (!action) return;
    if (action.dataset.precheckAction === 'samples') {
      const sample = document.querySelector('.chips button[data-prompt]');
      if (sample) {
        promptEl.value = sample.dataset.prompt;
        resizePrompt();
        const m = promptEl.value.match(/(\d+)\s*分钟/);
        if (m) minutesEl.value = ['5', '10', '15'].includes(m[1]) ? m[1] : '10';
      }
      selectedPersonId = null;
      hidePrecheck();
    }
    document.getElementById('create').scrollIntoView({ behavior: 'smooth', block: 'start' });
    promptEl.focus();
  });

  promptEl.addEventListener('input', () => { selectedPersonId = null; resizePrompt(); });
  promptEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); composer.requestSubmit(); }
  });
  document.querySelectorAll('.chips button[data-prompt]').forEach((btn) => {
    btn.addEventListener('click', () => {
      promptEl.value = btn.dataset.prompt;
      selectedPersonId = null;
      hidePrecheck();
      resizePrompt(); promptEl.focus();
      const m = promptEl.value.match(/(\d+)\s*分钟/);
      if (m) minutesEl.value = ['5', '10', '15'].includes(m[1]) ? m[1] : '10';
    });
  });
  refreshBtn.addEventListener('click', loadGallery);
  gallerySearch.addEventListener('input', () => {
    clearSearchBtn.hidden = !gallerySearch.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { galleryQuery = gallerySearch.value; renderGallery(); }, 160);
  });
  gallerySearch.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && gallerySearch.value) {
      e.stopPropagation();
      galleryQuery = ''; gallerySearch.value = ''; clearSearchBtn.hidden = true; renderGallery();
    }
  });
  clearSearchBtn.addEventListener('click', () => {
    clearTimeout(searchTimer);
    galleryQuery = ''; gallerySearch.value = ''; clearSearchBtn.hidden = true;
    renderGallery(); gallerySearch.focus();
  });
  sourceFilters.addEventListener('click', (e) => {
    const pill = e.target.closest('.pill'); if (!pill || pill.disabled) return;
    gallerySource = pill.dataset.source; renderGallery();
  });
  durationFilters.addEventListener('click', (e) => {
    const pill = e.target.closest('.pill'); if (!pill || pill.disabled) return;
    galleryDuration = pill.dataset.duration; renderGallery();
  });

  resizePrompt();
  loadGallery();
  const hash = location.hash || '';
  if (hash.startsWith('#lesson=')) {
    const id = decodeURIComponent(hash.slice(8));
    fetch('/api/jobs/' + encodeURIComponent(id), { cache: 'no-store', signal: signalTimeout(8000) })
      .then((r) => r.ok ? r.json() : null)
      .then((j) => { if (j && preview(j)) showJob(j); else if (j && (j.status === 'running' || j.status === 'queued')) startPolling(j); })
      .catch(() => {});
  } else if (hash === '#demo') {
    showDemo();
  }
})();
