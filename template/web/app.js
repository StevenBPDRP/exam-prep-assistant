/* 备考小助手 — local single-page app */
const META = window.APP_META || {};
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const app = $('#app');
const overlay = $('#overlay');
const drawer = $('#drawer');
const modal = $('#modal');
let STATUS = null;
let TOPICS = [];

marked.setOptions({ breaks: true, gfm: true });

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function slugify(t) {
  return String(t || '').trim().toLowerCase().replace(/[^\p{L}\p{N}_\- ]/gu, '').replace(/\s+/g, '-');
}
function renderMath(el) {
  try {
    renderMathInElement(el, {
      delimiters: [
        {left:'$$', right:'$$', display:true},
        {left:'$', right:'$', display:false},
        {left:'\\(', right:'\\)', display:false},
        {left:'\\[', right:'\\]', display:true},
      ],
      throwOnError: false,
    });
  } catch (_) {}
}
const BLOCKED_HTML = 'script,iframe,object,embed,form,meta,link,base,style';
const URL_ATTRS = new Set(['href','src','xlink:href','action','formaction']);
function safeUrl(value) {
  const s = String(value || '').trim();
  if (!s) return '';
  if (/^data:image\/(?:png|jpe?g|gif|webp);/i.test(s)) return s;
  if (/^[a-z][a-z0-9+.-]*:/i.test(s) && !/^(https?:|mailto:)/i.test(s)) return '';
  return s;
}
function sanitizeHtml(root) {
  root.querySelectorAll(BLOCKED_HTML).forEach(el => el.remove());
  root.querySelectorAll('*').forEach(el => {
    for (const attr of [...el.attributes]) {
      const name = attr.name.toLowerCase();
      if (name.startsWith('on') || name === 'srcdoc') el.removeAttribute(attr.name);
      else if (URL_ATTRS.has(name)) {
        const u = safeUrl(attr.value);
        if (!u) el.removeAttribute(attr.name);
        else if (u !== attr.value) el.setAttribute(attr.name, u);
      }
    }
  });
}
function md(text) {
  const div = document.createElement('div');
  const D = '\uE000';
  const src = String(text || '').replace(/\$(?=\s?\d)/g, D);
  try { div.innerHTML = marked.parse(src); } catch (_) { div.innerHTML = `<p>${esc(text)}</p>`; }
  sanitizeHtml(div);
  div.querySelectorAll('h1,h2,h3,h4').forEach(h => { if (!h.id) h.id = slugify(h.textContent); });
  div.querySelectorAll('a[href^="http"]').forEach(a => { a.target = '_blank'; a.rel = 'noopener noreferrer'; });
  renderMath(div);
  const w = document.createTreeWalker(div, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) if (n.nodeValue.includes(D)) n.nodeValue = n.nodeValue.split(D).join('$');
  return div.innerHTML;
}
function rich(text) {
  const div = document.createElement('div');
  div.innerHTML = esc(text).replace(/\n/g, '<br>');
  renderMath(div);
  return div.innerHTML;
}
function toast(message, type = '') {
  const t = $('#toast');
  t.textContent = message;
  t.className = `toast ${type}`;
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add('hidden'), 3600);
}
async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) {
    let detail = '';
    try { const j = await res.json(); detail = j.detail || ''; } catch (_) {}
    throw new Error(detail || `请求失败（${res.status}）`);
  }
  return res.json();
}
const post = (path, body = {}) => api(path, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});

function openOverlay() { overlay.classList.remove('hidden'); overlay.setAttribute('aria-hidden','false'); }
function closeDrawer() {
  drawer.classList.add('hidden');
  drawer.innerHTML = '';
  if (modal.classList.contains('hidden')) { overlay.classList.add('hidden'); overlay.setAttribute('aria-hidden','true'); }
}
function closeModal() {
  modal.classList.add('hidden');
  modal.innerHTML = '';
  if (drawer.classList.contains('hidden')) { overlay.classList.add('hidden'); overlay.setAttribute('aria-hidden','true'); }
}
function openDrawer(html) {
  drawer.innerHTML = html;
  drawer.classList.remove('hidden');
  openOverlay();
  document.body.classList.add('drawer-open');
  $('#drawerClose')?.focus();
}
function openModal(html, narrow = false) {
  modal.className = 'modal' + (narrow ? ' narrow' : '');
  modal.innerHTML = html;
  modal.classList.remove('hidden');
  openOverlay();
}
overlay.addEventListener('click', () => { closeDrawer(); closeModal(); document.body.classList.remove('drawer-open'); });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') { closeDrawer(); closeModal(); document.body.classList.remove('drawer-open'); }
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && location.hash.startsWith('#/practice') && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName) && modal.classList.contains('hidden') && drawer.classList.contains('hidden')) {
    if (e.key === 'ArrowLeft') goQuestion(-1);
    else goQuestion(1);
  }
});

