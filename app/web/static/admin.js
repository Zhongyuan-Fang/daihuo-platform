/* ============================================================
   运营后台 —— 生意视角
   ============================================================ */

const gate = document.getElementById('gate');
const shell = document.getElementById('shell');
const pwdEl = document.getElementById('pwd');
const gateBtn = document.getElementById('gateBtn');
const gateNotice = document.getElementById('gateNotice');

const pages = ['overview', 'users', 'contents', 'activity', 'diagnose'];

// ---------- 登录 ----------
async function tryEnter() {
  const pwd = pwdEl.value.trim();
  if (!pwd) return setNotice(gateNotice, 'error', '请输入密码');

  await withLoading(gateBtn, async () => {
    try {
      const data = await api('/api/admin/login', { method: 'POST', body: { password: pwd } });
      localStorage.setItem('adminToken', data.token);
      enterShell();
    } catch (e) {
      setNotice(gateNotice, 'error', e.message);
    }
  });
}

gateBtn.addEventListener('click', tryEnter);
pwdEl.addEventListener('keydown', e => { if (e.key === 'Enter') tryEnter(); });

function enterShell() {
  gate.classList.add('hidden');
  shell.classList.remove('hidden');
  const initial = location.hash.replace('#', '') || 'overview';
  showPage(pages.includes(initial) ? initial : 'overview');
}

// 已有 token 直接进
if (localStorage.getItem('adminToken')) {
  enterShell();
}

// ---------- 页面切换 ----------
const loaders = {
  overview: loadOverview,
  users: loadUsers,
  contents: loadContents,
  activity: loadActivity,
  diagnose: loadDiagnose,
};

function showPage(name) {
  pages.forEach(p => document.getElementById(`page-${p}`).classList.toggle('hidden', p !== name));
  setActiveNav(name);
  history.replaceState(null, '', `#${name}`);
  if (loaders[name]) loaders[name]();
}

document.querySelectorAll('.nav-item[data-page]').forEach(btn => {
  btn.addEventListener('click', () => showPage(btn.dataset.page));
});

document.getElementById('logoutBtn').addEventListener('click', () => {
  localStorage.removeItem('adminToken');
  location.reload();
});

// ============================================================
// 总览
// ============================================================

async function loadOverview() {
  const el = document.getElementById('ovBody');
  el.innerHTML = '<div class="loading">加载中…</div>';

  try {
    const d = await api('/api/admin/overview');
    const { counts, totals, rates, usage } = d;

    const usageMax = Math.max(1, ...usage.map(u => u.n));
    const usageRows = usage.length
      ? usage.map(u => `
          <tr>
            <td>${esc(capLabel(u.capability))}</td>
            <td class="num">${u.n}</td>
            <td style="width:180px;">
              <div class="bar"><i style="width:${u.n / usageMax * 100}%;"></i></div>
            </td>
          </tr>`).join('')
      : '<tr><td colspan="3" style="color:var(--text-faint);text-align:center;padding:20px;">还没有使用记录</td></tr>';

    el.innerHTML = `
      <div class="stat-grid">
        <div class="stat">
          <div class="label">注册用户</div>
          <div class="value">${counts.users}</div>
        </div>
        <div class="stat">
          <div class="label">生成稿件</div>
          <div class="value">${counts.drafts}</div>
        </div>
        <div class="stat">
          <div class="label">总阅读</div>
          <div class="value small">${fmt(totals.reads)}</div>
        </div>
        <div class="stat accent">
          <div class="label">总佣金</div>
          <div class="value">${money(totals.commission)}</div>
        </div>
      </div>

      <div class="stat-grid">
        <div class="stat">
          <div class="label">整体点击率</div>
          <div class="value small">${pct(rates.ctr, 2)}</div>
          <div class="delta ${rates.ctr >= 7.1 ? 'up' : 'down'}">基线 7.1%</div>
        </div>
        <div class="stat">
          <div class="label">整体转化率</div>
          <div class="value small">${pct(rates.cvr, 2)}</div>
          <div class="delta ${rates.cvr >= 4.2 ? 'up' : 'down'}">基线 4.2%</div>
        </div>
        <div class="stat">
          <div class="label">项目数</div>
          <div class="value small">${counts.projects}</div>
        </div>
      </div>

      <div class="card">
        <h3>功能使用排行 <span class="hint">哪个能力最受欢迎</span></h3>
        <table>
          <thead><tr><th>功能</th><th class="num">次数</th><th></th></tr></thead>
          <tbody>${usageRows}</tbody>
        </table>
      </div>`;
  } catch (e) {
    el.innerHTML = `<div class="notice notice-error">${esc(e.message)}</div>`;
  }
}

