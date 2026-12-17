(() => {
  'use strict';
  const D = window.DEMO_DATA;
  if (!D) { console.error('DEMO_DATA missing'); return; }

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const audio = $('#audio');
  const DUR = D.audio.dur;
  const DEMO_MODE = new URLSearchParams(location.search).has('demo');
  let currentStep = 0;
  let panelTimers = [];
  let autoTour = null;
  let activeRaf = null;
  let activePanelCleanup = null;

  /* ---------------- Canvas helpers ---------------- */
  function fitCanvas(canvas) {
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return null;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = Math.round(rect.width * dpr);
    const H = Math.round(rect.height * dpr);
    if (canvas.width !== W || canvas.height !== H) {
      canvas.width = W; canvas.height = H;
    }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);
    return { ctx, w: rect.width, h: rect.height };
  }

  function drawWaveArray(ctx, w, h, minArr, maxArr, { color = '#73d8e8', accent = '#b9f3fb', ampRatio = 0.4, midRatio = 0.52, glow = true, alpha = 1, lineW = 1.2 } = {}) {
    const n = minArr.length;
    if (!n) return;
    let maxAbs = 0.01;
    for (let i = 0; i < n; i++) maxAbs = Math.max(maxAbs, Math.abs(minArr[i]), Math.abs(maxArr[i]));
    const mid = h * midRatio;
    const amp = h * ampRatio / maxAbs;
    const grad = ctx.createLinearGradient(0, 0, w, 0);
    grad.addColorStop(0, color);
    grad.addColorStop(0.5, accent);
    grad.addColorStop(1, color);
    ctx.save();
    ctx.globalAlpha = alpha;
    // glow pass
    if (glow) {
      ctx.globalAlpha = alpha * 0.22;
      ctx.strokeStyle = color;
      ctx.lineWidth = lineW * 3.2;
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const x = (i + 0.5) / n * w;
        ctx.moveTo(x, mid - maxArr[i] * amp);
        ctx.lineTo(x, mid - minArr[i] * amp);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = grad;
    ctx.lineWidth = lineW;
    ctx.beginPath();
    for (let i = 0; i < n; i++) {
      const x = (i + 0.5) / n * w;
      ctx.moveTo(x, mid - maxArr[i] * amp);
      ctx.lineTo(x, mid - minArr[i] * amp);
    }
    ctx.stroke();
    ctx.restore();
  }

  function drawCenterLine(ctx, w, h, midRatio = 0.52, alpha = 0.18) {
    ctx.save();
    ctx.strokeStyle = `rgba(115,216,232,${alpha})`;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, Math.round(h * midRatio) + 0.5);
    ctx.lineTo(w, Math.round(h * midRatio) + 0.5);
    ctx.stroke();
    ctx.restore();
  }

  /* ---------------- Hero waveform ---------------- */
  let heroW = 0, heroH = 0;
  function drawHeroWave() {
    const canvas = $('#waveHero');
    const f = fitCanvas(canvas);
    if (!f) return;
    const { ctx, w, h } = f;
    heroW = w; heroH = h;
    const mid = h * 0.62;
    const maxAbs = Math.max(...D.audio.wave_max.map(Math.abs), 0.01);
    const amp = h * 0.48 / maxAbs;
    // grid
    ctx.save();
    ctx.strokeStyle = 'rgba(115,216,232,0.07)';
    ctx.lineWidth = 1;
    for (let i = 1; i <= 3; i++) {
      const y = Math.round((h * i / 4)) + 0.5;
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
    ctx.restore();
    const n = D.audio.wave_max.length;
    const grad = ctx.createLinearGradient(0, mid - h * 0.45, 0, mid);
    grad.addColorStop(0, 'rgba(160,240,250,0.95)');
    grad.addColorStop(0.45, 'rgba(115,216,232,0.85)');
    grad.addColorStop(1, 'rgba(58,168,194,0.35)');
    ctx.save();
    ctx.strokeStyle = grad;
    ctx.lineCap = 'round';
    for (let i = 0; i < n; i++) {
      const x = (i + 0.5) / n * w;
      const hi = D.audio.wave_max[i] * amp;
      const lo = Math.abs(D.audio.wave_min[i]) * amp * 0.55;
      ctx.globalAlpha = 0.92;
      ctx.lineWidth = Math.max(1.2, w / n * 0.55);
      ctx.beginPath(); ctx.moveTo(x, mid); ctx.lineTo(x, mid - Math.max(0.6, hi)); ctx.stroke();
      ctx.globalAlpha = 0.26;
      ctx.beginPath(); ctx.moveTo(x, mid); ctx.lineTo(x, mid + Math.max(0.4, lo)); ctx.stroke();
    }
    ctx.restore();
    // baseline glow
    const bg = ctx.createLinearGradient(0, 0, w, 0);
    bg.addColorStop(0, 'rgba(115,216,232,0)');
    bg.addColorStop(0.2, 'rgba(115,216,232,0.45)');
    bg.addColorStop(0.8, 'rgba(115,216,232,0.45)');
    bg.addColorStop(1, 'rgba(115,216,232,0)');
    ctx.save(); ctx.strokeStyle = bg; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(0, mid + 0.5); ctx.lineTo(w, mid + 0.5); ctx.stroke(); ctx.restore();
    // playhead
    const p = Math.min(1, Math.max(0, (audio.currentTime || 0) / DUR));
    const x = p * w;
    ctx.save();
    ctx.strokeStyle = 'rgba(240,194,123,0.85)';
    ctx.lineWidth = 1.2;
    ctx.shadowColor = 'rgba(240,194,123,0.8)'; ctx.shadowBlur = 10;
    ctx.beginPath(); ctx.moveTo(x, 10); ctx.lineTo(x, h - 12); ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.fillStyle = '#f0c27b';
    [10, h - 12].forEach(y => { ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill(); });
    ctx.restore();
  }

  /* ---------------- Panel 0: full waveform & boundaries ---------------- */
  let p0AnimToken = 0;
  function drawPanel0(progress = 1) {
    const canvas = $('#waveFull');
    const f = fitCanvas(canvas);
    if (!f) return;
    const { ctx, w, h } = f;
    const mid = h * 0.5;
    // segment tint
    const segs = D.segments.slice(0, 8);
    segs.forEach((s, i) => {
      const x0 = s.start / DUR * w, x1 = s.end / DUR * w;
      ctx.fillStyle = i % 2 ? 'rgba(115,216,232,0.028)' : 'rgba(115,216,232,0.055)';
      ctx.fillRect(x0, 10, x1 - x0, h - 20);
      if (progress > 0.15) {
        ctx.save();
        ctx.fillStyle = 'rgba(115,216,232,0.42)';
        ctx.font = '700 15px "Microsoft YaHei UI", "Microsoft YaHei", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText(String(i + 1), (x0 + x1) / 2, 26);
        ctx.restore();
      }
    });
    drawCenterLine(ctx, w, h, 0.5, 0.2);
    drawWaveArray(ctx, w, h, D.audio.wave_min, D.audio.wave_max, {
      color: '#4eb8cf', accent: '#a6eef8', ampRatio: 0.37, midRatio: 0.5, glow: true, lineW: 1.15
    });
    // boundaries
    const bounds = D.segments.slice(0, 8).map(s => s.boundary);
    bounds.forEach((b, i) => {
      const local = Math.max(0, Math.min(1, progress * 8 - i));
      if (local <= 0) return;
      const x = b / DUR * w;
      ctx.save();
      ctx.globalAlpha = local;
      ctx.strokeStyle = 'rgba(240,194,123,0.68)';
      ctx.lineWidth = 1.1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(x, 14); ctx.lineTo(x, h - 26); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#f0c27b';
      ctx.shadowColor = 'rgba(240,194,123,0.8)'; ctx.shadowBlur = 8;
      [14, h - 26].forEach(y => { ctx.beginPath(); ctx.arc(x, y, 3.2, 0, Math.PI * 2); ctx.fill(); });
      ctx.shadowBlur = 0;
      ctx.font = '700 15px "Microsoft YaHei UI", "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(b.toFixed(2), Math.min(w - 26, Math.max(26, x)), h - 6);
      ctx.restore();
    });
    // playhead
    const ph = Math.min(1, Math.max(0, (audio.currentTime || 0) / DUR));
    if (ph > 0.001) {
      const x = ph * w;
      ctx.save();
      ctx.strokeStyle = 'rgba(255,255,255,0.8)';
      ctx.lineWidth = 1.2;
      ctx.shadowColor = '#73d8e8'; ctx.shadowBlur = 10;
      ctx.beginPath(); ctx.moveTo(x, 6); ctx.lineTo(x, h - 6); ctx.stroke();
      ctx.restore();
    }
  }

  function activatePanel0() {
    const row = $('#boundaryRow');
    row.innerHTML = D.segments.slice(0, 8).map((s, i) =>
      `<div class="boundary-chip" data-i="${i}"><b>${s.boundary.toFixed(2)}</b> 秒<small>第 ${i + 1} 段收尾</small></div>`
    ).join('');
    const chips = $$('.boundary-chip', row);
    const token = ++p0AnimToken;
    const start = performance.now();
    const durMs = 1500;
    function tick(now) {
      if (token !== p0AnimToken) return;
      const p = Math.min(1, (now - start) / durMs);
      drawPanel0(p);
      chips.forEach((c, i) => { if (p * 8 >= i + 0.35) c.classList.add('show'); });
      if (p < 1) activeRaf = requestAnimationFrame(tick);
      else { chips.forEach(c => c.classList.add('show')); drawPanel0(1); activeRaf = null; }
    }
    if (activeRaf) cancelAnimationFrame(activeRaf);
    activeRaf = requestAnimationFrame(tick);
    activePanelCleanup = () => { p0AnimToken++; };
  }

  /* ---------------- Panel 1: peak counting ---------------- */
  let peakAnimToken = 0;
  function drawPeakCanvas(canvasId, wave, peaks, color, accent, progress) {
    const canvas = document.getElementById(canvasId);
    const f = fitCanvas(canvas);
    if (!f) return;
    const { ctx, w, h } = f;
    drawCenterLine(ctx, w, h, 0.42, 0.16);
    const { t0, t1 } = wave;
    const n = wave.max.length;
    // custom narrow amplitude to leave space for dots below
    const mid = h * 0.42, amp = h * 0.28;
    let maxAbs = 0.01;
    for (let i = 0; i < n; i++) maxAbs = Math.max(maxAbs, Math.abs(wave.min[i]), Math.abs(wave.max[i]));
    const grad = ctx.createLinearGradient(0, 0, w, 0);
    grad.addColorStop(0, color); grad.addColorStop(0.5, accent); grad.addColorStop(1, color);
    ctx.save();
    ctx.strokeStyle = grad; ctx.lineWidth = 1.15;
    ctx.shadowColor = color; ctx.shadowBlur = 5;
    ctx.beginPath();
    for (let i = 0; i < n; i++) {
      const x = (i + 0.5) / n * w;
      ctx.moveTo(x, mid - wave.max[i] / maxAbs * amp * 0.92);
      ctx.lineTo(x, mid - wave.min[i] / maxAbs * amp * 0.92);
    }
    ctx.stroke();
    ctx.restore();
    // dots
    const dotY = h - 18;
    const shown = peaks.filter((_, i) => i < peaks.length * progress + 0.001).length;
    peaks.forEach((pt, i) => {
      if (i >= shown) return;
      const x = (pt - t0) / (t1 - t0) * w;
      ctx.save();
      ctx.strokeStyle = color; ctx.globalAlpha = 0.25; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, mid + amp * 0.8); ctx.lineTo(x, dotY - 6); ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.fillStyle = color;
      ctx.shadowColor = color; ctx.shadowBlur = 9;
      ctx.beginPath(); ctx.arc(x, dotY, 3.6, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    });
    // x-axis ticks
    ctx.save();
    ctx.fillStyle = 'rgba(200,220,238,0.75)';
    ctx.font = '700 14px "Microsoft YaHei UI", "Microsoft YaHei", sans-serif';
    ctx.fillText(t0.toFixed(2) + 's', 8, h - 6);
    ctx.textAlign = 'right';
    ctx.fillText(t1.toFixed(2) + 's', w - 8, h - 6);
    ctx.restore();
  }

  function activatePanel1() {
    const settings = D.seg3.settings;
    const token = ++peakAnimToken;
    const start = performance.now();
    const durMs = 1200;
    const count1 = $('#peakCount1'), count2 = $('#peakCount2');
    if (activeRaf) cancelAnimationFrame(activeRaf);
    function tick(now) {
      if (token !== peakAnimToken) return;
      const p = Math.min(1, (now - start) / durMs);
      drawPeakCanvas('wavePeak1', D.seg3.wave, settings[0].peaks, '#73d8e8', '#c2f5fc', p);
      drawPeakCanvas('wavePeak2', D.seg3.wave, settings[1].peaks, '#f0c27b', '#ffe4b8', p);
      count1.textContent = Math.round(settings[0].peaks.length * p);
      count2.textContent = Math.round(settings[1].peaks.length * p);
      if (p < 1) activeRaf = requestAnimationFrame(tick);
      else { activeRaf = null; }
    }
    activeRaf = requestAnimationFrame(tick);
    activePanelCleanup = () => { peakAnimToken++; };
  }

  /* ---------------- Panel 2: ABAB ending clicks ---------------- */
  function buildAbabCards() {
    const wrap = $('#ababCards');
    wrap.innerHTML = D.ending_hits.map((h, i) => `
      <div class="abab-card ${h.label === 'A' ? 'a' : 'b'}" data-i="${i}">
        <canvas id="ababCanvas${i}"></canvas>
        <div class="abab-card-meta"><span>${h.time.toFixed(3)} 秒</span><span class="abab-letter">${h.label}</span></div>
      </div>`).join('');
  }

  function drawClickWave(canvas, wave, color, accent) {
    const f = fitCanvas(canvas);
    if (!f) return;
    const { ctx, w, h } = f;
    drawCenterLine(ctx, w, h, 0.5, 0.12);
    drawWaveArray(ctx, w, h, wave.min, wave.max, {
      color, accent, ampRatio: 0.38, midRatio: 0.5, glow: true, lineW: 1.15
    });
  }

  function activatePanel2() {
    const cards = $$('.abab-card');
    const colors = [['#73d8e8', '#c2f5fc'], ['#f0c27b', '#ffe4b8'], ['#73d8e8', '#c2f5fc'], ['#f0c27b', '#ffe4b8']];
    panelTimers.push(setTimeout(() => {
      D.ending_hits.forEach((h, i) => {
        drawClickWave(document.getElementById('ababCanvas' + i), h.wave, colors[i][0], colors[i][1]);
      });
    }, 50));
    cards.forEach((c, i) => {
      panelTimers.push(setTimeout(() => {
        c.classList.add('show');
        const h = D.ending_hits[i];
        drawClickWave(document.getElementById('ababCanvas' + i), h.wave, colors[i][0], colors[i][1]);
      }, 100 + i * 150));
    });
  }

  /* ---------------- Panel 3: segment 5 repeats ---------------- */
  function buildSeg5() {
    const tokensWrap = $('#seg5Tokens');
    const { tokens } = D.seg5;
    const n = tokens.length;
    // Evenly spaced layout (10 tokens: group1 [0..3], gap, group2 [4..7], gap, group3 [8..9])
    const pos = [4, 12, 20, 28, 36, 44, 52, 60, 83, 92]; // percent
    tokensWrap.innerHTML = tokens.map((tk, i) => {
      const gold = tk.label === 'E' || tk.label === 'F' ? ' gold' : '';
      return `<div class="token${gold}" data-i="${i}" style="left:${pos[i]}%">${tk.label}</div>`;
    }).join('') + `
      <div class="token-bracket b1"><span>第一次</span></div>
      <div class="token-bracket b2"><span>第二次</span></div>
      <div class="token-bracket b3"><span>下一组开头</span></div>`;
    const brackets = $$('.token-bracket', tokensWrap);
    const ranges = [[pos[0] - 3.2, pos[3] + 3.2], [pos[4] - 3.2, pos[7] + 3.2], [pos[8] - 3.2, pos[9] + 3.2]];
    brackets.forEach((b, i) => {
      b.style.left = ranges[i][0] + '%';
      b.style.width = (ranges[i][1] - ranges[i][0]) + '%';
    });
  }

  function drawSeg5Backdrop() {
    const canvas = $('#waveSeg5');
    const f = fitCanvas(canvas);
    if (!f) return;
    const { ctx, w, h } = f;
    const { t0, t1, wave, tokens } = D.seg5;
    // grid
    ctx.save();
    ctx.strokeStyle = 'rgba(115,216,232,0.06)'; ctx.lineWidth = 1;
    for (let i = 1; i < 8; i++) {
      const x = Math.round(w * i / 8) + 0.5;
      ctx.beginPath(); ctx.moveTo(x, 8); ctx.lineTo(x, h - 8); ctx.stroke();
    }
    ctx.restore();
    drawCenterLine(ctx, w, h, 0.55, 0.16);
    drawWaveArray(ctx, w, h, wave.min, wave.max, {
      color: '#4eb8cf', accent: '#a6eef8', ampRatio: 0.35, midRatio: 0.55, glow: true, lineW: 1.2
    });
    // guide lines at token times (evenly placed faint guides)
    tokens.forEach((tk) => {
      const x = (tk.t - t0) / (t1 - t0) * w;
      ctx.save();
      ctx.strokeStyle = (tk.label === 'E' || tk.label === 'F') ? 'rgba(240,194,123,0.35)' : 'rgba(115,216,232,0.35)';
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, 10); ctx.lineTo(x, h - 10); ctx.stroke();
      ctx.restore();
    });
  }

  function activatePanel3() {
    drawSeg5Backdrop();
    const toks = $$('#seg5Tokens .token');
    const brs = $$('#seg5Tokens .token-bracket');
    toks.forEach((t, i) => {
      panelTimers.push(setTimeout(() => t.classList.add('show'), 120 + i * 130));
    });
    brs.forEach((b, i) => {
      panelTimers.push(setTimeout(() => b.classList.add('show'), 1500 + i * 250));
    });
  }

  /* ---------------- Panel 4: funnel & candidates ---------------- */
  const funnelData = () => [
    { name: '连续八句窗口', sub: '全部《全宋词》21,050 首', count: D.corpus.windows8, pct: 100 },
    { name: '第三句末尾 ABAB', sub: '两字母连敲两遍，如 QUQU / MOMO', count: D.corpus.s3_ends_xyxy, pct: 24 },
    { name: '+ 第五句 4 字母重复', sub: '如 CHENCHEN / QINGQING', count: D.corpus.s5_rep4, pct: 12 },
    { name: '+ 跨句同音节核对', sub: '≥3 字母音节复现，如 QING（情 / 清）', count: D.corpus.finalists, pct: 9 },
    { name: '唯一命中候选', sub: '柳永《雨霖铃 · 寒蝉凄切》', count: 1, pct: 5, target: true }
  ];

  function buildFunnel() {
    const el = $('#funnel');
    el.innerHTML = funnelData().map((r, i) => `
      <div class="funnel-row ${r.target ? 'target' : ''}" data-i="${i}">
        <div class="funnel-label"><b>${r.name}</b>${r.sub}</div>
        <div class="funnel-track"><div class="funnel-fill" style="width:0%"></div></div>
        <div class="funnel-count" data-count="${r.count}">0</div>
      </div>`).join('');
  }

  function animateNumber(el, to, duration = 900) {
    const start = performance.now();
    const token = (el._animToken = (el._animToken || 0) + 1);
    function tick(now) {
      if (el._animToken !== token) return;
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(to * eased).toLocaleString('en-US');
      if (p < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  function buildCandidates() {
    const el = $('#candidateList');
    el.innerHTML = D.corpus.candidates.map(c => `
      <div class="cand-item ${c.is_target ? 'target' : ''}" data-rank="${c.rank}">
        <button class="cand-row">
          <span class="cand-rank">${String(c.rank).padStart(2, '0')}</span>
          <span class="cand-title">${c.title}</span>
          <span class="cand-author">${c.author}</span>
          <span class="cand-pat">${c.pat3.toUpperCase()} · ${c.rep5.toUpperCase()}</span>
        </button>
        <div class="cand-detail">
          ${c.clauses.map((cl, i) => `<div><span style="color:var(--dim)">${i + 1}.</span> ${cl} <span class="cl">${c.pys[i]}</span></div>`).join('')}
          <div style="margin-top:4px">第三句尾重复：<span style="color:var(--cyan)">${c.pat3.toUpperCase()}</span> · 第五句叠音：<span style="color:var(--gold)">${c.rep5.toUpperCase()}</span> · 跨句同音：<span style="color:var(--muted)">${Object.keys(c.extra).join(' / ')}</span></div>
        </div>
      </div>`).join('');
    $$('.cand-item', el).forEach(item => {
      $('.cand-row', item).addEventListener('click', () => item.classList.toggle('open'));
    });
    if (DEMO_MODE) {
      const t = $('.cand-item.target', el);
      if (t) t.classList.add('open');
    }
  }

  function activatePanel4() {
    const rows = $$('.funnel-row');
    rows.forEach(r => {
      r.classList.remove('show');
      const fill = $('.funnel-fill', r);
      fill.style.width = '0%';
      const cnt = $('.funnel-count', r);
      cnt.textContent = '0';
    });
    const data = funnelData();
    rows.forEach((r, i) => {
      panelTimers.push(setTimeout(() => {
        r.classList.add('show');
        const fill = $('.funnel-fill', r);
        requestAnimationFrame(() => { requestAnimationFrame(() => { fill.style.width = data[i].pct + '%'; }); });
        animateNumber($('.funnel-count', r), data[i].count, 1000);
      }, 160 + i * 340));
    });
    // stagger candidate items
    const cands = $$('.cand-item');
    cands.forEach(c => c.style.opacity = '0');
    cands.forEach((c, i) => {
      panelTimers.push(setTimeout(() => { c.style.transition = 'opacity .35s'; c.style.opacity = '1'; }, 1200 + i * 35));
    });
  }

  /* ---------------- Panel 5: verify waves ---------------- */
  function drawVerifyWaves() {
    const map = [
      ['vwQiuQ', 'qiu_q', '#73d8e8', '#c2f5fc'], ['vwQu1', null, '#73d8e8', '#c2f5fc', 0], ['vwQu2', null, '#73d8e8', '#c2f5fc', 2],
      ['vwYuU', 'yu_u', '#73d8e8', '#c2f5fc'], ['vwQuU1', null, '#73d8e8', '#c2f5fc', 1], ['vwQuU2', null, '#73d8e8', '#c2f5fc', 3],
      ['vwLengE', 'leng_e', '#f0c27b', '#ffe4b8'], ['vwChenE1', 'chen_e1', '#f0c27b', '#ffe4b8'], ['vwChenE2', 'chen_e2', '#f0c27b', '#ffe4b8'],
      ['vwLengN', 'leng_n', '#f0c27b', '#ffe4b8'], ['vwChenN1', 'chen_n1', '#f0c27b', '#ffe4b8'], ['vwChenN2', 'chen_n2', '#f0c27b', '#ffe4b8']
    ];
    map.forEach(([id, key, color, accent, hitIdx]) => {
      const canvas = document.getElementById(id);
      if (!canvas) return;
      const wave = hitIdx !== undefined ? D.ending_hits[hitIdx].wave : D.ref_waves[key];
      drawClickWave(canvas, wave, color, accent);
    });
    drawWaveObjCanvas('waveQing1', D.ref_waves.qing_1, '#73d8e8', '#b9f3fb');
    drawWaveObjCanvas('waveQing2', D.ref_waves.qing_2, '#f0c27b', '#ffe4b8');
  }

  function drawWaveObjCanvas(id, wave, color, accent) {
    const canvas = document.getElementById(id);
    const f = fitCanvas(canvas);
    if (!f) return;
    const { ctx, w, h } = f;
    drawCenterLine(ctx, w, h, 0.5, 0.14);
    drawWaveArray(ctx, w, h, wave.min, wave.max, { color, accent, ampRatio: 0.38, midRatio: 0.5, glow: true, lineW: 1.1 });
  }

  /* ---------------- Panel 6: key count table ---------------- */
  function buildKeyTable() {
    const el = $('#keyTable');
    el.innerHTML = D.final_table.map((r, i) => {
      const left = r.est_lo / 28 * 100;
      const width = (r.est_hi - r.est_lo + 0.01) / 28 * 100;
      const dot = r.keys / 28 * 100;
      const grid = [0, 7, 14, 21, 28].map(v => `<div class="kt-gridline" style="left:${v / 28 * 100}%"></div>`).join('');
      return `<div class="kt-row" data-i="${i}">
        <div class="kt-zh">${r.zh}<small>${r.py}</small></div>
        <div class="kt-est">${r.est_lo}–${r.est_hi} 键</div>
        <div class="kt-scale">
          ${grid}
          <div class="kt-bar-bg" style="position:absolute;left:0;right:0;top:12px;height:2px;background:rgba(115,216,232,0.08)"></div>
          <div class="kt-range" style="left:${left}%;width:${Math.max(width, 2.5)}%"></div>
          <div class="kt-dot" style="left:${dot}%"></div>
        </div>
        <div class="kt-keys ${r.in_range ? '' : 'out'}">${r.keys}</div>
      </div>`;
    }).join('');
  }

  function activatePanel6() {
    const rows = $$('.kt-row');
    rows.forEach((r, i) => {
      r.classList.remove('show');
      panelTimers.push(setTimeout(() => r.classList.add('show'), 80 + i * 110));
    });
  }

  /* ---------------- Panel 7: poem reveal ---------------- */
  function buildPoem() {
    const el = $('#poemLines');
    const hls = [...D.final_poem.highlight].sort((a, b) => b.length - a.length);
    const wrap = s => {
      let html = s;
      hls.forEach(h => {
        if (html.includes(h)) {
          const cls = (h === '念去去' || h === '冷落清秋节') ? 'hl key' : 'hl';
          html = html.replace(h, `<span class="${cls}">${h}</span>`);
        }
      });
      return html;
    };
    el.innerHTML = D.final_poem.stanzas.map(s => `<div class="poem-line">${wrap(s)}</div>`).join('');
  }

  function activatePanel7() {
    const lines = $$('.poem-line');
    lines.forEach((l, i) => {
      l.classList.remove('show');
      panelTimers.push(setTimeout(() => l.classList.add('show'), 150 + i * 230));
    });
  }

  /* ---------------- Step management ---------------- */
  const stepMeta = [
    { cap: '原声波形与八处收尾声断句', demo: '真实 28.51 秒机械键盘原声：先找到 8 处收尾声，把录音切成八小段' },
    { cap: '第三段峰数估计：13～16 个峰 → 7～8 键', demo: '用两组阈值参数真实运行 find_peaks：第三段 6.16–7.20 秒得到 13 与 16 个峰' },
    { cap: '第三段末尾：四声重复型 A B · A B', demo: '6.700 / 6.794 / 6.931 / 7.028 秒四声敲击间隔只差 3 毫秒 → ABAB → QU QU' },
    { cap: '第五段的四次重复与下一组开头', demo: '暮霭沉沉楚天阔：CHEN · CHEN · CHU，前两下又响了第三次' },
    { cap: '全宋词 21,050 首 → 147,663 → 633 → 16 → 12 → 1', demo: '真实下载 8.86 MB 全宋词语料，逐层过滤 147,663 组连续八句窗口，命中柳永《雨霖铃》' },
    { cap: '同音字与参照字交叉核对', demo: '借「秋 / 语 / 冷」核对两次「去」与两次「沉」，并检验「多情 / 清秋」同音 QING' },
    { cap: '八句全拼键数与录音估计对照', demo: '5 句落在估计区间内，其余 3 句离边界仅差 1～2 键' },
    { cap: '最终揭晓：北宋 · 柳永《雨霖铃》', demo: '从 28.5 秒键盘噪声到 900 年前的词句——完整闭环' }
  ];

  function clearPanelTimers() {
    panelTimers.forEach(t => clearTimeout(t));
    panelTimers = [];
    if (activePanelCleanup) { activePanelCleanup(); activePanelCleanup = null; }
    if (activeRaf) { cancelAnimationFrame(activeRaf); activeRaf = null; }
  }

  function showPanel(i, { fromDemo = false } = {}) {
    i = (i + 8) % 8;
    currentStep = i;
    clearPanelTimers();
    $$('.step-tab').forEach(t => t.classList.toggle('active', +t.dataset.step === i));
    $$('.panel').forEach(p => p.classList.toggle('active', +p.dataset.panel === i));
    $('#stageEyebrow').textContent = `STEP 0${i + 1} / 08`;
    $('#stageCaption').textContent = stepMeta[i].cap;
    $$('#stageDots i').forEach((d, k) => d.classList.toggle('on', k <= i));
    if ($('#demoCaption')) $('#demoCaption').innerHTML = `<b>STEP 0${i + 1} / 08</b> · ${stepMeta[i].demo}`;
    if ($('#demoStepLabel')) $('#demoStepLabel').textContent = `STEP 0${i + 1} / 08`;
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        if (i === 0) activatePanel0();
        else if (i === 1) activatePanel1();
        else if (i === 2) activatePanel2();
        else if (i === 3) activatePanel3();
        else if (i === 4) activatePanel4();
        else if (i === 5) drawVerifyWaves();
        else if (i === 6) activatePanel6();
        else if (i === 7) activatePanel7();
      });
    });
  }

  /* ---------------- Audio ---------------- */
  function setPlayIcons(playing) {
    const t = playing ? '❚❚' : '▶';
    ['heroPlayBtn', 'panelPlayBtn'].forEach(id => { const el = document.getElementById(id); if (el) el.textContent = t; });
  }
  function togglePlay(fromStart = false) {
    if (fromStart) audio.currentTime = 0;
    if (audio.paused) {
      if (audio.currentTime >= DUR - 0.05) audio.currentTime = 0;
      audio.play().catch(() => {});
    } else audio.pause();
  }
  function syncTimeUI() {
    const t = Math.min(DUR, audio.currentTime || 0).toFixed(2);
    const h = $('#heroTime'), p = $('#panelTime');
    if (h) h.textContent = t;
    if (p) p.textContent = t;
  }
  audio.addEventListener('play', () => {
    setPlayIcons(true);
    requestAnimationFrame(function loop() {
      if (audio.paused) return;
      drawHeroWave();
      if (currentStep === 0) drawPanel0(Math.min(1, audio.currentTime / 1.5) < 1 ? Math.min(1, audio.currentTime / 1.5) : 1);
      syncTimeUI();
      requestAnimationFrame(loop);
    });
  });
  audio.addEventListener('pause', () => { setPlayIcons(false); syncTimeUI(); drawHeroWave(); });
  audio.addEventListener('ended', () => { setPlayIcons(false); syncTimeUI(); drawHeroWave(); });
  audio.addEventListener('timeupdate', syncTimeUI);

  /* ---------------- Hero interaction ---------------- */
  function initHero() {
    const c = $('#waveHero');
    if (!c) return;
    $('#heroPlayBtn')?.addEventListener('click', () => togglePlay());
    c.addEventListener('click', e => {
      const rect = c.getBoundingClientRect();
      const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
      audio.currentTime = ratio * DUR;
      syncTimeUI(); drawHeroWave();
      if (audio.paused) togglePlay();
    });
    requestAnimationFrame(drawHeroWave);
  }

  /* ---------------- Workbench controls ---------------- */
  function initWorkbench() {
    // dots
    const dots = $('#stageDots');
    dots.innerHTML = Array.from({ length: 8 }, () => '<i></i>').join('');
    $$('.step-tab').forEach(btn => btn.addEventListener('click', () => {
      stopAutoTour();
      $('#demoOutro')?.classList.remove('show');
      showPanel(+btn.dataset.step);
    }));
    $('#prevBtn').addEventListener('click', () => { stopAutoTour(); showPanel(currentStep - 1); });
    $('#nextBtn').addEventListener('click', () => { stopAutoTour(); showPanel(currentStep + 1); });
    $('#autoBtn').addEventListener('click', () => {
      if (autoTour) { stopAutoTour(); } else startAutoTour();
    });
    $('#replayBtn')?.addEventListener('click', () => { togglePlay(true); });
    $('#panelPlayBtn')?.addEventListener('click', () => togglePlay());

    // canvas click on panel 0
    const wf = $('#waveFull');
    wf.addEventListener('click', e => {
      const rect = wf.getBoundingClientRect();
      const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
      audio.currentTime = ratio * DUR;
      syncTimeUI(); drawPanel0(1);
      if (audio.paused) togglePlay();
    });

    buildAbabCards();
    buildSeg5();
    buildFunnel();
    buildCandidates();
    buildKeyTable();
    buildPoem();
    showPanel(0);
    window.addEventListener('resize', debounce(() => {
      drawHeroWave();
      if (currentStep === 0) drawPanel0(1);
      else if (currentStep === 1) {
        drawPeakCanvas('wavePeak1', D.seg3.wave, D.seg3.settings[0].peaks, '#73d8e8', '#c2f5fc', 1);
        drawPeakCanvas('wavePeak2', D.seg3.wave, D.seg3.settings[1].peaks, '#f0c27b', '#ffe4b8', 1);
      } else if (currentStep === 2) {
        const colors = [['#73d8e8', '#c2f5fc'], ['#f0c27b', '#ffe4b8'], ['#73d8e8', '#c2f5fc'], ['#f0c27b', '#ffe4b8']];
        D.ending_hits.forEach((h, i) => drawClickWave(document.getElementById('ababCanvas' + i), h.wave, colors[i][0], colors[i][1]));
      } else if (currentStep === 3) drawSeg5Backdrop();
      else if (currentStep === 5) drawVerifyWaves();
    }, 160));
  }

  function startAutoTour() {
    const btn = $('#autoBtn');
    btn.classList.add('playing'); btn.textContent = '❚❚ 暂停放映';
    if (currentStep === 7) showPanel(0);
    autoTour = setInterval(() => {
      if (currentStep >= 7) { stopAutoTour(); return; }
      showPanel(currentStep + 1);
    }, 6200);
  }
  function stopAutoTour() {
    if (autoTour) { clearInterval(autoTour); autoTour = null; }
    const btn = $('#autoBtn');
    if (btn) { btn.classList.remove('playing'); btn.textContent = '▶ 自动放映'; }
  }

  function debounce(fn, ms) {
    let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
  }

  /* ---------------- Process section: timeline + terminal ---------------- */
  function initProcess() {
    const items = $$('.tl-item');
    let tlIdx = 0;
    setInterval(() => {
      if (DEMO_MODE) return;
      items.forEach((it, i) => it.classList.toggle('active', i === tlIdx));
      tlIdx = (tlIdx + 1) % items.length;
    }, 2100);

    const term = $('#termBody');
    let logIdx = 0;
    function renderTerminal() {
      const logs = D.work_log.slice(0, logIdx);
      term.innerHTML = logs.map(l => `
        <div class="tl-log">
          <div><span class="prompt">agent@local:~$</span> <span class="cmd">${escapeHtml(l.cmd)}</span></div>
          <span class="out ok">→ ${escapeHtml(l.out)}</span>
        </div>`).join('') + `<div><span class="prompt">agent@local:~$</span> <span class="cursor-blink"></span></div>`;
      term.scrollTop = term.scrollHeight;
    }
    function stepTerminal() {
      if (DEMO_MODE) return;
      logIdx++;
      if (logIdx > D.work_log.length) logIdx = 1;
      renderTerminal();
    }
    // start with first 2 logs
    logIdx = 2; renderTerminal();
    setInterval(stepTerminal, 1700);
    $('#process')?.addEventListener('click', () => {
      // advance extra on click
      stepTerminal();
    });
  }
  function escapeHtml(s) { return String(s).replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m])); }

  /* ---------------- Video fallback ---------------- */
  function initVideo() {
    const v = $('#demoVideo');
    if (!v) return;
    v.addEventListener('error', () => {
      const inner = v.parentElement;
      inner.innerHTML = `<div style="display:grid;place-items:center;height:100%;color:var(--muted);font-size:14px;text-align:center;padding:30px;">
        <div><div style="font-size:34px;margin-bottom:8px;">🎬</div>演示视频 <code>demo.mp4</code> 正在生成中<br><span style="color:var(--dim);font-size:12px">可直接打开同目录下的 demo.mp4 或使用下方交互分析</span></div>
      </div>`;
    });
  }

  /* ---------------- Demo mode (?demo=1) ---------------- */
  function runDemo() {
    document.body.classList.add('demo-mode');
    window.__showPanel = showPanel;
    if (new URLSearchParams(location.search).has('nostart')) {
      showPanel(0, { fromDemo: true });
      return;
    }
    const cfg = window.DEMO_SCHEDULE || {};
    const schedule = cfg.steps || [
      { step: 0, dur: 12000, audio: { at: 400, from: 0, rate: 1, dur: 6200 } },
      { step: 1, dur: 10000, audio: { at: 300, from: 5.94, rate: 1, dur: 1600 } },
      { step: 2, dur: 13000, audio: { at: 300, from: 6.28, rate: 0.55, dur: 2500 } },
      { step: 3, dur: 14000, audio: { at: 300, from: 11.05, rate: 0.55, dur: 3000 } },
      { step: 4, dur: 10000 },
      { step: 5, dur: 17000 },
      { step: 6, dur: 13000 },
      { step: 7, dur: 14000, audio: { at: 400, from: 14.25, rate: 1, dur: 8500 } }
    ];
    const outroDur = cfg.outroDur || 11000;
    const total = schedule.reduce((s, x) => s + x.dur, 0) + outroDur;
    const t0 = performance.now();
    const bar = $('#demoBar'), clock = $('#demoClock');
    let idx = 0;
    let audioPauseTimer = null;

    function playSlice(slice) {
      if (audioPauseTimer) { clearTimeout(audioPauseTimer); audioPauseTimer = null; }
      try { audio.pause(); } catch (e) {}
      if (!slice) return;
      audio.playbackRate = slice.rate || 1;
      const doPlay = () => {
        try {
          audio.currentTime = slice.from || 0;
          audio.play().catch(() => {});
        } catch (e) {}
        audioPauseTimer = setTimeout(() => {
          try { audio.pause(); audio.playbackRate = 1; } catch (e) {}
          audioPauseTimer = null;
        }, slice.dur || 2000);
      };
      if (audio.readyState >= 1) doPlay();
      else audio.addEventListener('loadedmetadata', doPlay, { once: true });
    }

    function streamOutroLogs() {
      const el = $('#outroTerm');
      if (!el) return;
      const logs = D.work_log;
      let li = 0;
      el.innerHTML = `<div><span class="prompt">agent@local:~$</span> <span class="cursor-blink"></span></div>`;
      const timer = setInterval(() => {
        if (li >= logs.length) { clearInterval(timer); return; }
        const l = logs[li++];
        el.innerHTML = logs.slice(0, li).map(x => `
          <div class="tl-log">
            <div><span class="prompt">agent@local:~$</span> <span class="cmd">${escapeHtml(x.cmd)}</span></div>
            <span class="out ok">→ ${escapeHtml(x.out)}</span>
          </div>`).join('') + `<div><span class="prompt">agent@local:~$</span> <span class="cursor-blink"></span></div>`;
        el.scrollTop = el.scrollHeight;
      }, 480);
    }

    function nextStep() {
      if (idx < schedule.length) {
        const cur = schedule[idx];
        console.log('[DEMO] step ' + cur.step + ' @' + Math.round(performance.now()));
        showPanel(cur.step, { fromDemo: true });
        if (cur.audio) {
          setTimeout(() => playSlice(cur.audio), cur.audio.at);
        }
        idx++;
        setTimeout(nextStep, cur.dur);
      } else {
        try { audio.pause(); } catch (e) {}
        console.log('[DEMO] outro @' + Math.round(performance.now()));
        $('#demoOutro').classList.add('show');
        streamOutroLogs();
        setTimeout(() => {
          window.__DEMO_DONE = true;
          console.log('[DEMO] done @' + Math.round(performance.now()));
          document.title = 'DEMO_DONE';
        }, outroDur - 400);
      }
    }
    function tickProgress(now) {
      const el = now - t0;
      const p = Math.min(1, el / total);
      if (bar) bar.style.width = (p * 100).toFixed(2) + '%';
      const sec = Math.floor(el / 1000);
      if (clock) clock.textContent = `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(sec % 60).padStart(2, '0')}`;
      if (p < 1) requestAnimationFrame(tickProgress);
    }
    console.log('[DEMO] start @0');
    requestAnimationFrame(tickProgress);
    showPanel(0, { fromDemo: true });
    setTimeout(nextStep, 50);
  }

  /* ---------------- Init ---------------- */
  document.addEventListener('DOMContentLoaded', () => {
    initHero();
    initWorkbench();
    initProcess();
    initVideo();
    if (DEMO_MODE) runDemo();
  });
})();