function setActiveNav(view) {
  $$('.main-nav a').forEach(a => a.classList.toggle('active', a.dataset.nav === view));
}
function refreshStatus() {
  if (!STATUS) return;
  const dot = $('.status-dot', $('#systemStatus'));
  const txt = $('#systemStatus').lastElementChild;
  dot.className = 'status-dot ' + (STATUS.bank_ready ? 'ok' : 'bad');
  const bits = [];
  bits.push(`题库 ${STATUS.questions} 题`);
  bits.push(`笔记 ${STATUS.knowledge_docs} 章`);
  bits.push(STATUS.ai ? `AI 可选已连接` : `AI 可选未连接`);
  txt.textContent = bits.join(' · ');
}
function route() {
  const raw = location.hash || '#/practice';
  const [pathPart, queryPart] = raw.slice(2).split('?');
  const view = (pathPart || 'practice').split('/')[0] || 'practice';
  const params = new URLSearchParams(queryPart || '');
  closeDrawer(); closeModal(); document.body.classList.remove('drawer-open');
  setActiveNav(view);
  if (view === 'wrong') loadWrong(params);
  else if (view === 'knowledge') loadKnowledge(params);
  else loadPractice(params);
}

window.addEventListener('hashchange', route);

/* ---------------- practice ---------------- */
const P = {catalog: [], counts: {}, tag: 'all', mode: 'all', search: '', random: false, qid: null, detail: null, selected: [], result: null, retrying: false, busy: false};

function practiceHash(qid = P.qid) {
  const q = new URLSearchParams();
  if (P.tag !== 'all') q.set('tag', P.tag);
  if (P.mode !== 'all') q.set('mode', P.mode);
  if (P.search) q.set('search', P.search);
  if (P.random) q.set('random', '1');
  if (qid) q.set('q', qid);
  return `#/practice?${q.toString()}`;
}

async function loadPractice(params) {
  P.tag = params.get('tag') || 'all';
  P.mode = params.get('mode') || 'all';
  P.search = params.get('search') || '';
  P.random = params.get('random') === '1';
  app.innerHTML = `<div class="practice-layout">
    <aside class="question-rail" id="rail"><div class="rail-block"><div class="rail-kicker">SETUP / 练习范围</div><div class="rail-title">正在读取题库…</div></div></aside>
    <section id="qarea"><div class="empty-state"><span class="spinner"></span><strong>加载题库</strong><p>题库较大，首次打开会读取本地索引。</p></div></section>
  </div>`;
  try {
    await loadCatalog();
    renderRail();
    const wanted = params.get('q');
    let target = wanted && P.catalog.some(x => x.id === wanted) ? wanted : null;
    if (!target) target = P.catalog.find(x => !x.attempted)?.id || P.catalog[0]?.id;
    if (target) await loadQuestion(target, true);
    else renderPracticeEmpty();
  } catch (e) {
    $('#qarea').innerHTML = `<div class="empty-state"><strong>题库没有加载</strong><p>${esc(e.message)}</p></div>`;
  }
}

async function loadCatalog() {
  const q = new URLSearchParams({tag:P.tag, mode:P.mode, search:P.search, random_order:String(P.random)});
  const data = await api('/api/catalog?' + q.toString());
  P.catalog = data.items;
  P.counts = data.counts;
}

function renderRail() {
  const rail = $('#rail');
  if (!rail) return;
  const answered = P.catalog.filter(x => x.attempted).length;
  const correct = P.catalog.filter(x => x.correct).length;
  const progress = P.catalog.length ? Math.round(answered / P.catalog.length * 100) : 0;
  const pos = P.catalog.findIndex(x => x.id === P.qid);
  const topicOptions = [`<option value="all">全部知识点</option>`, ...TOPICS.filter(t => t.id !== 'general').map(t => `<option value="${t.id}" ${P.tag===t.id?'selected':''}>${esc(t.label)}</option>`)].join('');
  const body = `<div class="rail-body">
  <div class="rail-block">
    <div class="rail-kicker">SETUP / 练习范围</div>
    <div class="rail-title">选择题组</div>
    <div class="mode-tabs" aria-label="题目筛选">
      ${modeButton('all','全部',P.counts.all)}
      ${modeButton('unseen','未做',P.counts.unseen)}
      ${modeButton('wrong','错题',P.counts.wrong)}
      ${modeButton('favorite','收藏',P.counts.favorite)}
    </div>
    <label class="field-label" for="tagSelect">知识点</label>
    <select id="tagSelect">${topicOptions}</select>
    <div class="search-pair">
      <input id="searchInput" type="search" placeholder="搜索题干或选项" value="${esc(P.search)}">
      <button class="icon-btn ${P.random?'active':''}" id="randomBtn" title="随机顺序" aria-label="随机顺序">↝</button>
    </div>
  </div>
  <div class="rail-stats">
    <div><b>${answered}</b><span>已答</span></div>
    <div><b>${correct}</b><span>正确</span></div>
    <div><b>${Math.max(0,P.catalog.length-answered)}</b><span>未答</span></div>
  </div>
  <div class="rail-block">
    <div class="progress-track"><i style="width:${progress}%"></i></div>
    <div class="progress-copy">当前范围已完成 ${progress}%${pos >= 0 ? ` · 第 ${pos+1} / ${P.catalog.length} 题` : ''}</div>
    <button class="btn ghost block" id="sheetBtn" style="margin-top:13px">打开答题卡</button>
    <div class="rail-tip">进度和错题只保存在本机。键盘 ← / → 可切换题目。</div>
  </div>
  </div>`;
  if (document.documentElement.dataset.layout === 'mobile') {
    const modeName = {all:'全部', unseen:'未做', wrong:'错题', favorite:'收藏'}[P.mode] || '全部';
    rail.innerHTML = `<details class="rail-fold">
      <summary class="rail-fold-head">
        <span class="rail-fold-main">${modeName} · ${P.catalog.length} 题</span>
        <span class="rail-fold-meta">已答 ${answered} · ${progress}%</span>
        <span class="rail-fold-cue" aria-hidden="true"></span>
      </summary>
      ${body}
    </details>`;
  } else {
    rail.innerHTML = body;
  }
  $('#tagSelect').onchange = e => { location.hash = practiceHashWith({tag:e.target.value, q:null}); };
  $$('#rail [data-mode]').forEach(b => b.onclick = () => { location.hash = practiceHashWith({mode:b.dataset.mode, q:null}); });
  $('#searchInput').onkeydown = e => { if (e.key === 'Enter') location.hash = practiceHashWith({search:e.target.value.trim(), q:null}); };
  $('#randomBtn').onclick = () => { location.hash = practiceHashWith({random:!P.random, q:null}); };
  $('#sheetBtn').onclick = openAnswerSheet;
}
function modeButton(mode, label, count) {
  return `<button type="button" data-mode="${mode}" class="${P.mode===mode?'active':''}">${label}<br><span style="font-size:10px;opacity:.78">${count ?? 0}</span></button>`;
}
function practiceHashWith(change) {
  const s = {tag:P.tag, mode:P.mode, search:P.search, random:P.random, q:P.qid, ...change};
  const q = new URLSearchParams();
  if (s.tag !== 'all') q.set('tag', s.tag);
  if (s.mode !== 'all') q.set('mode', s.mode);
  if (s.search) q.set('search', s.search);
  if (s.random) q.set('random', '1');
  if (s.q) q.set('q', s.q);
  return `#/practice?${q.toString()}`;
}

