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
const pages = ['intent', 'hot', 'select', 'content', 'comment', 'data'];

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

const initial = location.hash.replace('#', '') || 'intent';
showPage(pages.includes(initial) ? initial : 'intent');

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
  const rows = data.results.map(r => {
    const level = r.score >= 0.7 ? 'high' : r.score >= 0.45 ? 'mid' : 'low';
    const label = level === 'high' ? '强意向' : level === 'mid' ? '待观察' : '过滤';
    const barColor = level === 'high' ? 'var(--up)'
      : level === 'mid' ? '#f59e0b' : 'var(--border-strong)';
    const reason = r.reason
      ? `<div style="font-size:11.5px;color:var(--text-muted);margin-top:3px;">${esc(r.reason)}</div>`
      : '';
    const srcTag = r.source === 'rule'
      ? '<span class="tag tag-low" style="margin-left:6px;">规则</span>' : '';

    return `
      <tr>
        <td style="max-width:250px;">${esc(r.query)}${srcTag}${reason}</td>
        <td style="width:130px;">
          <div style="display:flex;align-items:center;gap:8px;">
            <span class="num" style="width:34px;">${r.score.toFixed(2)}</span>
            <div class="bar"><i style="width:${r.score * 100}%;background:${barColor};"></i></div>
          </div>
        </td>
        <td><span class="tag tag-${level}">${label}</span></td>
        <td style="color:var(--text-muted);">${esc(r.category || '—')}</td>
        <td style="color:var(--text-muted); font-size:12.5px;">${esc(r.angle || '—')}</td>
      </tr>`;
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

    <div class="card">
      <h3>分析结果
        <span class="hint">${esc(data.summary)}</span>
        <span class="tag ${isLLM ? 'tag-blue' : 'tag-low'}" style="margin-left:auto;">
          ${isLLM ? 'AI 语义判断' : '本地规则'}
        </span>
      </h3>
      <table>
        <thead><tr>
          <th>搜索词 / 判断理由</th><th>意向分</th><th>判断</th><th>品类</th><th>建议角度</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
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

  const rows = data.results.map(r => {
    const riskTag = r.risk
      ? `<span class="tag tag-high">${esc(r.risk)}</span>`
      : '<span class="tag tag-ok">无风险</span>';
    return `
      <tr>
        <td><strong>${esc(r.name)}</strong></td>
        <td class="num">${money(r.price)}</td>
        <td class="num">${fmt(r.sales)}</td>
        <td class="num">${(r.rate * 100).toFixed(0)}%</td>
        <td style="width:110px;">
          <div style="display:flex;align-items:center;gap:8px;">
            <span class="num" style="width:32px;">${r.heat}</span>
            <div class="bar"><i style="width:${r.heat}%;"></i></div>
          </div>
        </td>
        <td style="font-size:12.5px;color:var(--text-muted);">${esc(r.selling)}</td>
        <td>${riskTag}</td>
      </tr>`;
  }).join('');

  el.innerHTML = `
    <div class="card">
      <h3>打分结果 <span class="hint">${esc(data.summary)}</span></h3>
      <table>
        <thead><tr>
          <th>商品</th><th class="num">价格</th><th class="num">月销</th>
          <th class="num">佣金</th><th>热度</th><th>卖点</th><th>合规</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p style="margin-top:14px;font-size:12px;color:var(--text-faint);line-height:1.7;">
        热度是批内比较值，最高的为 100，不代表绝对销量。
      </p>
    </div>`;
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

  const rows = data.results.map((r, i) => {
    const passTag = r.passed
      ? '<span class="tag tag-ok">过门槛</span>'
      : '<span class="tag tag-low">未过</span>';
    const rank = i === 0 && r.passed ? '🥇' : i === 1 && r.passed ? '🥈' : `${i + 1}`;
    const llmReason = r.llm_reason || r.reason || '—';

    return `
      <tr style="${r.passed ? '' : 'opacity:0.55;'}">
        <td style="width:36px;">${rank}</td>
        <td>
          <strong>${esc(r.name)}</strong> ${passTag}
          ${r.risk_note ? `<div style="font-size:11.5px;color:var(--up);margin-top:4px;">⚠ ${esc(r.risk_note)}</div>` : ''}
        </td>
        <td class="num" style="width:70px;">${money(r.price)}</td>
        <td style="width:130px;">
          <div style="display:flex;align-items:center;gap:8px;">
            <span class="num" style="width:36px;">${r.total}</span>
            <div class="bar"><i style="width:${r.total}%;"></i></div>
          </div>
          ${isLLM && r.llm_score ? `<div style="font-size:10.5px;color:var(--text-faint);margin-top:3px;">AI 分 ${r.llm_score}</div>` : ''}
        </td>
        <td class="num">${r.commission_est ? money(r.commission_est) : '—'}</td>
        <td style="font-size:12.5px;line-height:1.65;">
          <div>${esc(llmReason)}</div>
          ${r.fit_audience && r.fit_audience !== '—' ? `<div style="color:var(--text-faint);margin-top:3px;">适合：${esc(r.fit_audience)}</div>` : ''}
          ${r.content_angle && r.content_angle !== '—' ? `<div style="color:var(--text-faint);margin-top:3px;">内容：${esc(r.content_angle)}</div>` : ''}
        </td>
      </tr>`;
  }).join('');

  el.innerHTML = `
    ${data.notice ? `<div class="notice notice-warn" style="margin-bottom:14px;">${esc(data.notice)}</div>` : ''}
    <div class="card">
      <div class="card-head">
        <h3>选品结果 <span class="hint">${esc(data.summary)}</span></h3>
        <span class="badge ${isLLM ? 'badge-ai' : ''}">${isLLM ? 'AI 辅助排序' : '规则排序'}</span>
      </div>
      <table>
        <thead><tr>
          <th></th><th>商品</th><th class="num">价格</th><th>综合分</th>
          <th class="num">月佣金估算</th><th>理由 / 内容方向</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p style="margin-top:14px;font-size:12px;color:var(--text-faint);line-height:1.7;">
        综合分 = 需求匹配 40% + 佣金效率 25% + 热度 20% + 价格匹配 15%${isLLM ? '，并融合 AI 推荐分 40%' : ''}。
        月佣金是保守估算，用于横向比较，不是财务预测。
      </p>
    </div>`;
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

