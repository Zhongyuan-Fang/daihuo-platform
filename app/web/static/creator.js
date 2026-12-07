/* ============================================================
   创作者端 —— 六个能力的前端交互
   ============================================================ */

// ---------- 登录守卫 ----------
const user = JSON.parse(localStorage.getItem('user') || 'null');
if (!user) location.href = '/';

const displayName = user.display_name || user.phone || '创作者';
document.getElementById('userLine').textContent = displayName;

// 头像用名字首字，中文取第一个汉字，英文取首字母
const avatarEl = document.getElementById('userAvatar');
if (avatarEl) {
  const ch = displayName.trim().charAt(0).toUpperCase();
  avatarEl.textContent = ch || '?';
}

document.getElementById('logoutBtn').addEventListener('click', () => {
  localStorage.removeItem('user');
  location.href = '/';
});

// ---------- 页面切换 ----------
const pages = ['plan', 'intent', 'hot', 'select', 'content', 'comment', 'data'];

function showPage(name) {
  pages.forEach(p => {
    document.getElementById(`page-${p}`).classList.toggle('hidden', p !== name);
  });
  setActiveNav(name);
  history.replaceState(null, '', `#${name}`);
}

document.querySelectorAll('.nav-item[data-page]').forEach(btn => {
  btn.addEventListener('click', () => showPage(btn.dataset.page));
});

const initial = location.hash.replace('#', '') || 'plan';
showPage(pages.includes(initial) ? initial : 'plan');

// ============================================================
// 通用组件：判断依据（Evidence）
// ============================================================

/**
 * 渲染一组"维度 → 权重 → 得分 → 理由"的依据块。
 * 这是整个产品里最重要的一块：让每个分数都能被追溯。
 */
function renderEvidence(list, opt = {}) {
  if (!list || !list.length) return '';
  const title = opt.title || 'AI 是怎么判断的';

  const rows = list.map(e => {
    const s = Number(e.score || 0);
    const cls = s >= 0.75 ? '' : s >= 0.4 ? 'is-mid' : 'is-low';
    const weightTxt = e.weight != null ? `<em>${Math.round(e.weight * 100)}%</em>` : '';
    const why = e.reason || e.desc || '';
    return `
      <div class="ev-row">
        <div class="ev-name">${esc(e.label)}${weightTxt}</div>
        <div class="ev-track">
          <div class="ev-bar ${cls}"><i style="width:${Math.min(100, s * 100)}%"></i></div>
          <div class="ev-why">${esc(why)}</div>
        </div>
        <div class="ev-score">${s.toFixed(2)}</div>
      </div>`;
  }).join('');

  return `
    <div class="ev-box ${opt.plain ? 'is-plain' : ''}">
      <div class="ev-head"><span class="ev-arrow">↳</span>${esc(title)}</div>
      ${rows}
    </div>`;
}

/** 评分标准（可折叠），让用户随时能查"这个分数按什么算" */
function renderStandard(standard, verdicts) {
  if (!standard || !standard.length) return '';
  const rows = standard.map(s => `
    <tr>
      <td><strong>${esc(s.label)}</strong></td>
      <td class="num">${Math.round(s.weight * 100)}%</td>
      <td style="color:var(--text-faint);">${esc(s.desc || '')}</td>
    </tr>`).join('');

  const vRows = (verdicts || []).map(v => `
    <tr>
      <td class="num" style="text-align:left;">${esc(v.range)}</td>
      <td><strong>${esc(v.verdict)}</strong></td>
      <td style="color:var(--text-faint);">${esc(v.advice || '')}</td>
    </tr>`).join('');

  const id = 'std-' + Math.random().toString(36).slice(2, 8);

  return `
    <button class="std-toggle" data-std="${id}">查看评分标准 ▾</button>
    <div class="std-panel hidden" id="${id}">
      <div style="font-weight:600;color:var(--text-mid);">分数由这几项加权得出</div>
      <table>
        <thead><tr><th>维度</th><th class="num">权重</th><th>判断什么</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
      ${vRows ? `
        <div style="font-weight:600;color:var(--text-mid);margin-top:14px;">分数区间怎么解读</div>
        <table>
          <thead><tr><th>分数</th><th>判定</th><th>建议</th></tr></thead>
          <tbody>${vRows}</tbody>
        </table>` : ''}
    </div>`;
}

/** 结论条：一句话说"所以我要做什么" */
function renderVerdict(verdict, advice, ok) {
  return `<div class="verdict-bar ${ok ? '' : 'is-bad'}">
      <span>${ok ? '✓' : '!'}</span>
      <span><b>${esc(verdict)}</b>${advice ? ' — ' + esc(advice) : ''}</span>
    </div>`;
}

// 标准面板的展开/收起（事件委托，动态内容也能用）
document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-std]');
  if (!btn) return;
  const panel = document.getElementById(btn.dataset.std);
  if (!panel) return;
  const open = !panel.classList.contains('hidden');
  panel.classList.toggle('hidden', open);
  btn.textContent = open ? '查看评分标准 ▾' : '收起评分标准 ▴';
});

// ============================================================
// ⚡ 一键带货方案
// ============================================================

document.querySelectorAll('.chip[data-plan-example]').forEach(chip => {
  chip.addEventListener('click', () => {
    document.getElementById('planQuery').value = chip.dataset.planExample;
    runPlan(document.getElementById('planBtn'));
  });
});

document.getElementById('planBtn').addEventListener('click', (e) => runPlan(e.target));

document.getElementById('planQuery').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault();
    runPlan(document.getElementById('planBtn'));
  }
});