async function loadQuestion(qid, replaceHash = true) {
  P.qid = qid;
  P.busy = false;
  if (replaceHash) history.replaceState(null, '', practiceHashWith({q:qid}));
  const area = $('#qarea');
  if (area) area.innerHTML = `<div class="empty-state"><span class="spinner"></span><strong>读取题目</strong></div>`;
  try {
    const q = await api('/api/questions/' + encodeURIComponent(qid));
    P.detail = q;
    P.selected = q.last_attempt?.selected ? [...q.last_attempt.selected] : [];
    P.result = q.last_attempt ? {
      correct: q.last_attempt.correct,
      selected: [...q.last_attempt.selected],
      answer: q.answer,
      explanation: q.explanation,
    } : null;
    P.retrying = false;
    renderQuestion();
    updateRailProgress();
  } catch (e) {
    if (area) area.innerHTML = `<div class="empty-state"><strong>题目读取失败</strong><p>${esc(e.message)}</p></div>`;
  }
}

function updateRailProgress() {
  const rail = $('#rail');
  if (!rail || !P.catalog.length) return;
  // Re-rendering the rail keeps the progress and filtered counts in sync without a network call.
  renderRail();
}

function renderQuestion() {
  const q = P.detail;
  const area = $('#qarea');
  if (!q || !area) return;
  const idx = P.catalog.findIndex(x => x.id === q.id);
  const reviewing = !!P.result && !P.retrying;
  const selected = new Set(P.selected);
  const correct = new Set(q.answer);
  const optionsHtml = q.options.map(o => {
    const on = selected.has(o.key);
    let cls = on ? 'selected' : '';
    if (reviewing) {
      if (correct.has(o.key)) cls = 'correct';
      else if (on) cls = 'wrong';
      cls += ' review';
    }
    return `<button type="button" class="option ${cls}" data-key="${esc(o.key)}" ${reviewing?'aria-disabled="true"':''}>
      <span class="option-key">${esc(o.key)}</span><span class="option-text">${rich(o.text)}</span>
    </button>`;
  }).join('');
  const typeLabel = q.type === 'multiple' ? '多选题' : '单选题';
  const primaryLabel = q.topic_label || '综合应用';
  const otherTags = q.tag_labels?.filter(x => x !== primaryLabel) || [];
  let verdictHtml = '';
  if (reviewing) {
    verdictHtml = `<div class="verdict ${P.result.correct ? 'ok' : 'bad'}">
      <div class="verdict-head"><strong>${P.result.correct ? '回答正确' : '回答错误，已自动加入错题本'}</strong>
      <span class="answer-key">正确答案：<b>${q.answer.join('、')}</b></span></div>
      <div class="explanation">${q.explanation ? rich(q.explanation) : '<span class="muted">暂无解析</span>'}</div>
    </div>`;
  }
  const actionHtml = reviewing
    ? `<button class="btn ghost" id="retryBtn">重新作答</button>
       <button class="btn" id="nextBtn" ${idx < 0 || idx >= P.catalog.length - 1 ? 'disabled' : ''}>下一题</button>`
    : `<span class="answer-hint">${q.type === 'multiple' ? '请选择所有正确选项后提交' : '选择一个答案后提交'}</span>
       <button class="btn" id="submitBtn" ${P.busy?'disabled':''}>${P.busy?'<span class="spinner"></span>提交中':'提交答案'}</button>`;
  area.innerHTML = `<div class="notice-bar" id="sourceNotice">${q.source_pages?.length ? '本题来自原始 PDF 截图，若题干里有图表或 OCR 漏字，可打开原题截图核对。' : ''}</div>
    <article class="question-sheet">
      <header class="question-top">
        <div>
          <div class="question-idline">
            <span class="question-number">${String(q.number).padStart(3,'0')}</span>
            <span class="type-badge">${typeLabel}</span>
            <span class="topic-badge">${esc(primaryLabel)}</span>
            ${otherTags.map(t => `<span class="topic-badge">${esc(t)}</span>`).join('')}
            ${q.needs_review ? `<span class="topic-badge" style="color:var(--amber);border-color:var(--amber-line);background:var(--amber-soft)">待校对</span>` : ''}
          </div>
        </div>
        <div class="question-top-actions">
          ${q.source_pages?.length ? `<button class="btn quiet small" id="sourceBtn">原题截图</button>` : ''}
          <button class="icon-btn ${q.favorite?'active':''}" id="favBtn" title="${q.favorite?'取消收藏':'收藏题目'}" aria-label="收藏题目">${q.favorite?'★':'☆'}</button>
        </div>
      </header>
      <div class="question-body">
        <div class="stem">${rich(q.stem)}</div>
        <div class="options" id="options">${optionsHtml}</div>
        <div class="answer-actions">${actionHtml}</div>
        ${verdictHtml}
      </div>
      <footer class="question-foot">
        <span class="position">${idx >= 0 ? `第 ${idx+1} / ${P.catalog.length} 题` : `题库第 ${q.number} 题`}</span>
        <div class="foot-nav">
          <button class="btn quiet small" id="prevBtn" ${idx <= 0 ? 'disabled' : ''}>← 上一题</button>
          <button class="btn quiet small" id="nextFootBtn" ${idx < 0 || idx >= P.catalog.length - 1 ? 'disabled' : ''}>下一题 →</button>
        </div>
      </footer>
    </article>`;
  if (!$('#sourceNotice').textContent.trim() && !q.source_pages?.length) $('#sourceNotice').remove();
  $$('#options .option').forEach(btn => btn.onclick = () => toggleOption(btn.dataset.key));
  $('#submitBtn')?.addEventListener('click', submitAnswer);
  $('#retryBtn')?.addEventListener('click', () => { P.result = null; P.retrying = true; P.selected = []; renderQuestion(); });
  $('#nextBtn')?.addEventListener('click', () => goQuestion(1));
  $('#nextFootBtn')?.addEventListener('click', () => goQuestion(1));
  $('#prevBtn')?.addEventListener('click', () => goQuestion(-1));
  $('#favBtn')?.addEventListener('click', toggleFavorite);
  $('#sourceBtn')?.addEventListener('click', () => openSource(q.id, 0));
}