function capLabel(cap) {
  return {
    intent: '搜索词分析',
    hot: '商品打分',
    select: '选品决策',
    content: '生成测评稿',
    comment: '评论回复',
    stats: '录入数据',
  }[cap] || cap;
}

// ============================================================
// 用户明细
// ============================================================

async function loadUsers() {
  const el = document.getElementById('usersBody');
  el.innerHTML = '<div class="loading">加载中…</div>';

  try {
    const d = await api('/api/admin/users');
    if (!d.items.length) {
      el.innerHTML = '<div class="card"><div class="empty">还没有用户注册</div></div>';
      return;
    }

    const rows = d.items.map(u => `
      <tr>
        <td>${esc(u.display_name || '未命名')}</td>
        <td style="font-family:monospace;font-size:12.5px;color:var(--text-muted);">${esc(maskPhone(u.phone))}</td>
        <td class="num">${u.project_count}</td>
        <td class="num">${u.draft_count}</td>
        <td class="num" style="font-weight:600;">${money(u.commission)}</td>
        <td style="font-size:12px;color:var(--text-faint);">${esc(u.created_at)}</td>
      </tr>`).join('');

    el.innerHTML = `
      <div class="card">
        <h3>用户列表 <span class="hint">共 ${d.items.length} 人</span></h3>
        <table>
          <thead><tr>
            <th>昵称</th><th>手机号</th><th class="num">项目</th>
            <th class="num">稿件</th><th class="num">佣金</th><th>注册时间</th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  } catch (e) {
    el.innerHTML = `<div class="notice notice-error">${esc(e.message)}</div>`;
  }
}

/** 手机号打码，避免截屏泄露 */
function maskPhone(p) {
  if (!p || p.length < 7) return p || '—';
  return p.slice(0, 3) + '****' + p.slice(-4);
}

// ============================================================
// 内容明细
// ============================================================

async function loadContents() {
  const el = document.getElementById('contentsBody');
  el.innerHTML = '<div class="loading">加载中…</div>';

  try {
    const d = await api('/api/admin/contents');
    if (!d.items.length) {
      el.innerHTML = '<div class="card"><div class="empty">还没有用户生成内容</div></div>';
      return;
    }

    const rows = d.items.map(c => `
      <tr>
        <td style="max-width:300px;">
          <div style="font-weight:500;">${esc(c.title || '（无标题）')}</div>
          <div style="font-size:12px;color:var(--text-faint);margin-top:2px;">${esc(c.persona || '')}</div>
        </td>
        <td style="font-size:12.5px;">${esc(c.display_name || '匿名')}</td>
        <td class="num">${c.reads ? fmt(c.reads) : '—'}</td>
        <td class="num">${c.orders ? fmt(c.orders) : '—'}</td>
        <td class="num">${c.commission ? money(c.commission) : '—'}</td>
        <td style="font-size:12px;color:var(--text-faint);">${esc(c.created_at)}</td>
      </tr>`).join('');

    el.innerHTML = `
      <div class="card">
        <h3>稿件列表 <span class="hint">最近 ${d.items.length} 条</span></h3>
        <table>
          <thead><tr>
            <th>标题</th><th>作者</th><th class="num">阅读</th>
            <th class="num">订单</th><th class="num">佣金</th><th>生成时间</th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  } catch (e) {
    el.innerHTML = `<div class="notice notice-error">${esc(e.message)}</div>`;
  }
}

// ============================================================
// 操作流水
// ============================================================

