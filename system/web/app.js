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

  let pollTimer = null, clockTimer = null, startedAt = 0;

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

  function renderCards(jobs) {
    const html = [];
    html.push(`<article class="card" data-demo="1" tabindex="0">
      <div class="card-cover" style="${coverStyle('岳飞北伐')}"><span class="glyph">岳</span><span class="tag">原版示例</span></div>
      <div class="card-body">
        <h3 class="card-title">岳飞的北伐之路与风波亭之变</h3>
        <p class="card-prompt">五幕交互课 · 53 段旁白 · Kokoro 男声 · 3D 沙盘、时间轴、人物关系网与史料检视</p>
        <div class="card-meta"><span>5 幕 · 53 段 · 10:00</span><span>示例</span></div>
      </div></article>`);
    for (const j of jobs) {
      const s = j.stats || {};
      const glyph = (j.title || j.person || j.topic || '史').trim().charAt(0);
      const badge = j.status === 'incomplete' ? '未完成' : j.status === 'needs_review' ? '待复核' : j.status === 'done' ? (s.grounding === 'rag' ? '检索资料' : s.grounding === 'cbdb' ? '参考 CBDB' : '模型知识') : ['error','needs_evidence'].includes(j.status) ? '失败' : '生成中';
      const meta = j.status === 'done'
        ? `${s.acts || '-'} 幕 · ${s.segments || '-'} 段 · ${fmtDuration(s.duration_ms)}`
        : (j.message || '');
      const time = (j.created_at || '').slice(5, 16);
      html.push(`<article class="card" data-job="${esc(j.id)}" tabindex="0">
        <div class="card-cover" style="${coverStyle(j.title || j.prompt)}"><span class="glyph">${esc(glyph)}</span><span class="tag">${esc(badge)}</span></div>
        <div class="card-body">
          <h3 class="card-title">${esc(j.title || j.topic || j.prompt)}</h3>
          <p class="card-prompt">原始提问 · ${esc(j.prompt)}</p>
          <div class="card-meta"><span>${esc(meta)}</span><span>${esc(time)}</span></div>
        </div></article>`);
    }
    if (jobs.length === 0) {
      html.push('<div class="card empty">还没有生成记录。输入一个历史主题，生成第一堂课吧。</div>');
    }
    cardsEl.innerHTML = html.join('');
    cardsEl.querySelectorAll('.card').forEach((card) => {
      const open = () => {
        if (card.dataset.demo) return showDemo();
        const id = card.dataset.job;
        if (!id) return;
        fetch('/api/jobs/' + encodeURIComponent(id), { cache: 'no-store', signal: signalTimeout(8000) })
          .then((r) => r.ok ? r.json() : Promise.reject(new Error('not found')))
          .then((j) => {
            if (preview(j)) showJob(j);
            else if (['error','needs_evidence'].includes(j.status)) { renderStatus(j); statusPanel.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
            else { startPolling(j); }
          }).catch(() => {});
      };
      card.addEventListener('click', open);
      card.addEventListener('keydown', (e) => { if (e.key === 'Enter') open(); });
    });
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

  composer.addEventListener('submit', async (e) => {
    e.preventDefault();
    const text = promptEl.value.trim();
    if (text.length < 2) { promptEl.focus(); promptEl.placeholder = '请先输入一个历史主题，例如：给高中生讲 10 分钟苏轼的贬谪之路'; return; }
    setBusy(true);
    statusPanel.hidden = false;
    renderStatus({ status: 'queued', topic: text, message: '提交请求…', progress: 0.02, steps: STEP_FALLBACK.map(([key, label]) => ({ key, label, status: 'pending', message: '' })) });
    try {
      const res = await fetch('/api/generate', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: text, audience: audienceEl.value, minutes: Number(minutesEl.value) }),
        signal: signalTimeout(30000),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `请求失败（HTTP ${res.status}）`);
      if (preview(data)) {
        statusPanel.hidden = true; setBusy(false); showJob(data); loadGallery();
      } else {
        startPolling(data);
      }
    } catch (err) {
      stopTimers(); setBusy(false);
      renderStatus({ status: 'error', topic: text, message: err.message || String(err), progress: 0, steps: STEP_FALLBACK.map(([key, label]) => ({ key, label, status: 'pending', message: '' })) });
    }
  });

  promptEl.addEventListener('input', resizePrompt);
  promptEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); composer.requestSubmit(); }
  });
  document.querySelectorAll('.chips button[data-prompt]').forEach((btn) => {
    btn.addEventListener('click', () => {
      promptEl.value = btn.dataset.prompt;
      resizePrompt(); promptEl.focus();
      const m = promptEl.value.match(/(\d+)\s*分钟/);
      if (m) minutesEl.value = ['5', '10', '15'].includes(m[1]) ? m[1] : '10';
    });
  });
  refreshBtn.addEventListener('click', loadGallery);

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