function toggleOption(key) {
  if (P.result && !P.retrying) return;
  if (P.detail.type === 'multiple') {
    const set = new Set(P.selected);
    if (set.has(key)) set.delete(key); else set.add(key);
    P.selected = [...set].sort();
  } else {
    P.selected = [key];
  }
  // Update option states without rebuilding the whole question.
  $$('#options .option').forEach(el => el.classList.toggle('selected', P.selected.includes(el.dataset.key)));
}

async function submitAnswer() {
  if (P.busy) return;
  if (!P.selected.length) { toast('请先选择答案', 'error'); return; }
  P.busy = true;
  const submit = $('#submitBtn');
  if (submit) { submit.disabled = true; submit.innerHTML = '<span class="spinner"></span>提交中'; }
  try {
    const res = await post(`/api/questions/${encodeURIComponent(P.qid)}/answer`, {selected:P.selected});
    P.result = res;
    P.retrying = false;
    P.busy = false;
    const item = P.catalog.find(x => x.id === P.qid);
    if (item) {
      const wasAttempted = item.attempted;
      const wasWrong = item.wrong;
      item.attempted = true;
      item.correct = res.correct;
      item.wrong = !res.correct;
      if (!wasAttempted) P.counts.unseen = Math.max(0, P.counts.unseen - 1);
      if (!res.correct && !wasWrong) P.counts.wrong = (P.counts.wrong || 0) + 1;
      if (res.correct && wasWrong) P.counts.wrong = Math.max(0, P.counts.wrong - 1);
    }
    renderQuestion();
    updateRailProgress();
    if (res.correct) toast('回答正确', 'success');
    else toast('回答错误，已加入错题本', 'error');
  } catch (e) {
    P.busy = false;
    toast(e.message, 'error');
    const submit2 = $('#submitBtn');
    if (submit2) { submit2.disabled = false; submit2.textContent = '提交答案'; }
  }
}

async function toggleFavorite() {
  try {
    const res = await post(`/api/favorites/${encodeURIComponent(P.qid)}`);
    P.detail.favorite = res.favorite;
    const item = P.catalog.find(x => x.id === P.qid);
    if (item) item.favorite = res.favorite;
    const btn = $('#favBtn');
    if (btn) { btn.textContent = res.favorite ? '★' : '☆'; btn.classList.toggle('active', res.favorite); }
    toast(res.favorite ? '已收藏' : '已取消收藏', 'success');
  } catch (e) { toast(e.message, 'error'); }
}

