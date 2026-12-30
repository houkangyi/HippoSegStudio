/* HippoSeg Studio 前端逻辑 */
let selectedFile = null;
let currentSegStatus = 'unsegmented';
let pollTimer = null;
const selectedSeg = new Set();   // 跨轮询保留已勾选病例，避免刷新丢失勾选
let hadRunning = false;
let viewerToken = 0;

const $ = (id) => document.getElementById(id);
const api = async (url, opts = {}) => {
  const r = await fetch(url, opts);
  if (r.status === 401) { showLogin(); throw new Error('未登录'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || '请求失败');
  return j;
};
const qs = (obj) => new URLSearchParams(obj).toString();
function toast(msg) {
  const t = $('toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(t._t); t._t = setTimeout(() => t.classList.remove('show'), 2600);
}
function showLogin() { $('login').style.display = 'flex'; $('app').style.display = 'none'; }
function showApp() { $('login').style.display = 'none'; $('app').style.display = 'block'; }

/* ---------- 登录 ---------- */
async function doLogin() {
  try {
    await api('/api/login', { method: 'POST', body: qs({ username: $('loginUser').value, password: $('loginPass').value }),
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' } });
    enterApp();
  } catch (e) { toast(e.message); }
}
function doLogout() {
  api('/api/logout', { method: 'POST' }).finally(() => { showLogin(); clearInterval(pollTimer); });
}
async function enterApp() {
  showApp();
  const s = await api('/api/session');
  $('userLabel').textContent = $('loginUser').value || 'admin';
  $('avatar').textContent = ($('loginUser').value || 'A')[0].toUpperCase();
  await loadModels(); await refreshAll(); startPolling();
}

/* ---------- 导航 ---------- */
document.querySelectorAll('.nav-item').forEach(el => {
  el.onclick = () => {
    document.querySelectorAll('.nav-item').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('.page').forEach(x => x.classList.remove('active'));
    el.classList.add('active');
    $('page-' + el.dataset.page).classList.add('active');
    $('pageTitle').textContent = el.textContent.trim();
    if (el.dataset.page === 'manage') loadManage();
    if (el.dataset.page === 'segment') loadSegList();
    if (el.dataset.page === 'result' || el.dataset.page === 'analysis') loadResultCaseList();
    if (el.dataset.page === 'ask') { loadAskCaseList(); loadLlmConfig(); }
  };
});

/* ---------- 统计 ---------- */
async function refreshAll() {
  try {
    const [stats, cases] = await Promise.all([api('/api/stats'), api('/api/cases')]);
    const seg = stats.by_status || {};
    $('statCards').innerHTML = [
      ['数据总数', cases.length, '例'],
      ['未分割', seg.unsegmented || 0, '例'],
      ['分割中', seg.segmenting || 0, '例'],
      ['已分割', seg.segmented || 0, '例'],
    ].map(([k, v, u]) => `<div class="stat"><div class="label">${k}</div><div class="value">${v}<small> ${u}</small></div></div>`).join('');
  } catch (e) { toast(e.message); }
}

/* ---------- 上传 ---------- */
const drop = $('drop');
drop.onclick = () => $('fileInput').click();
drop.ondragover = e => { e.preventDefault(); drop.classList.add('drag'); };
drop.ondragleave = () => drop.classList.remove('drag');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('drag'); if (e.dataTransfer.files[0]) pickFile(e.dataTransfer.files[0]); };
$('fileInput').onchange = e => e.target.files[0] && pickFile(e.target.files[0]);

function pickFile(f) {
  selectedFile = f;
  $('previewBox').style.display = 'flex';
  $('previewName').textContent = f.name;
  $('previewMeta').textContent = `大小 ${(f.size / 1024).toFixed(1)} KB · ${f.type || '未知类型'}`;
  if (f.type.startsWith('image/')) {
    const rd = new FileReader();
    rd.onload = () => { $('previewImg').src = rd.result; $('previewImg').style.display = 'block'; };
    rd.readAsDataURL(f);
  } else $('previewImg').style.display = 'none';
}
function clearUpload() { selectedFile = null; $('previewBox').style.display = 'none'; $('fileInput').value = '';
  $('upSubject').value = ''; $('upNote').value = ''; }

async function doUpload() {
  if (!selectedFile) { toast('请先选择文件'); return; }
  const fd = new FormData();
  fd.append('file', selectedFile); fd.append('subject', $('upSubject').value);
  fd.append('note', $('upNote').value); fd.append('kind', $('upKind').value);
  try {
    const r = await api('/api/upload', { method: 'POST', body: fd });
    toast(`上传成功：${r.name}（${r.kind}）`); clearUpload(); refreshAll(); loadModels();
  } catch (e) { toast(e.message); }
}

/* ---------- 数据管理 ---------- */
async function loadManage() {
  const kind = $('filterKind').value;
  const rows = await api('/api/cases' + (kind ? '?' + qs({ kind }) : ''));
  $('manageBody').innerHTML = rows.length ? rows.map(c => `
    <tr><td>${c.id}</td><td><b>${esc(c.name)}</b></td>
    <td><span class="badge ${c.kind === '3D' ? 'segmented' : 'unsegmented'}">${c.kind}</span></td>
    <td><span class="badge ${c.status}">${statusText(c.status)}</span></td>
    <td>${esc(c.subject || '-')}</td><td>${c.created_at}</td>
    <td><button class="btn btn-ghost btn-sm" onclick="viewImage(${c.id})">预览</button>
      <button class="btn btn-ghost btn-sm" onclick="editCase(${c.id})">编辑</button>
      <button class="btn btn-danger btn-sm" onclick="delCase(${c.id})">删除</button></td></tr>`).join('')
    : `<tr><td colspan="7" class="empty">暂无数据，请先上传</td></tr>`;
}
async function editCase(id) {
  const c = await api('/api/cases/' + id);
  const name = prompt('文件名', c.name); if (name === null) return;
  const subject = prompt('受试者编号', c.subject || ''); if (subject === null) return;
  const note = prompt('备注', c.note || ''); if (note === null) return;
  await api('/api/cases/' + id, { method: 'PUT', body: qs({ name, subject, note }),
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' } });
  toast('已保存'); loadManage();
}
async function delCase(id) {
  if (!confirm('确定删除该数据及其所有结果？')) return;
  await api('/api/cases/' + id, { method: 'DELETE' });
  toast('已删除'); loadManage(); refreshAll(); loadResultCaseList();
}
function viewImage(id) { $('modalImg').src = `/api/cases/${id}/image?t=${Date.now()}`; $('modal').style.display = 'flex'; }
function closeModal() { $('modal').style.display = 'none'; }

/* ---------- 分割 ---------- */
async function loadModels() {
  const m = await api('/api/models');
  const cases = await api('/api/cases');
  const kinds = new Set(cases.map(c => c.kind));
  const opts = [];
  // 始终列出 2D/3D 模型，避免上传后下拉框不更新；系统按病例模态自动匹配。
  for (const k of ['2D', '3D']) {
    opts.push(`<optgroup label="${k}">`);
    m[k].forEach(x => opts.push(`<option value="${x.key}">${x.name}</option>`));
    opts.push('</optgroup>');
  }
  $('segModel').innerHTML = opts.join('');
  $('segModel').value = (kinds.has('3D') && !kinds.has('2D')) ? '3d_rabunet' : '2d_auto';
}
function updateCheckAll() {
  const boxes = [...document.querySelectorAll('.caseChk')];
  const ca = $('checkAll');
  if (!ca) return;
  const checked = boxes.filter(b => b.checked).length;
  ca.checked = boxes.length > 0 && checked === boxes.length;
  ca.indeterminate = checked > 0 && checked < boxes.length;
}
function syncModelToSelection() {
  const checked = [...document.querySelectorAll('.caseChk:checked')];
  if (!checked.length) return;
  const kinds = new Set(checked.map(c => c.dataset.kind));
  if (kinds.size === 1) $('segModel').value = kinds.has('3D') ? '3d_rabunet' : '2d_auto';
}
function switchSegTab(el) {
  document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
  el.classList.add('active'); currentSegStatus = el.dataset.status;
  selectedSeg.clear(); loadSegList();
}
async function loadSegList() {
  const rows = await api('/api/cases?status=' + currentSegStatus);
  // 只保留当前列表里仍存在的勾选项，避免跨列表的残留选择
  const visible = new Set(rows.map(c => String(c.id)));
  for (const id of [...selectedSeg]) if (!visible.has(id)) selectedSeg.delete(id);
  $('segBody').innerHTML = rows.length ? rows.map(c => {
    const cid = String(c.id);
    return `<tr><td><input type="checkbox" class="caseChk" value="${c.id}" data-kind="${c.kind}" ${selectedSeg.has(cid) ? 'checked' : ''}></td>
    <td>${c.id}</td><td><b>${esc(c.name)}</b></td><td>${c.kind}</td>
    <td><span class="badge ${c.status}">${statusText(c.status)}</span></td>
    <td><span class="progress"><i style="width:${c.progress || 0}%"></i></span> ${c.progress || 0}%</td>
    <td>${esc(c.model_name || '-')}</td>
    <td>${c.status === 'segmented' ? `<button class="btn btn-primary btn-sm" onclick="gotoResult(${c.id})">查看结果</button>` :
      (c.status === 'error' ? `<span title="${esc(c.error || '')}" style="color:var(--red)">${esc((c.error||'错误').slice(0,24))}</span>` : '-')}</td></tr>`;
  }).join('')
    : `<tr><td colspan="8" class="empty">该列表暂无数据</td></tr>`;
  document.querySelectorAll('.caseChk').forEach(c => {
    c.onchange = () => {
      if (c.checked) selectedSeg.add(String(c.value)); else selectedSeg.delete(String(c.value));
      updateCheckAll(); syncModelToSelection();
    };
  });
  updateCheckAll(); syncModelToSelection();
}
function toggleAll(el) {
  document.querySelectorAll('.caseChk').forEach(c => {
    c.checked = el.checked;
    if (el.checked) selectedSeg.add(String(c.value)); else selectedSeg.delete(String(c.value));
  });
  updateCheckAll();
}
async function runSegmentation() {
  const ids = [...document.querySelectorAll('.caseChk:checked')].map(c => +c.value);
  if (!ids.length) { toast('请先勾选数据'); return; }
  try {
    const r = await api('/api/segment', { method: 'POST', body: qs({ ids: JSON.stringify(ids), model_key: $('segModel').value }),
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' } });
    toast(`已提交 ${r.queued} 个分割任务`);
    hadRunning = true;
    selectedSeg.clear(); updateCheckAll(); loadSegList(); refreshAll();
  } catch (e) { toast(e.message); }
}
function gotoResult(id) {
  document.querySelector('.nav-item[data-page="result"]').click();
  loadResultCaseList().then(() => { $('resultCase').value = id; loadResult(); });
}

/* ---------- 结果 ---------- */
async function loadResultCaseList() {
  const rows = (await api('/api/cases')).filter(c => c.status === 'segmented');
  const prevRes = $('resultCase').value, prevAna = $('analysisCase').value;
  const opts = rows.map(c => `<option value="${c.id}">#${c.id} ${esc(c.name)} (${c.kind})</option>`).join('');
  $('resultCase').innerHTML = opts || '<option value="">无已完成结果</option>';
  $('analysisCase').innerHTML = opts || '<option value="">无已完成结果</option>';
  // 切换病例时刷新对应内容；刷新列表时尽量保留用户当前选中的病例
  $('resultCase').onchange = loadResult;
  $('analysisCase').onchange = loadAnalysis;
  if (rows.some(c => String(c.id) === String(prevRes))) $('resultCase').value = prevRes;
  if (rows.some(c => String(c.id) === String(prevAna))) $('analysisCase').value = prevAna;
  if (rows.length) { loadResult(); loadAnalysis(); }
}
async function loadResult() {
  const id = $('resultCase').value; if (!id) return;
  const c = await api('/api/cases/' + id);
  const infoCard = `<div class="card"><h3>任务信息</h3>
    <p style="line-height:2;color:var(--muted)">
    文件：<b>${esc(c.name)}</b><br>模态：${c.kind}<br>模型：${esc(c.model_name || '-')}<br>
    受试者：${esc(c.subject || '-')}<br>分割时间：${c.updated_at}</p>
    <div class="actions">
      ${c.result_nifti ? dlBtn('下载分割 NIfTI', c.result_nifti) : ''}
      ${c.result_mask ? dlBtn('下载掩膜文件', c.result_mask) : ''}
      ${c.report_pdf ? `<a class="btn btn-primary" href="/api/file?path=${encodeURIComponent(c.report_pdf)}" target="_blank">查看 PDF 报告</a>` : ''}
      ${c.report_html ? `<a class="btn btn-ghost" href="/api/file?path=${encodeURIComponent(c.report_html)}" target="_blank">HTML 报告</a>` : ''}
    </div>
  </div>`;
  if (c.kind === '2D') {
    let figs = c.overlay_png ? figBlock('二维分割叠加图（红=海马体）', c.overlay_png) : '<div class="empty">无图</div>';
    $('resultContent').innerHTML = `<div class="detail-grid"><div>${figs}</div><div>${infoCard}</div></div>`;
    return;
  }
  const meshUrl = `/api/cases/${id}/mesh`;
  const viewerHtml = `<div class="card" style="padding:12px">
    <div style="display:flex;align-items:center;gap:10px;margin:2px 0 10px;flex-wrap:wrap">
      <h3 style="margin:0">三维交互视图（真实 T1 脑组织表面 + 双侧海马体）</h3>
      <span style="font-size:11.5px;color:var(--muted)">轴状位 / 冠状位 / 矢状位 / 三维模型 四窗口联动 · 放射学视角</span>
      <button class="btn btn-ghost btn-sm" style="margin-left:auto" onclick="openViewer(${id})">全屏查看 ↗</button>
    </div>
    <div style="border-radius:10px;overflow:hidden;background:#080d14;border:1px solid #1f2c3e">
      <iframe id="meshFrame" src="/static/viewer3d.html?case=${id}&mesh=${encodeURIComponent(meshUrl)}"
        style="display:block;width:100%;height:800px;border:0" allowfullscreen></iframe>
    </div>
    <div style="font-size:12px;color:var(--muted);margin:8px 2px 0">
      <span style="color:#e5484d">■</span> 左海马　<span style="color:#3b9bf2">■</span> 右海马　<span style="color:#b9c0c9">■</span> 大脑（近似脑组织表面）　·　三维模型首次生成约需 15–20 秒，后续读取缓存
    </div>
  </div>`;
  $('resultContent').innerHTML = `<div style="margin-bottom:14px">${infoCard}</div>${viewerHtml}`;
}
function openViewer(id) {
  const meshUrl = `/api/cases/${id}/mesh`;
  window.open(`/static/viewer3d.html?case=${id}&mesh=${encodeURIComponent(meshUrl)}`, '_blank');
}
function figBlock(title, path) {
  return `<div class="card" style="padding:12px"><h3 style="margin:6px 0 10px">${title}</h3>
    <div class="figure-box"><img src="/api/file?path=${encodeURIComponent(path)}" onclick="showBig(this.src)" style="cursor:zoom-in"></div></div>`;
}
function dlBtn(text, path) { return `<a class="btn btn-ghost" download href="/api/file?path=${encodeURIComponent(path)}">${text}</a>`; }
function showBig(src) { $('modalImg').src = src; $('modal').style.display = 'flex'; }

/* ---------- 形态分析 ---------- */
async function loadAnalysis() {
  const id = $('analysisCase').value; if (!id) return;
  const c = await api('/api/cases/' + id); const m = c.metrics;
  if (!m) { $('analysisContent').innerHTML = '<div class="empty">无指标数据</div>'; return; }
  let html = '';
  if (m.dimension === '3D') {
    const sides = m.per_side || {};
    html += `<div class="section-title">体积总览</div><div class="metric-list">
      <div class="metric"><div class="k">双侧总体积</div><div class="v">${m.total_volume_ml ?? '-'} mL</div></div>
      <div class="metric"><div class="k">左右不对称指数</div><div class="v">${m.asymmetry_index ?? '-'}</div></div>
      <div class="metric"><div class="k">左/右体积比</div><div class="v">${m.left_right_ratio ?? '-'}</div></div>
      <div class="metric"><div class="k">体素间距</div><div class="v" style="font-size:13px">${(m.spacing_mm||[]).join(' × ')} mm</div></div>
    </div>`;
    for (const [key, cn] of [['left', '左侧海马'], ['right', '右侧海马']]) {
      const d = sides[key] || {};
      html += `<div class="section-title">${cn}</div><div class="metric-list">
        ${metricCard('体积', d.volume_mm3, 'mm³')}${metricCard('体积', d.volume_ml, 'mL')}
        ${metricCard('表面积', d.surface_area_mm2, 'mm²')}${metricCard('体素数', d.voxel_count, '')}
        ${metricCard('X 轴长径', d.extent_x_mm, 'mm')}${metricCard('Y 轴长径', d.extent_y_mm, 'mm')}
        ${metricCard('Z 轴长径', d.extent_z_mm, 'mm')}${metricCard('Dice', d.dice, '')}
        ${metricCard('HD95', d.hd95_mm, 'mm')}${metricCard('ASSD', d.assd_mm, 'mm')}
      </div>`;
    }
    html += barChart(sides);
  } else {
    html += `<div class="section-title">二维形态指标</div><div class="metric-list">
      ${metricCard('面积', m.area_px, 'px')}${metricCard('面积', m.area_mm2, 'mm²')}
      ${metricCard('周长', m.perimeter_px, 'px')}${metricCard('长轴', m.major_axis_px, 'px')}
      ${metricCard('短轴', m.minor_axis_px, 'px')}${metricCard('圆形度', m.circularity, '')}
      ${metricCard('平均概率', m.mean_probability, '')}${metricCard('Dice', m.dice, '')}
    </div>`;
  }
  html += `<div class="actions">
    ${c.report_pdf ? `<a class="btn btn-primary" href="/api/file?path=${encodeURIComponent(c.report_pdf)}" target="_blank">查看完整分析报告</a>` : ''}
    ${c.report_pdf ? `<a class="btn btn-ghost" download href="/api/file?path=${encodeURIComponent(c.report_pdf)}">下载 PDF</a>` : ''}
  </div>`;
  $('analysisContent').innerHTML = html;
}
function metricCard(k, v, unit) { return `<div class="metric"><div class="k">${k}</div><div class="v">${v ?? '-'} ${unit}</div></div>`; }
function barChart(sides) {
  const l = sides.left?.volume_ml || 0, r = sides.right?.volume_ml || 0;
  const mx = Math.max(l, r, 0.001);
  return `<div class="section-title">左右海马体积对比 (mL)</div>
  <div class="card" style="box-shadow:none;background:#f8fafc">
    <div style="display:flex;align-items:center;gap:12px;margin:8px 0"><span style="width:46px">左</span>
      <div style="flex:1;background:#e5e7eb;height:20px;border-radius:5px"><div style="width:${l/mx*100}%;height:100%;background:#ef5350;border-radius:5px"></div></div><b>${l}</b></div>
    <div style="display:flex;align-items:center;gap:12px;margin:8px 0"><span style="width:46px">右</span>
      <div style="flex:1;background:#e5e7eb;height:20px;border-radius:5px"><div style="width:${r/mx*100}%;height:100%;background:#42a5f5;border-radius:5px"></div></div><b>${r}</b></div>
  </div>`;
}

/* ---------- 设置 ---------- */
async function changePwd() {
  try {
    await api('/api/password', { method: 'POST', body: qs({ old: $('oldPass').value, new: $('newPass').value }),
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' } });
    toast('密码已修改'); $('oldPass').value = $('newPass').value = '';
  } catch (e) { toast(e.message); }
}

/* ---------- 抑郁脑影像智能问答 ---------- */
let askHistory = [];
let askLoading = false;
let askCaseToken = 0;

function mdText(s) {
  let t = esc(s || '');
  t = t.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  t = t.replace(/^&gt;\s?(.*)$/gm, '<span style="color:var(--muted);font-size:11.5px">$1</span>');
  return t.replace(/\n/g, '<br>');
}
function addMsg(role, content, meta, pending) {
  const box = $('askMessages');
  const d = document.createElement('div');
  d.className = 'msg ' + role + (pending ? ' pending' : '');
  const av = document.createElement('div');
  av.className = 'av'; av.textContent = role === 'user' ? '我' : '🧠';
  const body = document.createElement('div');
  body.className = 'body';
  const b = document.createElement('div');
  b.className = 'bubble';
  if (pending) {
    b.innerHTML = '<span class="spin" style="border-color:rgba(15,118,110,.25);border-top-color:var(--teal)"></span> 正在结合本病例指标分析…';
  } else if (role === 'user') {
    b.textContent = content;
  } else {
    b.innerHTML = mdText(content);
  }
  body.appendChild(b);
  if (meta) {
    const m = document.createElement('div');
    m.className = 'meta'; m.textContent = meta;
    body.appendChild(m);
  }
  d.appendChild(av); d.appendChild(body);
  box.appendChild(d);
  box.scrollTop = box.scrollHeight;
  return d;
}
async function loadAskCaseList() {
  try {
    const rows = (await api('/api/cases')).filter(c => c.status === 'segmented');
    const prev = $('askCase').value;
    $('askCase').innerHTML = rows.length
      ? rows.map(c => `<option value="${c.id}">#${c.id} ${esc(c.name)} (${c.kind})</option>`).join('')
      : '<option value="">无已完成分割的数据</option>';
    if (rows.some(c => String(c.id) === String(prev))) $('askCase').value = prev;
    await loadAskCase();
  } catch (e) { toast(e.message); }
}
async function loadAskCase() {
  const id = $('askCase').value;
  const token = ++askCaseToken;
  askHistory = [];
  $('askMessages').innerHTML = '';
  $('askSuggest').innerHTML = '';
  if (!id) {
    $('askBrief').innerHTML = '<div class="empty">请先上传数据并完成海马体分割，再回来提问</div>';
    $('askModeBadge').textContent = '推理模式：-';
    return;
  }
  try {
    const b = await api(`/api/cases/${id}/brief`);
    if (token !== askCaseToken) return;
    $('askBrief').innerHTML = '<div class="brief-head">病例指标摘要（模型回答的事实依据）</div>' + mdText(b.brief);
    $('askModeBadge').textContent = b.mode === 'external_llm' ? '推理模式：外部大模型 API' : '推理模式：本地领域模型（离线）';
    const box = $('askSuggest');
    (b.suggestions || []).forEach(q => {
      const chip = document.createElement('div');
      chip.className = 'suggest-chip'; chip.textContent = q;
      chip.onclick = () => { $('askInput').value = q; askSend(); };
      box.appendChild(chip);
    });
  } catch (e) {
    if (token !== askCaseToken) return;
    $('askBrief').innerHTML = '<div class="empty">' + esc(e.message) + '</div>';
  }
}
function clearAskChat() {
  askHistory = [];
  $('askMessages').innerHTML = '';
  toast('已清空对话');
}
async function askSend() {
  if (askLoading) return;
  const input = $('askInput');
  const q = input.value.trim();
  if (!q) { toast('请输入问题'); return; }
  const id = $('askCase').value;
  if (!id) { toast('请先选择一条已完成分割的数据'); return; }
  askLoading = true;
  $('askSend').disabled = true;
  input.value = '';
  const historySnapshot = askHistory.slice(-8);
  askHistory.push({ role: 'user', content: q });
  addMsg('user', q, '');
  const pending = addMsg('assistant', '', '', true);
  try {
    const r = await api(`/api/cases/${id}/chat`, {
      method: 'POST',
      body: qs({ question: q, history: JSON.stringify(historySnapshot) }),
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    pending.remove();
    addMsg('assistant', r.answer, r.source || '');
    askHistory.push({ role: 'assistant', content: r.answer });
  } catch (e) {
    pending.remove();
    addMsg('assistant', '抱歉，分析失败：' + e.message, '');
  } finally {
    askLoading = false;
    $('askSend').disabled = false;
    input.focus();
  }
}
function updateLlmFieldsState() {
  const on = $('llmEnabled').value === '1';
  document.querySelectorAll('#llmFields input').forEach(x => { x.disabled = !on; });
  $('llmFields').style.opacity = on ? '1' : '.55';
}
async function loadLlmConfig() {
  try {
    const c = await api('/api/llm/config');
    $('llmEnabled').value = c.enabled ? '1' : '0';
    $('llmBase').value = c.base_url || '';
    $('llmModel').value = c.model || '';
    $('llmKey').value = '';
    $('llmKey').placeholder = c.has_key ? `已保存密钥 ${c.api_key_mask || ''}（留空保持不变）` : '未设置（本地模型可留空）';
    $('llmClearKey').checked = false;
    $('llmTestMsg').textContent = '';
    updateLlmFieldsState();
  } catch (e) {}
}
async function saveLlmConfig() {
  const body = {
    enabled: $('llmEnabled').value,
    base_url: $('llmBase').value,
    model: $('llmModel').value,
    api_key: $('llmKey').value,
    clear_key: $('llmClearKey').checked ? '1' : '0',
  };
  try {
    const r = await api('/api/llm/config', {
      method: 'POST', body: qs(body),
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    });
    $('llmKey').value = '';
    $('llmKey').placeholder = r.has_key ? `已保存密钥 ${r.api_key_mask || ''}（留空保持不变）` : '未设置（本地模型可留空）';
    $('llmClearKey').checked = false;
    toast('已保存领域模型设置');
    updateLlmFieldsState();
    await loadAskCase();
  } catch (e) { toast(e.message); }
}
async function testLlmConfig() {
  const el = $('llmTestMsg');
  el.style.color = 'var(--muted)';
  el.textContent = '正在测试连接…';
  try {
    const r = await api('/api/llm/test', { method: 'POST' });
    el.style.color = r.ok ? 'var(--green)' : 'var(--red)';
    el.textContent = r.ok ? '连接成功：' + (r.reply || '') : '连接失败：' + (r.detail || '未知错误');
  } catch (e) {
    el.style.color = 'var(--red)';
    el.textContent = '连接失败：' + e.message;
  }
}
if ($('llmEnabled')) $('llmEnabled').onchange = updateLlmFieldsState;
if ($('askInput')) {
  $('askInput').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); askSend(); }
  });
}

/* ---------- 轮询 ---------- */
function startPolling() {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    if ($('login').style.display !== 'none') return;
    try {
      const running = await api('/api/cases?status=segmenting');
      if (running.length) {
        hadRunning = true;
        refreshAll();
        if ($('page-segment').classList.contains('active')) loadSegList();
      } else if (hadRunning) {
        hadRunning = false;
        refreshAll();
        if ($('page-segment').classList.contains('active')) loadSegList();
        if ($('page-result').classList.contains('active') || $('page-analysis').classList.contains('active')) loadResultCaseList();
      }
    } catch (e) {}
  }, 2000);
}
function statusText(s) { return { unsegmented: '未分割', segmenting: '分割中', segmented: '已分割', error: '异常' }[s] || s; }
function esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }

/* ---------- 启动 ---------- */
(async () => {
  try { const s = await api('/api/session'); if (s.authorized) enterApp(); else showLogin(); }
  catch (e) { showLogin(); }
})();
