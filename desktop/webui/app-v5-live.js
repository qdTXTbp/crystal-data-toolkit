/* 实时数据层：把 v5 模板接上后端 API。
 *
 * 模板本身是静态设计稿（内联 SVG + 假数据）。这里**不改它的视觉**，
 * 只在原 SVG 之上叠一层真实内容：拿 /api/preview 的 PNG 覆盖，并把文件树、
 * 主题、图型、分析菜单接到对应端点。模板的排版、配色、交互手感都保持原样。
 */
(function () {
  'use strict';
  const API = '';
  const $ = (id) => document.getElementById(id);

  async function getJSON(path) {
    const r = await fetch(API + path, { cache: 'no-store' });
    const t = await r.text();
    let v;
    try { v = JSON.parse(t); } catch (e) { throw new Error('非 JSON：' + t.slice(0, 120)); }
    if (v && v.error) throw new Error(v.error);
    return v;
  }
  async function postJSON(path, body) {
    const r = await fetch(API + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    const v = JSON.parse(await r.text());
    if (v && v.error) throw new Error(v.error);
    return v;
  }

  function toast(msg, bad) {
    const el = $('wsHint');
    if (el) el.textContent = msg;
    if (bad) console.warn('[v5]', msg);
  }

  /* ---------- 覆盖层：真实 PNG 叠在模板的 SVG 之上 ---------- */
  function overlay(id, cls) {
    let img = document.getElementById(id + '-live');
    if (img) return img;
    const host = $(id);
    if (!host) return null;
    img = document.createElement('img');
    img.id = id + '-live';
    img.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:contain;' +
      'background:transparent;pointer-events:none';
    host.style.position = 'relative';
    host.parentElement && host.parentElement.appendChild(img);
    return img;
  }

  /* ---------- 文件树 ---------- */
  async function loadState() {
    const st = await getJSON('/api/state');
    window.__live = st;
    const tree = $('tree-file');
    if (tree && st.files) {
      const files = st.files.slice(0, 200);
      tree.innerHTML = '';
      const head = document.createElement('div');
      head.className = 'it on';
      head.innerHTML = '数据<span class="n">' + files.length + '</span>';
      tree.appendChild(head);
      for (const f of files) {
        const d = document.createElement('div');
        d.className = 'it d1';
        d.textContent = String(f).split(/[\/]/).pop();
        d.title = f;
        d.style.cursor = 'pointer';
        d.onclick = () => activate(f);
        tree.appendChild(d);
      }
      const cnt = $('treeCount');
      if (cnt) cnt.textContent = files.length + ' 文件';
    }
    if (st.theme) {
      document.body.dataset.theme = st.theme;
      const b = $('themeBtn');
      if (b) b.textContent = st.theme === 'dark' ? '◑ 浅色' : '◐ 深色';
    }
    if (st.active) {
      toast('当前：' + String(st.active).split(/[\/]/).pop());
      refreshPreview();
    } else {
      const e = $('emptyFile');
      if (e) e.style.display = 'block';
    }
  }

  async function activate(path) {
    try {
      await postJSON('/api/active', { path: path });
      toast('已切换：' + String(path).split(/[\/]/).pop());
      await loadState();
    } catch (e) { toast('切换失败：' + e.message, true); }
  }

  /* ---------- 光谱预览 ---------- */
  async function refreshPreview() {
    const cv = $('cv');
    const w = Math.max(360, Math.round((cv ? cv.clientWidth : 900) * 1.2));
    const h = Math.max(240, Math.round((cv ? cv.clientHeight : 520) * 1.2));
    try {
      const r = await fetch('/api/preview?w=' + w + '&h=' + h + '&t=' + Date.now());
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const img = overlay('svgSpec', 'spec');
      if (img) {
        img.src = url;
        const e = $('emptyFile');
        if (e) e.style.display = 'none';
      }
    } catch (e) {
      toast('预览失败：' + e.message, true);
    }
  }

  /* ---------- 结构 ---------- */
  async function refreshStructure() {
    try {
      const r = await fetch('/api/structure?w=900&h=700&t=' + Date.now());
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const url = URL.createObjectURL(await r.blob());
      const img = overlay('svgStruct', 'struct');
      if (img) img.src = url;
    } catch (e) { toast('结构加载失败：' + e.message, true); }
  }

  /* ---------- 图形（图型 → SVG → PNG） ---------- */
  const KINDS = { stem: '峰棒', scatter: '散点', bar: '峰强柱', box: '分段箱线', waterfall: '瀑布', mirror: '镜像' };
  async function refreshChart(kind) {
    try {
      const c = await getJSON('/api/chart?type=' + encodeURIComponent(kind));
      const p = await postJSON('/api/render', { svg: c.svg, scale: 2 });
      const img = overlay('svgPub', 'plot');
      if (img) img.src = 'data:image/png;base64,' + p.png_b64;
      toast('图型：' + (KINDS[kind] || kind));
    } catch (e) { toast('出图失败：' + e.message, true); }
  }

  /* ---------- 分析菜单 ---------- */
  const ACTIONS = {
    fit: () => getJSON('/api/analysis/fit?peaks=6'),
    peaks: () => getJSON('/api/analysis/peaks'),
    cluster: () => getJSON('/api/tool?name=cluster'),
    map: () => getJSON('/api/tool?name=map'),
    overlay: () => getJSON('/api/tool?name=overlay'),
    grid: () => getJSON('/api/tool?name=grid'),
    report: () => getJSON('/api/report?fmt=html'),
    mineral: () => getJSON('/api/mineral?q=' + encodeURIComponent(prompt('矿物名（如 石英 / quartz）') || '石英')),
  };
  async function runAction(key) {
    const fn = ACTIONS[key];
    if (!fn) return;
    toast('执行中：' + key);
    try {
      const r = await fn();
      toast('完成：' + key + '（' + Object.keys(r || {}).slice(0, 5).join(', ') + '）');
      window.__lastResult = r;
    } catch (e) { toast('失败：' + e.message, true); }
  }

  /* ---------- 接线 ---------- */
  function wire() {
    document.querySelectorAll('#analysisDD [data-act]').forEach((el) => {
      el.addEventListener('click', (ev) => {
        ev.preventDefault();
        runAction(el.getAttribute('data-act'));
      });
    });

    document.querySelectorAll('#plotMode div').forEach((d) => {
      d.addEventListener('click', () => {
        const m = d.getAttribute('data-m') || '';
        const map = { data: 'scatter', fit: 'bar', resid: 'box', page: 'mirror' };
        if (map[m]) refreshChart(map[m]);
      });
    });

    const tb = $('themeBtn');
    if (tb) {
      tb.addEventListener('click', async () => {
        const next = document.body.dataset.theme === 'dark' ? 'light' : 'dark';
        document.body.dataset.theme = next;
        tb.textContent = next === 'dark' ? '◑ 浅色' : '◐ 深色';
        try { await postJSON('/api/theme', { theme: next }); } catch (e) { /* 后端不支持就算了 */ }
      });
    }

    const cv = $('cv');
    if (cv) {
      new MutationObserver(() => {
        const ws = (document.querySelector('.wtab.on') || {}).dataset;
        if (ws && ws.ws === 'struct') refreshStructure();
      }).observe(cv, { attributes: true, subtree: true, attributeFilter: ['class'] });
    }
  }

  async function boot() {
    wire();
    await loadState();
    // 默认展示一张图：让"图形"工作区一打开就有内容
    if (!$('svgPub-live')) {
      const el = $('svgPub');
      if (el) {
        el.style.opacity = '0';
        await refreshChart('mirror');
      }
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