function goQuestion(delta) {
  const idx = P.catalog.findIndex(x => x.id === P.qid);
  const next = idx >= 0 ? P.catalog[idx + delta] : null;
  if (next) loadQuestion(next.id);
}
function renderPracticeEmpty() {
  $('#qarea').innerHTML = `<div class="empty-state"><strong>这个范围没有题目</strong><p>换一个知识点或筛选条件再试。</p><button class="btn ghost" id="resetFilterBtn">清空筛选</button></div>`;
  $('#resetFilterBtn').onclick = () => { location.hash = '#/practice'; };
}

function openAnswerSheet() {
  const rows = P.catalog.map(x => `<button class="sheet-item ${x.id===P.qid?'current':''} ${x.correct===true?'ok':x.correct===false?'bad':''}" data-qid="${esc(x.id)}" title="${esc(x.preview)}">${x.number}</button>`).join('');
  openModal(`<div class="modal-head"><div><h2>答题卡</h2><span class="small muted">${P.catalog.length} 题 · 点击题号跳转</span></div><button class="icon-btn" data-close>×</button></div>
    <div class="modal-body"><div class="sheet-legend"><span><i class="legend-dot"></i>未答</span><span><i class="legend-dot ok"></i>答对</span><span><i class="legend-dot bad"></i>答错</span></div><div class="sheet-grid">${rows}</div></div>`);
  $('[data-close]', modal).onclick = closeModal;
  $$('.sheet-item', modal).forEach(b => b.onclick = () => { closeModal(); loadQuestion(b.dataset.qid); });
}

function openSource(qid, index) {
  const q = P.detail;
  if (!q?.source_pages?.length) return;
  const nav = q.source_pages.map((p, i) => `<button data-source-index="${i}" class="${i===index?'active':''}">截图 ${i+1} · PDF 第 ${p} 页</button>`).join('');
  openModal(`<div class="modal-head"><div><h2>原始题面核对</h2><span class="small muted">来自 ${esc(META.sourceName || '原始资料')}</span></div><div class="source-tabs">${nav}</div><button class="icon-btn" data-close>×</button></div>
    <div class="modal-body source-modal-body"><img src="/api/questions/${encodeURIComponent(qid)}/source?index=${index}" alt="原题截图"></div>`, true);
  $('[data-close]', modal).onclick = closeModal;
  $$('[data-source-index]', modal).forEach(b => b.onclick = () => openSource(qid, Number(b.dataset.sourceIndex)));
}

/* ---------------- wrong book ---------------- */
const W = { status:'active', dashboard:null, wrong:[], weaknesses:[], analyzedAt:null, todo:0, busy:false };

async function loadWrong() {
  app.innerHTML = `<div class="page-head"><div class="page-title"><h1>错题本</h1><p>先把反复错的地方找出来，再按知识点回看。</p></div></div><div class="empty-state"><span class="spinner"></span><strong>正在整理错题</strong></div>`;
  try {
    const [dashboard, wrong, weak] = await Promise.all([api('/api/dashboard'), api('/api/wrong?status='+W.status), api('/api/weaknesses')]);
    W.dashboard = dashboard;
    W.wrong = wrong.items;
    W.weaknesses = weak.items;
    W.analyzedAt = weak.analyzed_at;
    W.todo = weak.todo;
    renderWrongPage();
  } catch (e) {
    app.innerHTML = `<div class="empty-state"><strong>错题本读取失败</strong><p>${esc(e.message)}</p></div>`;
  }
}

