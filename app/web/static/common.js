/* ============================================================
   公共工具 —— 两个门户共用
   ============================================================ */

/** 调后端接口。出错时抛出带中文提示的 Error。 */
async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json' };

  // 带上当前用户 id，后端靠它做数据隔离
  const u = JSON.parse(localStorage.getItem('user') || 'null');
  if (u?.id) headers['X-User-Id'] = String(u.id);

  // 带上管理员 token（只在 /admin 页面存在）
  const adminToken = localStorage.getItem('adminToken');
  if (adminToken) headers['X-Admin-Token'] = adminToken;

  const res = await fetch(path, {
    headers,
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });

  let data = null;
  try { data = await res.json(); } catch { /* 可能是空响应 */ }

  if (!res.ok) {
    const msg = data?.detail || data?.message || `请求失败 (${res.status})`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return data;
}

/** 数字格式化：12345 → 12,345 */
function fmt(n) {
  if (n === null || n === undefined || n === '') return '—';
  return Number(n).toLocaleString('zh-CN');
}

/** 金额：保留两位小数并加 ¥ */
function money(n) {
  if (!n) return '¥0';
  return '¥' + Number(n).toLocaleString('zh-CN', { maximumFractionDigits: 2 });
}

/** 百分比 */
function pct(n, digits = 1) {
  if (!n && n !== 0) return '—';
  return Number(n).toFixed(digits) + '%';
}

/** 转义 HTML，防止用户输入破坏页面 */
function esc(s) {
  if (s === null || s === undefined) return '';
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/** 往元素里塞一句提示 */
function setNotice(el, type, text) {
  if (!el) return;
  if (!text) { el.className = 'notice hidden'; el.textContent = ''; return; }
  el.className = `notice notice-${type}`;
  el.textContent = text;
}

/** 按钮进入加载态，结束后恢复。防止重复点击。 */
async function withLoading(btn, fn) {
  const original = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> 处理中';
  try {
    return await fn();
  } finally {
    btn.disabled = false;
    btn.innerHTML = original;
  }
}

/** 复制到剪贴板，带降级方案 */
async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // 老浏览器或非 HTTPS 环境降级
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  }
  if (btn) {
    const old = btn.textContent;
    btn.textContent = '已复制 ✓';
    setTimeout(() => { btn.textContent = old; }, 1400);
  }
}

/** 切换侧边栏当前项 */
function setActiveNav(page) {
  document.querySelectorAll('.nav-item').forEach(el => {
    el.classList.toggle('active', el.dataset.page === page);
  });
}