async function runPlan(btn) {
  const query = document.getElementById('planQuery').value.trim();
  if (!query) return alert('先输入一个搜索词，比如：宠物毛多家里怎么清理');

  await withLoading(btn, async () => {
    try {
      const data = await api('/api/plan/run', {
        method: 'POST',
        body: {
          query,
          products: document.getElementById('planProducts').value.trim(),
          audience: document.getElementById('planAudience').value.trim(),
          budget: document.getElementById('planBudget').value.trim(),
          min_rate: parseFloat(document.getElementById('planRate').value) || 0,
          generate_content: true,
        },
      });
      renderPlan(data);
      document.getElementById('planResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      document.getElementById('planResult').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
}

function renderPlan(data) {
  const el = document.getElementById('planResult');
  if (!data.ok) {
    el.innerHTML = `<div class="notice notice-error">${esc(data.error || '生成失败')}</div>`;
    return;
  }

  const stages = data.stages || [];

  // ---- 顶部流程图：让人一眼看到"这是一条完整工作流" ----
  const flow = `
    <div class="flow">
      ${stages.map(s => `
        <div class="flow-step ${s.skipped ? 'is-skip' : 'is-done'}">
          <div class="flow-num">${s.order}</div>
          <div class="flow-title">${esc(s.title)}</div>
          <div class="flow-gain">${esc(s.gain)}</div>
        </div>`).join('')}
    </div>`;

  // ---- 每一步的详情 ----
  const stageCards = stages.map(s => {
    let extra = '';

    if (s.key === 'topic') {
      extra = `
        ${renderEvidence(s.evidence, { title: '这个意向分是怎么算出来的' })}
        ${renderStandard(s.standard, null)}
        ${renderVerdict(s.conclusion, s.detail, s.worth_doing)}`;

    } else if (s.key === 'products') {
      if (s.skipped) {
        extra = `<div class="stage-detail">${esc(s.detail)}</div>`;
      } else {
        const cand = (s.candidates || []).map(r => `
          <tr>
            <td><strong>${esc(r.name)}</strong></td>
            <td class="num">${money(r.price)}</td>
            <td class="num">${fmt(r.sales)}</td>
            <td class="num">${(r.rate * 100).toFixed(0)}%</td>
            <td class="num">${r.heat}</td>
            <td style="font-size:12.3px;color:var(--text-muted);line-height:1.6;">${esc(r.verdict_text || '')}</td>
          </tr>`).join('');
        extra = `
          <table style="margin-top:10px;">
            <thead><tr>
              <th>商品</th><th class="num">价格</th><th class="num">月销</th>
              <th class="num">佣金</th><th class="num">热度</th><th>结论</th>
            </tr></thead>
            <tbody>${cand}</tbody>
          </table>
          ${renderEvidence(s.evidence, { title: '排在首位那个商品，分是怎么打的', plain: true })}
          ${renderStandard(s.standard, null)}`;
      }

    } else if (s.key === 'combo') {
      const c = s.combo || {};
      const roles = (c.roles || []).map((r, i) => `
        <div class="role-item">
          <span class="role-badge ${i === 0 ? '' : 'is-second'}">${i === 0 ? '主推' : i === 1 ? '备选' : '补充'}</span>
          <strong style="flex:0 0 auto;">${esc(r.name)}</strong>
          <span style="color:var(--text-muted);flex:1;min-width:0;">${esc(r.role)}</span>
          ${r.total ? `<span class="num" style="color:var(--text-faint);">${r.total} 分</span>` : ''}
        </div>`).join('');

      extra = `
        <div class="stage-detail">${esc(s.detail || '')}</div>
        ${roles ? `<div class="role-list">${roles}</div>` : ''}
        ${c.dropped && c.dropped.length ? `
          <div style="font-size:12px;color:var(--text-faint);margin-top:8px;">
            已排除：${c.dropped.map(esc).join('、')}
          </div>` : ''}
        ${c.suggestion ? `<div class="stage-detail" style="margin-top:6px;">${esc(c.suggestion)}</div>` : ''}
        ${renderEvidence(s.evidence, { title: '主推款为什么排第一', plain: true })}
        ${renderStandard(s.standard, null)}`;

    } else if (s.key === 'content') {
      const c = data.content;
      if (c) {
        const r = c.result || {};
        extra = `
          <div style="margin-top:10px;padding:14px 16px;background:#fffcfb;
                      border:1px solid var(--border);border-radius:10px;">
            <div style="font-size:11.5px;color:var(--text-faint);margin-bottom:6px;">推荐标题</div>
            <div style="font-size:15.5px;font-weight:650;margin-bottom:12px;">${esc(r.title)}</div>
            <div style="font-size:11.5px;color:var(--text-faint);margin-bottom:6px;">
              正文 ${r.word_count || 0} 字
              ${c.compliance_passed ? '<span class="tag tag-ok" style="margin-left:6px;">合规自检通过</span>'
                                    : '<span class="tag tag-high" style="margin-left:6px;">有词需人工确认</span>'}
            </div>
            <div class="article" style="max-height:320px;">${esc(r.body)}</div>
            <div style="display:flex;gap:8px;margin-top:12px;">
              <button class="btn btn-primary" id="planCopyBody" style="padding:7px 16px;font-size:12.5px;">复制全文</button>
              <button class="btn btn-ghost" id="planGoContent" style="padding:7px 16px;font-size:12.5px;">去微调参数</button>
            </div>
          </div>`;
      } else {
        extra = `<div class="stage-detail">${esc(s.detail || '')}</div>`;
      }
    }

    return `
      <div class="stage ${s.skipped ? 'is-skip' : ''}">
        <div class="stage-head">
          <span class="stage-title">${s.order}. ${esc(s.title)}</span>
          <span class="stage-gain">${esc(s.gain)}</span>
        </div>
        <div class="stage-conclusion">${esc(s.conclusion)}</div>
        ${extra}
      </div>`;
  }).join('');

  // ---- 顶部建议 ----
  const headline = data.worth_doing
    ? `<div class="notice notice-ok" style="margin-bottom:16px;">
         ✓ 这个选题值得写。<b>${esc(data.recommendation || '')}</b>
       </div>`
    : `<div class="notice notice-warn" style="margin-bottom:16px;">
         ⚠️ 这个选题不建议做。<b>${esc(data.recommendation || '')}</b>
       </div>`;

  el.innerHTML = `
    ${headline}
    ${flow}
    ${stageCards}
    <p style="font-size:12px;color:var(--text-faint);line-height:1.7;">
      每一步的判断依据都写在下面了。如果你不同意某一步的结论，
      可以回到「分步调整」里自己改参数重跑。
    </p>`;

  // 稿子操作按钮
  const copyBtn = document.getElementById('planCopyBody');
  if (copyBtn && data.content) {
    copyBtn.addEventListener('click', () => copyText(data.content.result.body, copyBtn));
  }
  const goBtn = document.getElementById('planGoContent');
  if (goBtn && data.content) {
    goBtn.addEventListener('click', () => {
      const s = (data.selected || [])[0] || {};
      document.getElementById('cProduct').value = s.name || '';
      document.getElementById('cPrice').value = s.price ? String(Math.round(s.price)) : '';
      showPage('content');
    });
  }
}

// ============================================================
// ① 搜索词分析
// ============================================================

document.getElementById('intentDemo').addEventListener('click', () => {
  document.getElementById('intentInput').value =
    '无线吸尘器哪个牌子好\n戴森V15和追觅V16对比\n宠物毛多家里怎么清理\n有娃家庭 除螨仪 推荐\n什么是量子力学';
});

document.getElementById('intentBtn').addEventListener('click', async (e) => {
  const input = document.getElementById('intentInput').value.trim();
  if (!input) return alert('先贴几个搜索词');

  await withLoading(e.target, async () => {
    try {
      const data = await api('/api/intent/analyze', {
        method: 'POST', body: { queries: input }
      });
      renderIntent(data);
    } catch (err) {
      document.getElementById('intentResult').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
});

function renderIntent(data) {
  const el = document.getElementById('intentResult');
  if (!data.results.length) {
    el.innerHTML = '<div class="card"><div class="empty">没有解析出搜索词</div></div>';
    return;
  }

  const isLLM = data.engine === 'llm';

  // 每个词一张卡：结论 + 分 + 依据，而不是只给一个数字
  const cards = data.results.map(r => {
    const s = Number(r.score || 0);
    const good = s >= 0.6;
    const level = s >= 0.8 ? 'high' : s >= 0.6 ? 'mid' : s >= 0.4 ? 'low' : 'low';
    const srcTag = r.source === 'rule'
      ? '<span class="tag tag-low" style="font-weight:500;">规则引擎</span>' : '';

    return `
      <div class="card">
        <div style="display:flex;align-items:flex-start;gap:12px;flex-wrap:wrap;">
          <div style="flex:1;min-width:200px;">
            <div style="font-size:15px;font-weight:650;margin-bottom:5px;">
              ${esc(r.query)} ${srcTag}
            </div>
            <div style="font-size:12.5px;color:var(--text-muted);">
              品类：${esc(r.category || '—')}
              ${r.angle ? ` · 建议角度：${esc(r.angle)}` : ''}
            </div>
          </div>
          <div style="text-align:right;">
            <div class="num" style="font-size:26px;font-weight:800;line-height:1;
                        color:${good ? 'var(--up)' : 'var(--text-faint)'};">
              ${s.toFixed(2)}
            </div>
            <span class="tag tag-${level}" style="margin-top:5px;">${esc(r.verdict || '')}</span>
          </div>
        </div>
        ${renderVerdict(r.verdict || '', r.advice || '', good)}
        ${renderEvidence(r.evidence, { title: '这个分数是怎么算出来的' })}
        ${r.reason ? `<div style="font-size:12px;color:var(--text-faint);margin-top:8px;">
          AI 总结：${esc(r.reason)}</div>` : ''}
      </div>`;
  }).join('');

  const noticeHtml = data.notice
    ? `<div class="notice notice-warn" style="margin-bottom:14px;">${esc(data.notice)}</div>`
    : '';

  el.innerHTML = `
    ${noticeHtml}
    <div class="stat-grid">
      <div class="stat">
        <div class="label">总词数</div>
        <div class="value">${data.total}</div>
      </div>
      <div class="stat accent">
        <div class="label">强意向词</div>
        <div class="value">${data.high_value.length}</div>
        <div class="delta">意向分 ≥ 0.70</div>
      </div>
    </div>

    <div class="card" style="padding-bottom:10px;">
      <div class="card-head">
        <h3>评分标准 <span class="hint">每个词的分数都按这套规则算</span></h3>
        <span class="badge ${isLLM ? 'badge-ai' : ''}">
          ${isLLM ? 'AI 语义判断' : '本地规则'}
        </span>
      </div>
      ${renderStandard(data.standard, data.verdicts)}
    </div>

    ${cards}`;
}

// ============================================================
// ② 热品趋势（热需求抓取 + 商品打分）
// ============================================================

// 2.1 手动打分（保留）
document.getElementById('hotDemo').addEventListener('click', () => {
  document.getElementById('hotInput').value =
    '戴森V15 ¥4299 月销3200 佣金12%\n石头H7,2699,8900,18\n小米米家2 | 899 | 21000件 | 8%';
});

document.getElementById('hotBtn').addEventListener('click', async (e) => {
  const input = document.getElementById('hotInput').value.trim();
  if (!input) return alert('先贴商品清单');

  await withLoading(e.target, async () => {
    try {
      const data = await api('/api/products/hot', { method: 'POST', body: { products: input } });
      renderHot(data);
    } catch (err) {
      document.getElementById('hotResult').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
});

function renderHot(data) {
  const el = document.getElementById('hotResult');
  if (!data.results.length) {
    el.innerHTML = '<div class="card"><div class="empty">没有解析出商品，检查格式</div></div>';
    return;
  }

  // 每个商品一张卡：分数 + 四维依据 + 一句结论
  const cards = data.results.map(r => {
    const riskTag = r.risk
      ? `<span class="tag tag-high">${esc(r.risk)}</span>`
      : '<span class="tag tag-ok">合规通过</span>';

    return `
      <div class="card">
        <div style="display:flex;align-items:flex-start;gap:12px;flex-wrap:wrap;">
          <div style="flex:1;min-width:200px;">
            <div style="font-size:15px;font-weight:650;margin-bottom:5px;">${esc(r.name)}</div>
            <div style="font-size:12.5px;color:var(--text-muted);">
              ${money(r.price)} · 月销 ${fmt(r.sales)} · 佣金 ${(r.rate * 100).toFixed(0)}%
              ${r.commission_est ? ` · 月佣金估算 ${money(r.commission_est)}` : ''}
            </div>
          </div>
          <div style="text-align:right;">
            <div class="num" style="font-size:26px;font-weight:800;line-height:1;">${r.heat}</div>
            <div style="font-size:11px;color:var(--text-faint);margin-top:2px;">热度分</div>
          </div>
        </div>
        <div style="margin-top:9px;">${riskTag}</div>
        ${renderEvidence(r.evidence, { title: '这个热度分是怎么打的' })}
        ${r.verdict ? `<div class="verdict-bar ${r.risk ? 'is-bad' : ''}">
          <span>${r.risk ? '!' : '✓'}</span><span><b>${esc(r.verdict)}</b></span>
        </div>` : ''}
      </div>`;
  }).join('');

  el.innerHTML = `
    <div class="card" style="padding-bottom:10px;">
      <div class="card-head">
        <h3>打分标准 <span class="hint">每个商品都按这套规则打分</span></h3>
      </div>
      <p style="font-size:12.5px;color:var(--text-faint);margin-bottom:4px;">
        ${esc(data.summary)}。热度是本批内相对值，最高的为 100，用来横向比较，不代表绝对销量。
      </p>
      ${renderStandard(data.standard, null)}
    </div>
    ${cards}`;
}

// 2.2 热需求抓取（新增）
document.getElementById('hotSuggestBtn').addEventListener('click', async (e) => {
  const seed = document.getElementById('hotSeed').value.trim();
  if (!seed) return alert('先输入种子词');

  await withLoading(e.target, async () => {
    try {
      const data = await api('/api/products/hot-suggest', { method: 'POST', body: { seed } });
      renderHotSuggest(data);
    } catch (err) {
      document.getElementById('hotSuggestResult').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
});

function renderHotSuggest(data) {
  const el = document.getElementById('hotSuggestResult');
  const items = data.items || [];
  const isLLM = data.engine === 'llm';

  if (!items.length) {
    el.innerHTML = `<div class="card"><div class="empty">${esc(data.notice || '没有抓取到热词')}</div></div>`;
    return;
  }

  const high = items.filter(r => r.purchase_intent >= 0.7).length;
  const rows = items.map(r => {
    const pct = Math.round((r.purchase_intent || 0) * 100);
    return `
      <tr>
        <td><strong>${esc(r.keyword)}</strong></td>
        <td>
          <span class="tag ${pct >= 70 ? 'tag-high' : pct >= 45 ? 'tag-blue' : 'tag-low'}">
            ${pct}%
          </span>
          <div class="bar-mini"><i style="width:${pct}%;"></i></div>
        </td>
        <td>${esc(r.category || '—')}</td>
        <td style="font-size:12.5px;max-width:220px;line-height:1.65;">${esc(r.content_angle || '—')}</td>
        <td style="font-size:12px;color:var(--text-faint);">${esc(r.trend || '—')}</td>
      </tr>`;
  }).join('');

  el.innerHTML = `
    <div class="stat-grid">
      <div class="stat">
        <div class="label">热词总数</div>
        <div class="value">${data.total}</div>
      </div>
      <div class="stat accent">
        <div class="label">强购买意向</div>
        <div class="value">${high}</div>
        <div class="hint">意向分 ≥ 70%</div>
      </div>
    </div>
    <div class="card">
      <div class="card-head">
        <h3>热需求榜单</h3>
        <span class="badge ${isLLM ? 'badge-ai' : ''}">${isLLM ? 'AI 需求解读' : '规则排序'}</span>
      </div>
      ${data.notice ? `<div class="notice notice-warn" style="margin-bottom:12px;">${esc(data.notice)}</div>` : ''}
      <table>
        <thead><tr>
          <th>热词</th><th>购买意向</th><th>品类</th><th>建议内容角度</th><th>趋势</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p style="margin-top:14px;font-size:12px;color:var(--text-faint);line-height:1.7;">
        数据来自淘宝搜索建议，反映用户近期搜索热度；数值为热度等级，不代表实际销量。标注「强购买意向」的词适合优先做内容。
      </p>
    </div>`;
}

// ============================================================
// ③ 选品决策
// ============================================================

document.getElementById('selBtn').addEventListener('click', async (e) => {
  const queries = document.getElementById('selQueries').value.trim();
  const products = document.getElementById('selProducts').value.trim();
  if (!queries || !products) return alert('搜索词和商品清单都要填');

  await withLoading(e.target, async () => {
    try {
      const data = await api('/api/select/run', {
        method: 'POST',
        body: {
          queries,
          products,
          audience: document.getElementById('selAudience').value.trim(),
          budget: document.getElementById('selBudget').value.trim(),
          min_rate: parseFloat(document.getElementById('selRate').value) || 0,
        }
      });
      renderSelect(data);
    } catch (err) {
      document.getElementById('selResult').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
});

function renderSelect(data) {
  const el = document.getElementById('selResult');
  if (!data.results.length) {
    el.innerHTML = '<div class="card"><div class="empty">没有解析出结果</div></div>';
    return;
  }
  const isLLM = data.engine === 'llm';
  const gate = data.gate || {};

  // 入选的排前面，每个都写清"为什么入选/为什么淘汰"
  const cards = data.results.map((r, i) => {
    const passTag = r.passed
      ? '<span class="tag tag-ok">过门槛</span>'
      : '<span class="tag tag-low">未过门槛</span>';

    return `
      <div class="card" style="${r.passed ? '' : 'opacity:0.72;'}">
        <div style="display:flex;align-items:flex-start;gap:12px;flex-wrap:wrap;">
          <div style="flex:1;min-width:200px;">
            <div style="font-size:15px;font-weight:650;margin-bottom:5px;">
              ${r.passed && i === 0 ? '🥇 ' : ''}${esc(r.name)} ${passTag}
            </div>
            <div style="font-size:12.5px;color:var(--text-muted);">
              ${money(r.price)}
              ${r.commission_est ? ` · 月佣金估算 ${money(r.commission_est)}` : ''}
              ${isLLM && r.llm_score ? ` · AI 推荐分 ${r.llm_score}` : ''}
            </div>
          </div>
          <div style="text-align:right;">
            <div class="num" style="font-size:26px;font-weight:800;line-height:1;">${r.total}</div>
            <div style="font-size:11px;color:var(--text-faint);margin-top:2px;">综合分</div>
          </div>
        </div>

        ${r.risk_note ? `<div class="notice notice-warn" style="margin:10px 0 0;">
          ⚠ ${esc(r.risk_note)}</div>` : ''}

        ${renderEvidence(r.evidence, { title: '这个综合分是怎么算的' })}

        ${r.why ? `<div class="verdict-bar ${r.passed ? '' : 'is-bad'}" style="margin-top:9px;">
          <span>${r.passed ? '✓' : '!'}</span>
          <span><b>${esc(r.verdict || '')}</b> — ${esc(r.why)}</span>
        </div>` : ''}

        ${r.content_angle && r.content_angle !== '—' ? `
          <div style="font-size:12px;color:var(--text-faint);margin-top:7px;">
            建议内容：${esc(r.content_angle)}
            ${r.fit_audience && r.fit_audience !== '—' ? ` · 适合：${esc(r.fit_audience)}` : ''}
          </div>` : ''}
      </div>`;
  }).join('');

  el.innerHTML = `
    ${data.notice ? `<div class="notice notice-warn" style="margin-bottom:14px;">${esc(data.notice)}</div>` : ''}

    <div class="card" style="padding-bottom:10px;">
      <div class="card-head">
        <h3>选品标准 <span class="hint">${esc(data.summary)}</span></h3>
        <span class="badge ${isLLM ? 'badge-ai' : ''}">${isLLM ? 'AI 辅助排序' : '规则排序'}</span>
      </div>
      <div style="font-size:12.5px;color:var(--text-muted);line-height:1.8;">
        过门槛的条件：佣金率 ≥ ${gate.min_rate ?? '—'}% ·
        价格在 ${esc(gate.budget || '—')} 区间内 · 无合规风险
      </div>
      ${renderStandard(data.standard, null)}
    </div>

    ${cards}

    <p style="font-size:12px;color:var(--text-faint);line-height:1.7;">
      月佣金是保守估算（月销 × 1% 转化 × 售价 × 佣金率），用于横向比较，不是财务预测。
    </p>`;
}

// ============================================================
// ④ 生成测评稿
// ============================================================

let selectedDraft = null;

// 加载人设选项
(async () => {
  try {
    const data = await api('/api/content/personas');
    const sel = document.getElementById('cPersona');
    sel.innerHTML = data.personas.map(p => `<option>${esc(p)}</option>`).join('');
  } catch { /* 忽略，用默认 */ }
})();

// ============ 一句话直出：自动拆参数 → 生成完整稿件 ============
async function runAsk(text, btn) {
  const t = (text || '').trim();
  if (!t) return alert('先说一句话，比如：帮石头H7写一篇有猫家庭的测评');

  const parsedBox = document.getElementById('askParsed');
  parsedBox.classList.remove('hidden');
  parsedBox.innerHTML = '<span class="ask-loading">正在理解你的需求…</span>';

  await withLoading(btn, async () => {
    try {
      const data = await api('/api/content/ask', { method: 'POST', body: { text: t } });
      if (!data.ok) throw new Error(data.error || '解析失败');

      const p = data.parsed || {};
      parsedBox.innerHTML = `
        <div class="ask-tags">
          <span class="ask-tag"><b>商品</b>${esc(p.product || '—')}</span>
          <span class="ask-tag"><b>价格</b>${esc(p.price || '未提')}</span>
          <span class="ask-tag"><b>人群</b>${esc(p.audience || '大众')}</span>
          <span class="ask-tag"><b>风格</b>${esc(p.persona || '理性测评')}</span>
          <span class="ask-tag"><b>角度</b>${esc(p.angle || '清单推荐')}</span>
          ${p.source === 'llm' ? '<span class="ask-tag ask-tag-ai">AI 识别</span>' : ''}
        </div>`;

      // 顺手把拆出来的结果回填到下面的表单，用户想微调可以直接改
      document.getElementById('cProduct').value = p.product || '';
      document.getElementById('cPrice').value = p.price || '';
      document.getElementById('cParams').value = p.params || '';
      document.getElementById('cCompetitors').value = p.competitors || '';
      document.getElementById('cAudience').value = p.audience || '';
      document.getElementById('cAngle').value = p.angle || '';
      if (p.persona) {
        const sel = document.getElementById('cPersona');
        if ([...sel.options].some(o => o.value === p.persona)) sel.value = p.persona;
      }

      renderContent(data);
      document.getElementById('cResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      parsedBox.innerHTML = `<span class="notice notice-error">${esc(err.message)}</span>`;
    }
  });
}

document.getElementById('askBtn').addEventListener('click', (e) => {
  runAsk(document.getElementById('askText').value, e.target);
});

document.getElementById('askText').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault();
    runAsk(e.target.value, document.getElementById('askBtn'));
  }
});

document.querySelectorAll('.chip[data-example]').forEach(chip => {
  chip.addEventListener('click', () => {
    const txt = chip.dataset.example;
    document.getElementById('askText').value = txt;
    runAsk(txt, document.getElementById('askBtn'));
  });
});

document.getElementById('cDemo').addEventListener('click', () => {
  document.getElementById('cProduct').value = '石头H7 无线吸尘器';
  document.getElementById('cPrice').value = '2699';
  document.getElementById('cParams').value = '吸力:150AW\n续航:70分钟\n重量:1.6kg\n尘杯:0.6L\n噪音:78dB';
  document.getElementById('cCompetitors').value = '戴森V15 ¥4299\n小米米家 ¥899';
  document.getElementById('cAudience').value = '有娃家庭';
  document.getElementById('cAngle').value = '多品牌横评 + 参数表';
});

document.getElementById('cBtn').addEventListener('click', async (e) => {
  const product = document.getElementById('cProduct').value.trim();
  if (!product) return alert('商品名必填，或者直接用上面的「一句话直出」');

  await withLoading(e.target, async () => {
    try {
      const data = await api('/api/content/generate', {
        method: 'POST',
        body: {
          product,
          price: document.getElementById('cPrice').value.trim(),
          params: document.getElementById('cParams').value.trim(),
          competitors: document.getElementById('cCompetitors').value.trim(),
          persona: document.getElementById('cPersona').value,
          audience: document.getElementById('cAudience').value.trim(),
          angle: document.getElementById('cAngle').value.trim(),
        }
      });
      renderContent(data);
    } catch (err) {
      document.getElementById('cResult').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
});

function renderContent(data) {
  const r = data.result;
  const el = document.getElementById('cResult');

  let compliance = '';
  if (data.auto_fixed) {
    compliance += `<div class="notice notice-info">
        ✨ 已自动改写 ${data.auto_fixed} 轮，消除了极限词，可以直接用。
      </div>`;
  }
  if (data.notice && !data.auto_fixed) {
    compliance += `<div class="notice notice-info">${esc(data.notice)}</div>`;
  }
  if (!data.compliance_passed) {
    compliance += `<div class="notice notice-warn">
         ⚠️ 仍有极限词需人工确认：
         ${(r.compliance?.warnings || []).map(w => esc(typeof w === 'string' ? w : w.word || w.text || '')).join('；')}
       </div>`;
  }
  if (r.unverified_numbers && r.unverified_numbers.length) {
    compliance += `<div class="notice notice-warn">
         🔍 正文含未核实参数：${r.unverified_numbers.map(esc).join('、')}，发布前请到官方页面核对。
       </div>`;
  }

  const candidates = (r.candidates || []).map(c => `
    <div style="display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid #f7f2ef;">
      <span style="flex:1;font-size:13.5px;">${esc(c)}</span>
      <button class="btn btn-ghost" style="padding:4px 10px;font-size:12px;"
              onclick="copyText(${JSON.stringify(c).replace(/"/g, '&quot;')}, this)">复制</button>
    </div>`).join('');

  el.innerHTML = `
    ${compliance}
    <div class="card">
      <h3>推荐标题</h3>
      <div style="font-size:16px;font-weight:600;margin-bottom:14px;color:#1e293b;">
        ${esc(r.title)}
      </div>
      <div style="font-size:12px;color:var(--text-faint);margin-bottom:8px;">其他候选（点复制）</div>
      ${candidates}
    </div>

    <div class="card">
      <h3>
        正文 <span class="hint">${r.word_count || 0} 字</span>
        <button class="btn btn-ghost" id="copyBody" style="margin-left:auto;padding:4px 12px;font-size:12px;">
          复制全文
        </button>
      </h3>
      <div class="article" id="bodyText">${esc(r.body)}</div>
    </div>

    ${r.tags && r.tags.length ? `
    <div class="card">
      <h3>建议标签</h3>
      <div>${r.tags.map(t => `<span class="tag tag-blue" style="margin-right:6px;">${esc(t)}</span>`).join('')}</div>
    </div>` : ''}

    <p style="font-size:12px;color:var(--text-faint);line-height:1.7;">
      这是结构化底稿，交付前建议按你的账号人设做一遍口语化改写。机器写的长文一眼能看出来。
    </p>`;

  const copyBtn = document.getElementById('copyBody');
  if (copyBtn) {
    copyBtn.addEventListener('click', () => copyText(r.body, copyBtn));
  }
}

// ============================================================
// ⑤ 评论回复
// ============================================================

document.getElementById('cmDemo').addEventListener('click', () => {
  document.getElementById('cmProduct').value = '石头H7 无线吸尘器';
  document.getElementById('cmPrice').value = '¥2699';
  document.getElementById('cmInput').value =
    '这个多少钱\n比戴森好吗\n我家有猫能用吗\n已拍\n智商税吧\n有没有优惠';
});

document.getElementById('cmBtn').addEventListener('click', async (e) => {
  const input = document.getElementById('cmInput').value.trim();
  if (!input) return alert('先贴评论内容');

  await withLoading(e.target, async () => {
    try {
      const data = await api('/api/content/comment', {
        method: 'POST',
        body: {
          comments: input,
          product: document.getElementById('cmProduct').value.trim() || '这款',
          price: document.getElementById('cmPrice').value.trim(),
        }
      });
      renderComment(data);
    } catch (err) {
      // 评论接口在 content 路由下可能不存在，退化处理
      document.getElementById('cmResult').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
});

function renderComment(data) {
  const el = document.getElementById('cmResult');
  const items = data.results || [];
  const isLLM = data.engine === 'llm';

  // 意图 → 标签配色
  const intentTag = (r) => {
    if (r.escalate) return 'tag-high';
    if (r.buy_signal >= 0.8) return 'tag-high';
    if (r.buy_signal >= 0.5) return 'tag-blue';
    if (r.intent === '无购买意向') return 'tag-low';
    return 'tag-blue';
  };

  const rows = items.map((r, i) => {
    const sig = Math.round((r.buy_signal || 0) * 100);
    const sentiIcon = r.sentiment === 'positive' ? '😊'
      : r.sentiment === 'negative' ? '😠' : '😐';

    return `
      <tr>
        <td style="max-width:170px;">
          <div style="font-size:13px;">${esc(r.comment)}</div>
          ${r.note ? `<div style="font-size:11.5px;color:var(--text-faint);margin-top:3px;line-height:1.5;">${esc(r.note)}</div>` : ''}
        </td>
        <td>
          <span class="tag ${intentTag(r)}">${esc(r.intent)}</span>
          <div style="margin-top:5px;font-size:11px;color:var(--text-faint);">
            ${sentiIcon} 信号 ${sig}%
          </div>
          <div class="bar-mini"><i style="width:${sig}%"></i></div>
        </td>
        <td style="max-width:300px;">
          ${r.reply
            ? `<div style="font-size:13px;line-height:1.65;">${esc(r.reply)}</div>
               <button class="btn btn-mini cm-copy" data-i="${i}">复制</button>`
            : '<span style="font-size:12.5px;color:var(--text-faint);">建议不回复</span>'}
        </td>
        <td style="white-space:nowrap;">
          ${r.escalate ? '<span class="tag tag-high">转人工</span>' : ''}
        </td>
      </tr>`;
  }).join('');

  el.innerHTML = `
    ${data.notice ? `<div class="notice notice-warn">${esc(data.notice)}</div>` : ''}
    <div class="stat-grid">
      <div class="stat">
        <div class="label">评论总数</div>
        <div class="value">${data.total || items.length}</div>
      </div>
      <div class="stat">
        <div class="label">需要回复</div>
        <div class="value">${data.reply_needed ?? '—'}</div>
      </div>
      <div class="stat accent">
        <div class="label">可转化线索</div>
        <div class="value">${data.hot_leads ?? '—'}</div>
        <div class="hint">购买信号 ≥ 60%</div>
      </div>
      <div class="stat">
        <div class="label">需转人工</div>
        <div class="value" style="color:var(--up);">${data.escalate ?? 0}</div>
      </div>
    </div>
    <div class="card">
      <div class="card-head">
        <h3>逐条话术</h3>
        <span class="badge ${isLLM ? 'badge-ai' : ''}">${isLLM ? 'AI 语义理解' : '本地规则'}</span>
      </div>
      <table>
        <thead><tr><th>评论 / 判断</th><th>意图</th><th>建议回复</th><th></th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p style="margin-top:14px;font-size:12px;color:var(--text-faint);line-height:1.7;">
        标注「转人工」的必须人工处理，不要硬推。回复里不承诺具体优惠金额，一律以商品页显示为准。
      </p>
    </div>`;

  el.querySelectorAll('.cm-copy').forEach(btn => {
    btn.addEventListener('click', () => {
      const r = items[Number(btn.dataset.i)];
      copyText(r.reply, btn);
    });
  });
}

// ============================================================
// ⑥ 我的数据
// ============================================================

// 日期默认今天
const dayInput = document.getElementById('dataDay');
dayInput.value = new Date().toLocaleDateString('sv-SE');  // sv-SE 天然是 YYYY-MM-DD

document.getElementById('dataDemo').addEventListener('click', () => {
  document.getElementById('dataInput').value =
    '吸尘器横评｜2699价位怎么选,12000,940,52,138000\n宠物毛清洁实测,8500,710,61,164000\n戴森vs追觅对比,23000,1180,29,78000';
});

// ---------- 第一步：检查（只解析不写库） ----------
document.getElementById('dataPreviewBtn').addEventListener('click', async (e) => {
  const text = document.getElementById('dataInput').value.trim();
  if (!text) return alert('先粘贴数据');

  await withLoading(e.target, async () => {
    try {
      const data = await api('/api/stats/bulk', {
        method: 'POST',
        body: { text, dry_run: true, day: dayInput.value },
      });
      renderPreview(data);
    } catch (err) {
      document.getElementById('dataPreview').innerHTML =
        `<div class="notice notice-error">${esc(err.message)}</div>`;
    }
  });
});

function renderPreview(data) {
  const el = document.getElementById('dataPreview');
  if (!data.rows.length) {
    el.innerHTML = '<div class="card"><div class="empty">没有识别出任何一行</div></div>';
    return;
  }

  const rows = data.rows.map(r => {
    const n = r.new;
    const actionTag = r.action === 'update'
      ? '<span class="tag tag-mid">覆盖旧数据</span>'
      : '<span class="tag tag-blue">新增</span>';
    const newDraft = r.is_new_draft
      ? '<span class="tag tag-low" title="库里没找到这篇稿子，会自动建一条">新建稿件</span>'
      : '';
    const diff = r.action === 'update' && r.old
      ? `<div class="diff">原来：${fmt(r.old.reads)} 阅读 / ${money(r.old.commission)}</div>`
      : '';

    return `
      <tr>
        <td>${esc(r.title)} ${newDraft}</td>
        <td class="num">${fmt(n.reads)}</td>
        <td class="num">${fmt(n.clicks)}</td>
        <td class="num">${fmt(n.orders)}</td>
        <td class="num">${money(n.commission)}</td>
        <td>${actionTag}${diff}</td>
      </tr>`;
  }).join('');

  const updates = data.rows.filter(r => r.action === 'update').length;
  const news = data.rows.length - updates;

  el.innerHTML = `
    <div class="card">
      <h3>确认一下 <span class="hint">${esc(data.day)} · 共 ${data.rows.length} 行</span></h3>
      ${updates ? `<div class="notice notice-warn" style="margin-bottom:14px;">
        ⚠️ 有 ${updates} 篇在这天已经有数据了，保存后会<b>覆盖</b>原来的数字。
        如果只是想补充新稿子，把重复的那几行删掉再贴。
      </div>` : ''}
      <table>
        <thead><tr>
          <th>稿件</th><th class="num">阅读</th><th class="num">点击</th>
          <th class="num">订单</th><th class="num">佣金</th><th>动作</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <div style="margin-top:16px;display:flex;gap:8px;">
        <button class="btn btn-primary" id="dataConfirmBtn">
          确认保存（新增 ${news} / 覆盖 ${updates}）
        </button>
        <button class="btn btn-ghost" id="dataCancelBtn">取消</button>
      </div>
    </div>`;

  document.getElementById('dataCancelBtn').addEventListener('click', () => {
    el.innerHTML = '';
  });

  document.getElementById('dataConfirmBtn').addEventListener('click', async (ev) => {
    await withLoading(ev.target, async () => {
      try {
        const res = await api('/api/stats/bulk', {
          method: 'POST',
          body: {
            text: document.getElementById('dataInput').value.trim(),
            day: dayInput.value,
          },
        });
        el.innerHTML = `<div class="notice notice-ok">
          ✓ 已保存：新增 ${res.inserted} 条，覆盖 ${res.updated} 条。
        </div>`;
        document.getElementById('dataInput').value = '';
        await loadData();
      } catch (err) {
        el.innerHTML = `<div class="notice notice-error">${esc(err.message)}</div>`;
      }
    });
  });
}

// ---------- 主看板 ----------
async function loadData() {
  const el = document.getElementById('dataResult');
  el.innerHTML = '<div class="loading">加载中…</div>';

  try {
    const [ov, diag, detail] = await Promise.all([
      api('/api/dashboard/overview'),
      api('/api/dashboard/diagnose'),
      api('/api/dashboard/accounts'),
    ]);

    const { totals, rates, counts } = ov;

    let diagHtml = '';
    if (diag.ready) {
      const d = diag.result;
      const scoreColor = d.score >= 78 ? 'var(--down)' : d.score >= 55 ? '#f59e0b' : 'var(--up)';
      const problems = (d.problems || []).map(p => `
        <div style="padding:10px 0;border-bottom:1px solid #f7f2ef;">
          <div style="font-size:13px;font-weight:600;">${esc(p.problem || p)}</div>
          ${p.metric ? `<div style="font-size:12px;color:var(--text-muted);margin-top:3px;">
            ${esc(p.metric)} （${esc(p.baseline || '')}，${esc(p.impact || '')}）
          </div>` : ''}
        </div>`).join('');

      const sug = (d.suggestions || []).map(s => `
        <div style="padding:12px 0;border-bottom:1px solid #f7f2ef;">
          <div style="display:flex;gap:8px;align-items:baseline;">
            <span class="tag ${s.priority === 'P0' ? 'tag-high' : 'tag-mid'}">${esc(s.priority)}</span>
            <span style="font-size:13px;font-weight:600;">${esc(s.action)}</span>
          </div>
          ${s.reason ? `<div style="font-size:12px;color:var(--text-muted);margin-top:4px;padding-left:0;">
            原因：${esc(s.reason)}</div>` : ''}
          ${s.effect ? `<div style="font-size:12px;color:var(--text-faint);margin-top:2px;">
            预期：${esc(s.effect)}</div>` : ''}
        </div>`).join('');

      diagHtml = `
        <div class="card">
          <div class="card-head">
            <h3>归因诊断 <span class="hint">瓶颈：${esc(d.bottleneck)}</span></h3>
            <span class="badge ${d.engine === 'llm' ? 'badge-ai' : ''}">${d.engine === 'llm' ? 'AI 洞察' : '规则分析'}</span>
          </div>
          <div style="display:flex;align-items:center;gap:20px;margin-bottom:18px;">
            <div class="score" style="color:${scoreColor};">
              ${d.score}
            </div>
            <div style="font-size:12px;color:var(--text-muted);line-height:1.7;">
              健康分（基准 78）<br>
              ${d.score >= 78 ? '整体健康' : d.score >= 55 ? '有明显短板' : '需要尽快调整'}
            </div>
          </div>
          ${d.executive_summary ? `
            <div style="padding:12px 14px;background:var(--bg-soft);border-radius:10px;border-left:3px solid var(--brand);font-size:13px;line-height:1.7;margin-bottom:16px;">
              ${esc(d.executive_summary)}
            </div>` : ''}
          ${(d.key_insights || []).length ? `
            <div class="section-label">关键洞察</div>
            <ul style="margin:0 0 14px 0;padding-left:18px;font-size:12.5px;line-height:1.9;color:var(--text-muted);">
              ${d.key_insights.map(i => `<li>${esc(i)}</li>`).join('')}
            </ul>` : ''}
          ${problems ? `<div class="section-label">发现的问题</div>${problems}` : ''}
          ${sug ? `<div class="section-label" style="margin-top:16px;">优化建议</div>${sug}` : ''}
        </div>`;
    } else {
      diagHtml = `<div class="card"><div class="empty">${esc(diag.message)}</div></div>`;
    }

    // ---------- 稿件明细 ----------
    const items = detail.items || [];
    let detailHtml = '';
    if (items.length) {
      const dRows = items.map(it => {
        const ctrCls = it.reads && it.ctr < 7.1 ? 'color:#dc2626;' : '';
        const cvrCls = it.clicks && it.cvr < 4.2 ? 'color:#dc2626;' : '';
        const days = it.record_days > 1
          ? `<div class="diff">${it.record_days} 天累计</div>` : '';
        return `
          <tr>
            <td style="max-width:260px;">
              ${esc(it.title)}
              ${days}
            </td>
            <td class="num">${fmt(it.reads)}</td>
            <td class="num">${fmt(it.clicks)}</td>
            <td class="num" style="${ctrCls}">${it.reads ? pct(it.ctr, 2) : '—'}</td>
            <td class="num">${fmt(it.orders)}</td>
            <td class="num" style="${cvrCls}">${it.clicks ? pct(it.cvr, 2) : '—'}</td>
            <td class="num">${money(it.commission)}</td>
          </tr>`;
      }).join('');

      detailHtml = `
        <div class="card">
          <h3>稿件明细 <span class="hint">按佣金排序，红色表示低于基线</span></h3>
          <table>
            <thead><tr>
              <th>标题</th><th class="num">阅读</th><th class="num">点击</th>
              <th class="num">CTR</th><th class="num">订单</th>
              <th class="num">CVR</th><th class="num">佣金</th>
            </tr></thead>
            <tbody>${dRows}</tbody>
          </table>
        </div>`;
    }

    el.innerHTML = `
      <div class="stat-grid">
        <div class="stat">
          <div class="label"><span class="stat-icon">👁</span> 总阅读</div>
          <div class="value">${fmt(totals.reads)}</div>
        </div>
        <div class="stat">
          <div class="label"><span class="stat-icon">👆</span> 总点击</div>
          <div class="value">${fmt(totals.clicks)}</div>
        </div>
        <div class="stat">
          <div class="label"><span class="stat-icon">🛒</span> 总订单</div>
          <div class="value">${fmt(totals.orders)}</div>
        </div>
        <div class="stat accent">
          <div class="label"><span class="stat-icon">💰</span> 总佣金</div>
          <div class="value">${money(totals.commission)}</div>
        </div>
      </div>

      <div class="stat-grid">
        <div class="stat">
          <div class="label"><span class="stat-icon">🎯</span> 点击率 CTR</div>
          <div class="value small">${pct(rates.ctr, 2)}</div>
          <div class="delta ${rates.ctr >= 7.1 ? 'up' : 'down'}">基线 7.1%</div>
        </div>
        <div class="stat">
          <div class="label"><span class="stat-icon">🔄</span> 转化率 CVR</div>
          <div class="value small">${pct(rates.cvr, 2)}</div>
          <div class="delta ${rates.cvr >= 4.2 ? 'up' : 'down'}">基线 4.2%</div>
        </div>
        <div class="stat">
          <div class="label"><span class="stat-icon">📝</span> 稿件数</div>
          <div class="value small">${counts.drafts}</div>
        </div>
      </div>

      ${detailHtml}
      ${diagHtml}`;

    await loadHistory();

  } catch (err) {
    el.innerHTML = `<div class="notice notice-error">${esc(err.message)}</div>`;
  }
}

// ---------- 最近录入记录（可删） ----------
async function loadHistory() {
  const el = document.getElementById('dataHistory');
  try {
    const data = await api('/api/stats/list?limit=20');
    const items = data.items || [];
    if (!items.length) { el.innerHTML = ''; return; }

      const rows = items.map(it => `
      <tr>
        <td style="max-width:220px;">${esc(it.title)}</td>
        <td style="font-size:12px;color:var(--text-muted);">${esc((it.recorded_at || '').slice(0, 10))}</td>
        <td class="num">${fmt(it.reads)}</td>
        <td class="num">${money(it.commission)}</td>
        <td>
          <button class="btn btn-ghost" style="padding:3px 9px;font-size:12px;"
                  data-del="${it.id}">删除</button>
        </td>
      </tr>`).join('');

    el.innerHTML = `
      <div class="card">
        <h3>最近录入 <span class="hint">录错了点删除，会立刻从统计里扣掉</span></h3>
        <table>
          <thead><tr>
            <th>标题</th><th>日期</th><th class="num">阅读</th>
            <th class="num">佣金</th><th></th>
          </tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;

    el.querySelectorAll('[data-del]').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!confirm('确定删掉这条记录？统计会立刻变化。')) return;
        try {
          await api(`/api/stats/record/${btn.dataset.del}`, { method: 'DELETE' });
          await loadData();
        } catch (err) {
          alert(err.message);
        }
      });
    });
  } catch {
    el.innerHTML = '';
  }
}

// 切到数据页时自动加载
document.querySelector('.nav-item[data-page="data"]').addEventListener('click', loadData);
if (initial === 'data') loadData();