function renderWrongPage() {
  const d = W.dashboard || {};
  const todo = W.weaknesses.filter(x => x.status === 'todo');
  const done = W.weaknesses.filter(x => x.status === 'done');
  const hasWrong = W.wrong.length > 0;
  app.innerHTML = `<div class="page-head">
    <div class="page-title"><h1>错题本</h1><p>${W.analyzedAt ? `上次归纳：${new Date(W.analyzedAt).toLocaleString('zh-CN')}` : '先做几道题，再让系统归纳共性问题。'}</p></div>
    <div class="page-actions">
      ${STATUS?.ai ? `<button class="btn ghost" id="aiAnalyzeBtn">AI 细化</button>` : ''}
      <button class="btn" id="analyzeBtn">${W.analyzedAt ? '重新归纳' : '归纳薄弱点'}</button>
    </div>
  </div>
  <div class="stat-strip">
    <div><b>${d.wrong_active ?? 0}</b><span>待攻克错题</span><small>答对重做后自动移出</small></div>
    <div><b>${W.todo}</b><span>薄弱点待办</span><small>按相关错题数量排序</small></div>
    <div><b>${d.accuracy ?? 0}%</b><span>累计正确率</span><small>${d.correct ?? 0} / ${d.answered ?? 0} 题</small></div>
    <div><b>${d.favorites ?? 0}</b><span>收藏题目</span><small>随时回看重点题</small></div>
  </div>
  <div class="wrong-layout">
    <section class="panel">
      <div class="panel-head"><div><h2>薄弱知识点</h2><span class="small muted">点击条目查看对应章节和关联错题</span></div><span class="topic-badge">${todo.length} 待办</span></div>
      <div class="panel-body">
        ${todo.length ? `<div class="weak-list">${todo.map(weakItemHtml).join('')}</div>` : `<div class="mini-empty">${W.weaknesses.length ? '待办已经清空，完成的记录在下面。' : hasWrong ? '还没有归纳，点右上角生成薄弱点清单。' : '刷几道题后，这里会出现你的薄弱点。'}</div>`}
        ${done.length ? `<details style="margin-top:16px"><summary class="small muted" style="cursor:pointer">已完成的薄弱点（${done.length}）</summary><div class="weak-list" style="margin-top:9px">${done.map(weakItemHtml).join('')}</div></details>` : ''}
      </div>
    </section>
    <section class="panel">
      <div class="panel-head"><div><h2>错题记录</h2><span class="small muted">最近答错和待重练的题</span></div>
        <div class="mode-tabs" style="margin:0;grid-template-columns:auto auto"><button class="${W.status==='active'?'active':''}" data-wrong-status="active" style="padding:5px 9px">待复习</button><button class="${W.status==='all'?'active':''}" data-wrong-status="all" style="padding:5px 9px">全部</button></div>
      </div>
      <div class="panel-body"><div class="wrong-list">${W.wrong.length ? W.wrong.map(wrongRowHtml).join('') : '<div class="mini-empty">还没有错题。</div>'}</div></div>
    </section>
  </div>`;
  $('#analyzeBtn').onclick = () => analyzeWrong(false);
  $('#aiAnalyzeBtn')?.addEventListener('click', () => analyzeWrong(true));
  $$('[data-wrong-status]').forEach(b => b.onclick = () => { W.status = b.dataset.wrongStatus; loadWrong(); });
  $$('[data-weak-open]').forEach(b => b.onclick = e => { e.stopPropagation(); openWeakness(Number(b.dataset.weakOpen)); });
  $$('.weak-title[data-weak-open]').forEach(h => h.onclick = () => openWeakness(Number(h.dataset.weakOpen)));
  $$('[data-weak-check]').forEach(c => c.onchange = () => updateWeaknessStatus(Number(c.dataset.weakCheck), c.checked ? 'done' : 'todo'));
  $$('[data-wrong-redo]').forEach(b => b.onclick = () => { location.hash = `#/practice?q=${encodeURIComponent(b.dataset.wrongRedo)}`; });
  $$('[data-weak-redo]').forEach(b => b.onclick = () => { location.hash = `#/practice?q=${encodeURIComponent(b.dataset.weakRedo)}`; });
  $$('[data-wrong-resolve]').forEach(b => b.onclick = () => updateWrongStatus(b.dataset.wrongResolve, b.dataset.next));
}

function weakItemHtml(x) {
  const topic = x.topic || {};
  return `<article class="weak-item ${x.status==='done'?'done':''}">
    <input class="weak-check" type="checkbox" ${x.status==='done'?'checked':''} data-weak-check="${x.id}" aria-label="标记已掌握">
    <div>
      <div class="weak-title-row"><h3 class="weak-title" data-weak-open="${x.id}">${esc(x.title)}</h3><span class="count-badge">${x.question_ids.length} 题</span></div>
      <p class="weak-summary">${esc(x.summary)}</p>
      <div class="weak-foot"><button class="text-link" data-weak-open="${x.id}">查看知识点 →</button>${x.question_ids[0] ? `<button class="text-link" data-weak-redo="${esc(x.question_ids[0])}">从第一题重练</button>` : ''}</div>
    </div>
  </article>`;
}
function wrongRowHtml(x) {
  return `<article class="wrong-row ${x.status==='resolved'?'resolved':''}">
    <div class="wrong-row-head"><strong>第 ${x.number} 题</strong><span class="tag">${esc(x.tag_label)}</span><span>错 ${x.wrong_count} 次</span><span>${x.status==='resolved'?'已解决':'待复习'}</span></div>
    <div class="wrong-stem">${esc(x.stem)}</div>
    <div class="wrong-actions">
      <button class="text-link" data-wrong-redo="${esc(x.id)}">重新作答</button>
      ${x.status==='active' ? `<button class="text-link" data-wrong-resolve="${esc(x.id)}" data-next="resolved">标记已掌握</button>` : `<button class="text-link" data-wrong-resolve="${esc(x.id)}" data-next="active">重新加入</button>`}
    </div>
  </article>`;
}
async function analyzeWrong(useAI) {
  W.busy = true;
  const btn = useAI ? $('#aiAnalyzeBtn') : $('#analyzeBtn');
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>分析中'; }
  try {
    const res = await post('/api/weaknesses/analyze', {use_ai:useAI});
    toast(res.ai_used ? 'AI 归纳完成' : '薄弱点已重新归纳', 'success');
    await loadWrong();
  } catch (e) {
    toast(e.message, 'error');
    if (btn) { btn.disabled = false; btn.textContent = useAI ? 'AI 细化' : '重新归纳'; }
  }
}
async function updateWeaknessStatus(id, status) {
  try { await post(`/api/weaknesses/${id}/status`, {status}); await loadWrong(); }
  catch (e) { toast(e.message, 'error'); }
}
async function updateWrongStatus(qid, status) {
  try { await post(`/api/wrong/${encodeURIComponent(qid)}/status`, {status}); await loadWrong(); }
  catch (e) { toast(e.message, 'error'); }
}