async function loadActivity() {
  const el = document.getElementById('activityBody');
  el.innerHTML = '<div class="loading">加载中…</div>';

  try {
    const d = await api('/api/admin/activity');
    if (!d.items.length) {
      el.innerHTML = '<div class="card"><div class="empty">还没有操作记录</div></div>';
      return;
    }

    const rows = d.items.map(a => `
      <tr>
        <td style="font-size:12px;color:var(--text-faint);white-space:nowrap;">${esc(a.created_at)}</td>
        <td>${esc(a.display_name || '匿名')}</td>
        <td><span class="tag tag-blue">${esc(capLabel(a.capability))}</span></td>
        <td style="font-size:12.5px;color:var(--text-muted);">${esc(a.summary || '')}</td>
      </tr>`).join('');

    el.innerHTML = `
      <div class="card">
        <h3>最近操作 <span class="hint">${d.items.length} 条</span></h3>
        <table>
          <thead><tr><th>时间</th><th>用户</th><th>功能</th><th>详情</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  } catch (e) {
    el.innerHTML = `<div class="notice notice-error">${esc(e.message)}</div>`;
  }
}

// ============================================================
// 全局归因
// ============================================================

async function loadDiagnose() {
  const el = document.getElementById('diagnoseBody');
  el.innerHTML = '<div class="loading">加载中…</div>';

  try {
    const d = await api('/api/admin/diagnose');

    if (!d.ready) {
      el.innerHTML = `<div class="card"><div class="empty">${esc(d.message)}</div></div>`;
      return;
    }

    const r = d.result;
    const scoreColor = r.score >= 78 ? 'var(--down)' : r.score >= 55 ? '#f59e0b' : 'var(--up)';

    const problems = (r.problems || []).map(p => `
      <div style="padding:10px 0;border-bottom:1px solid #f7f2ef;">
        <div style="font-size:13.5px;font-weight:500;">${esc(p.problem || p)}</div>
        ${p.metric ? `<div style="font-size:12px;color:var(--text-muted);margin-top:3px;">
          ${esc(p.metric)} · ${esc(p.baseline || '')} · ${esc(p.impact || '')}
        </div>` : ''}
      </div>`).join('');

    const suggestions = (r.suggestions || []).map(s => `
      <div style="padding:12px 0;border-bottom:1px solid #f7f2ef;">
        <div style="display:flex;gap:8px;align-items:baseline;">
          <span class="tag ${s.priority === 'P0' ? 'tag-high' : 'tag-mid'}">${esc(s.priority)}</span>
          <span style="font-size:13.5px;font-weight:500;">${esc(s.action)}</span>
        </div>
        ${s.reason ? `<div style="font-size:12px;color:var(--text-muted);margin-top:4px;">原因：${esc(s.reason)}</div>` : ''}
        ${s.effect ? `<div style="font-size:12px;color:var(--text-faint);">预期：${esc(s.effect)}</div>` : ''}
      </div>`).join('');

    el.innerHTML = `
      <div class="card">
        <div class="card-head">
          <h3>健康分 <span class="hint">${d.row_count} 篇稿件参与计算</span></h3>
          <span class="badge ${r.engine === 'llm' ? 'badge-ai' : ''}">${r.engine === 'llm' ? 'AI 洞察' : '规则分析'}</span>
        </div>
        <div style="display:flex;align-items:center;gap:24px;margin-bottom:16px;">
          <div style="font-size:52px;font-weight:600;color:${scoreColor};line-height:1;">${r.score}</div>
          <div style="font-size:13px;color:var(--text-muted);line-height:1.8;">
            基准 78<br>
            瓶颈环节：<strong>${esc(r.bottleneck)}</strong>
          </div>
        </div>
        ${r.executive_summary ? `
          <div style="padding:12px 14px;background:var(--bg-soft);border-radius:10px;border-left:3px solid var(--brand);font-size:13px;line-height:1.7;">
            ${esc(r.executive_summary)}
          </div>` : ''}
      </div>

      ${(r.key_insights || []).length ? `
        <div class="card">
          <h3>关键洞察</h3>
          <ul style="margin:0;padding-left:18px;font-size:13px;line-height:1.9;color:var(--text-muted);">
            ${r.key_insights.map(i => `<li>${esc(i)}</li>`).join('')}
          </ul>
        </div>` : ''}

      ${problems ? `<div class="card"><h3>发现的问题</h3>${problems}</div>` : ''}
      ${suggestions ? `<div class="card"><h3>优化建议</h3>${suggestions}</div>` : ''}

      <p style="font-size:12px;color:var(--text-faint);line-height:1.7;">
        这是把所有用户数据汇总后的诊断。单个用户的问题要看他们自己的「我的数据」页。
      </p>`;
  } catch (e) {
    el.innerHTML = `<div class="notice notice-error">${esc(e.message)}</div>`;
  }
}