async function openWeakness(id) {
  openDrawer(`<div class="drawer-head"><div><div class="drawer-kicker">WEAK POINT / 薄弱点</div><h2 class="drawer-title">正在读取知识点…</h2></div><button class="icon-btn" id="drawerClose" aria-label="关闭">×</button></div><div class="drawer-body"><span class="spinner"></span>加载中</div>`);
  $('#drawerClose').onclick = closeDrawer;
  try {
    const d = await api(`/api/weaknesses/${id}`);
    const knowledge = d.knowledge;
    const related = d.questions.map(q => `<div class="related-q"><b>第 ${q.number} 题</b>　${esc(q.stem.slice(0,150))}${q.stem.length>150?'…':''}<div style="margin-top:5px"><button class="text-link" data-related-q="${esc(q.id)}">打开这道题 →</button></div></div>`).join('');
    drawer.innerHTML = `<div class="drawer-head"><div><div class="drawer-kicker">WEAK POINT / 薄弱点</div><h2 class="drawer-title">${esc(d.title)}</h2><div class="small muted" style="margin-top:7px">${d.questions.length} 道关联错题 · 相关难度 ${Math.round(d.severity)}</div></div><button class="icon-btn" id="drawerClose" aria-label="关闭">×</button></div>
      <div class="drawer-body">
        <section class="drawer-section"><h3>共性问题</h3><div class="drawer-summary">${esc(d.summary)}</div></section>
        <section class="drawer-section"><h3>先补的知识点</h3><div class="knowledge-card"><div class="knowledge-source">${knowledge ? esc(knowledge.source) + ' · ' + esc(knowledge.title) : '笔记里还没有对应章节'}</div><div class="md">${knowledge ? md(knowledge.markdown) : '<p>' + esc(d.topic?.summary || '可以先看笔记里的对应章节。') + '</p>'}</div></div>${knowledge ? `<div class="drawer-actions"><button class="btn ghost small" id="readFullDoc">打开完整章节</button></div>` : ''}</section>
        <section class="drawer-section"><h3>关联错题</h3>${related || '<div class="mini-empty">暂无关联错题</div>'}</section>
        <section class="drawer-actions"><button class="btn" id="drawerRedo">从第一题重练</button><button class="btn ghost" id="drawerDone">${d.status==='done'?'标记为待办':'标记已掌握'}</button></section>
      </div>`;
    $('#drawerClose').onclick = closeDrawer;
    $$('[data-related-q]', drawer).forEach(b => b.onclick = () => { closeDrawer(); location.hash = `#/practice?q=${encodeURIComponent(b.dataset.relatedQ)}`; });
    $('#readFullDoc')?.addEventListener('click', () => { closeDrawer(); location.hash = `#/knowledge?doc=${encodeURIComponent(knowledge.doc_id)}`; });
    $('#drawerRedo').onclick = () => { if (d.questions[0]) { closeDrawer(); location.hash = `#/practice?q=${encodeURIComponent(d.questions[0].id)}`; } };
    $('#drawerDone').onclick = async () => {
      try { await post(`/api/weaknesses/${id}/status`, {status:d.status==='done'?'todo':'done'}); closeDrawer(); await loadWrong(); toast(d.status==='done'?'已重新加入待办':'已标记掌握','success'); }
      catch(e){ toast(e.message,'error'); }
    };
  } catch (e) {
    drawer.querySelector('.drawer-body').innerHTML = `<div class="mini-empty">${esc(e.message)}</div>`;
  }
}
$$('.weak-item').forEach(el => {});

/* ---------------- knowledge ---------------- */
const K = {index:null, docId:null, meta:null};

async function loadKnowledge(params) {
  app.innerHTML = `<div class="page-head"><div class="page-title"><h1>笔记</h1><p>${esc(META.knowledgeNote || '本地笔记章节')}</p></div></div><div class="empty-state"><span class="spinner"></span><strong>读取本地章节</strong></div>`;
  try {
    K.index = await api('/api/knowledge');
    const docs = flattenDocs();
    let wanted = params.get('doc');
    if (!wanted || !docs.some(d => d.id === wanted)) {
      wanted = docs.find(d => !['前言','学习与环境准备'].some(x => d.title.includes(x)))?.id || docs[0]?.id;
    }
    if (!wanted) { app.innerHTML = `<div class="empty-state"><strong>笔记为空</strong><p>请先用备考小助手导入资料。</p></div>`; return; }
    renderKnowledgeShell();
    await loadKnowledgeDoc(wanted, false);
  } catch (e) {
    app.innerHTML = `<div class="empty-state"><strong>笔记读取失败</strong><p>${esc(e.message)}</p></div>`;
  }
}
function flattenDocs() {
  return (K.index?.sources || []).flatMap(s => s.docs.map(d => ({...d, source_name:s.name, repo_url:s.repo_url})));
}
function renderKnowledgeShell() {
  const sources = K.index.sources || [];
  const syncBtn = META.allowSync ? '<button class="btn ghost" id="syncKnowledgeBtn">同步笔记</button>' : '';
  app.innerHTML = `<div class="page-head"><div class="page-title"><h1>笔记</h1><p>${esc(META.knowledgeNote || '本地整理的笔记章节')}</p></div><div class="page-actions">${syncBtn}</div></div>
    <div class="knowledge-layout">
      <aside class="knowledge-tree" id="knowledgeTree">${sources.map(sourceTreeHtml).join('')}</aside>
      <section class="reader" id="reader"><div class="empty-state"><span class="spinner"></span><strong>加载章节</strong></div></section>
      <aside class="toc" id="toc"><div class="toc-head">本章提纲</div></aside>
    </div>`;
  if ($('#syncKnowledgeBtn')) $('#syncKnowledgeBtn').onclick = syncKnowledge;
  $$('.doc-link').forEach(a => a.onclick = e => { e.preventDefault(); location.hash = `#/knowledge?doc=${encodeURIComponent(a.dataset.doc)}`; });
}
function sourceTreeHtml(source) {
  const groups = [];
  for (const d of source.docs) {
    let g = groups.find(x => x.name === d.group);
    if (!g) { g = {name:d.group, docs:[]}; groups.push(g); }
    g.docs.push(d);
  }
  return `<div class="source-block"><div class="source-title"><strong>${esc(source.name.split(' · ')[0])}</strong><span>${esc(source.name.split(' · ')[1] || '')}</span></div>
    ${groups.map(g => `<div class="group-label">${esc(g.name)}</div>${g.docs.map(d => `<a href="#/knowledge?doc=${encodeURIComponent(d.id)}" class="doc-link ${d.id===K.docId?'active':''}" data-doc="${esc(d.id)}">${esc(d.title)}</a>`).join('')}`).join('')}
  </div>`;
}
async function loadKnowledgeDoc(docId, updateHash = true) {
  K.docId = docId;
  if (updateHash) history.replaceState(null, '', `#/knowledge?doc=${encodeURIComponent(docId)}`);
  $$('.doc-link').forEach(a => a.classList.toggle('active', a.dataset.doc === docId));
  const reader = $('#reader');
  reader.innerHTML = `<div class="empty-state"><span class="spinner"></span><strong>加载章节</strong></div>`;
  try {
    const data = await api('/api/knowledge/doc?doc_id=' + encodeURIComponent(docId));
    K.meta = data.meta;
    const briefHeads = (data.meta.headings || []).filter(h => h.level === 2 && h.text !== '参考文献').slice(0, 6);
    const brief = briefHeads.length ? `<aside class="chapter-brief"><h3>本章速览</h3><ol>${briefHeads.map(h => `<li>${esc(h.text)}</li>`).join('')}</ol></aside>` : '';
    const remote = /^https?:\/\//i.test(data.meta.remote_url || '') ? `<a href="${esc(data.meta.remote_url)}" target="_blank" rel="noopener noreferrer">查看原始出处</a>` : '';
    reader.innerHTML = `<header class="reader-head"><div class="reader-kicker">${esc((data.meta.source_name || data.meta.source || 'NOTE').toUpperCase())} / 本地笔记</div><h1 class="reader-title">${esc(data.meta.title)}</h1><div class="reader-meta"><span>${esc(data.meta.group)}</span>${remote}<span>本地章节文件</span></div></header><div class="reader-body"><div id="chapterBrief">${brief}</div><div class="md" id="readerBody">${md(data.markdown)}</div></div>`;
    renderToc(data.meta.headings || []);
    window.scrollTo({top:0, behavior:'instant'});
  } catch (e) { reader.innerHTML = `<div class="empty-state"><strong>章节读取失败</strong><p>${esc(e.message)}</p></div>`; }
}
function renderToc(headings) {
  const toc = $('#toc');
  const useful = headings.filter(h => h.level >= 2 && h.level <= 4).slice(0, 60);
  toc.innerHTML = `<div class="toc-head">本章提纲</div>${useful.map(h => `<a href="#/knowledge?doc=${encodeURIComponent(K.docId)}#${h.anchor}" data-anchor="${esc(h.anchor)}" class="level-${h.level}">${esc(h.text)}</a>`).join('')}<div class="sync-note">整理时间<br>${esc(K.index.synced_at ? new Date(K.index.synced_at).toLocaleString('zh-CN') : '未知')}</div>`;
  $$('#toc [data-anchor]').forEach(a => a.onclick = e => { e.preventDefault(); const el = document.getElementById(a.dataset.anchor); if (el) el.scrollIntoView({block:'start'}); });
}
async function syncKnowledge() {
  const btn = $('#syncKnowledgeBtn');
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>同步中'; }
  try {
    const res = await post('/api/knowledge/sync');
    toast('笔记已更新到最新版本', 'success');
    K.docId = null;
    await loadKnowledge(new URLSearchParams(location.hash.split('?')[1] || ''));
    const s = await api('/api/status'); STATUS = s; refreshStatus();
  } catch (e) {
    toast(e.message, 'error');
    if (btn) { btn.disabled = false; btn.textContent = '同步笔记'; }
  }
}

/* ---------------- boot ---------------- */
(async function boot() {
  try {
    const [s, topics] = await Promise.all([api('/api/status'), api('/api/topics')]);
    STATUS = s;
    TOPICS = topics;
    refreshStatus();
    if (!s.bank_ready) {
      app.innerHTML = `<div class="empty-state"><strong>题库还没有生成</strong><p>请先运行导入脚本生成 data/bank/questions.json，再刷新页面。</p></div>`;
      return;
    }
    route();
  } catch (e) {
    app.innerHTML = `<div class="empty-state"><strong>本地服务未连接</strong><p>${esc(e.message)}</p><button class="btn" id="reloadBtn">重新加载</button></div>`;
    $('#reloadBtn')?.addEventListener('click', () => location.reload());
  }
})();
