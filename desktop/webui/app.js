/* v5 Web 前端：页面 + 接口接线。所有数值都来自后端。 */
var S = { files: [], active: null, theme: "light", ws: "file", peaks: [], btab: "peaks", fitView: false,
          view: null, geom: null, sel: null, drag: null, collapsed: {} };
var $ = function (id) { return document.getElementById(id); };

function api(path, opts) {
  return fetch(path, opts).then(function (r) {
    var ct = r.headers.get("content-type") || "";
    if (ct.indexOf("json") >= 0) {
      return r.json().then(function (j) {
        if (!r.ok) throw new Error(j.error || ("HTTP " + r.status));
        return j;
      });
    }
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r;
  });
}

function msg(t) { $("stMsg").textContent = t; }

/* 预处理参数 → 查询串（后端白名单解析） */
function procQuery() {
  var s = $("smooth").value || "1";
  var b = $("baseline").value || "none";
  var n = $("normalize").value || "none";
  var d = $("despike").checked ? "1" : "0";
  return "&smooth=" + encodeURIComponent(s) + "&baseline=" + encodeURIComponent(b) +
         "&normalize=" + encodeURIComponent(n) + "&despike=" + d;
}
function base(p) { return String(p).split(/[\\/]/).pop(); }

/* ---------------- 项目树 ---------------- */
function renderTree() {
  var box = $("tree");
  box.innerHTML = "";
  $("count").textContent = S.files.length + " 文件";
  $("proj").textContent = S.active ? base(S.active) : "未载入文件";
  if (!S.files.length) {
    box.innerHTML = '<div class="empty" style="padding:18px;font-size:11px">还没有文件<br>点右上「添加文件」</div>';
    return;
  }
  var groups = {}, order = [];
  S.files.forEach(function (f) {
    var d = f.dir || "(未知)";
    if (!groups[d]) { groups[d] = []; order.push(d); }
    groups[d].push(f);
  });
  order.forEach(function (dir) {
    var collapsed = !!S.collapsed[dir];
    var head = document.createElement("div");
    head.className = "folder" + (collapsed ? " collapsed" : "");
    head.innerHTML = '<span class="caret">▾</span><span>' + base(dir) + '</span>' +
                     '<span class="cnt">' + groups[dir].length + '</span>';
    head.title = dir;
    head.onclick = function () { S.collapsed[dir] = !collapsed; renderTree(); };
    box.appendChild(head);
    if (collapsed) return;
    groups[dir].forEach(function (f) {
      var d = document.createElement("div");
      d.className = "item" + (f.path === S.active ? " on" : "");
      d.innerHTML = '<span class="n">' + f.name + '</span><span class="k">' + f.kind + '</span>' +
                    '<button class="x" title="移除">×</button>';
      d.onclick = function (ev) {
        if (ev.target.className === "x") { ev.stopPropagation(); removeFile(f.path); return; }
        selectFile(f.path);
      };
      box.appendChild(d);
    });
  });
}

function removeFile(path) {
  api("/api/remove", { method: "POST", headers: { "Content-Type": "application/json" },
                       body: JSON.stringify({ path: path }) })
    .then(function (j) {
      S.files = j.files; S.active = j.active; S.view = null; S.sel = null; S.geom = null;
      renderTree(); drawCanvas();
      msg("已移除 " + base(path));
    });
}

function selectFile(path) {
  api("/api/active", { method: "POST", headers: { "Content-Type": "application/json" },
                       body: JSON.stringify({ path: path }) })
    .then(function () {
      S.active = path; S.view = null; S.sel = null; S.geom = null; S.fitView = false;
      renderTree(); setTab("file"); drawCanvas();
    });
}

/* ---------------- 页签 ---------------- */
function setTab(ws) {
  S.ws = ws;
  document.querySelectorAll(".tab").forEach(function (t) {
    t.classList.toggle("on", t.dataset.ws === ws);
  });
  var hints = { file: "右侧显示：当前光谱", struct: "右侧显示：当前结构", plot: "右侧显示：图形" };
  $("tabHint").textContent = hints[ws];
  $("rTitle").textContent = { file: "检查器 · 光谱", struct: "检查器 · 结构", plot: "检查器 · 图形" }[ws];
  $("rSub").textContent = "当前对象：" + (ws === "struct" ? "晶体结构" : ws === "plot" ? "图形" : "光谱");
}

/* ---------------- 画布 ---------------- */
function showEmpty(head, sub) {
  $("cv").innerHTML = '<div class="selbox" id="selbox"></div><div class="empty"><b>' + head +
    '</b>' + sub + '</div>';
  S.geom = null;
}

function drawChart() {
  var t = S.chartType || "line";
  var q = "/api/chart?type=" + t + procQuery();
  api(q).then(function (j) {
    S.fitView = true;                     /* 图型占着画布，别被顺手重绘覆盖 */
    S.geom = null;
    var cv = $("cv");
    cv.innerHTML = '<div class="selbox" id="selbox"></div><img id="shot" alt="chart">';
    $("shot").src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(j.svg);
    $("barTitle").textContent = "图型：" + t;
    $("barInfo").textContent = "";
    msg("图型 " + t + " 已渲染");
  }).catch(function (e) { S.fitView = false; msg("图型失败：" + e.message); });
}

function drawCanvas() {
  if (S.fitView) return;          /* 拟合/图型占着画布，别被顺手重绘覆盖 */
  if (S.ws === "plot" && S.chartType && S.chartType !== "line") { drawChart(); return; }
  var cv = $("cv");
  if (S.ws === "struct") {
    cv.innerHTML = '<div class="selbox" id="selbox"></div><img id="shot" alt="structure">';
    $("barTitle").textContent = "结构预览";
    $("barInfo").textContent = "";
    var sh = $("shot");
    sh.src = "/api/structure?w=" + Math.max(300, cv.clientWidth - 12) +
             "&h=" + Math.max(240, cv.clientHeight - 12) + "&t=" + Date.now();
    sh.onerror = function () { showEmpty("结构预览失败", "先载入 CIF，或检查 structurelib"); };
    S.geom = null;
    return;
  }
  if (!S.active) {
    showEmpty("还没有载入光谱", "① 点右上「添加文件」　② 在左侧选中一条谱");
    return;
  }
  var mode = S.ws === "plot" ? "figure" : "spectrum";
  var w = Math.max(320, cv.clientWidth - 12);
  var h = Math.max(240, cv.clientHeight - 12);
  var q = "/api/preview?w=" + w + "&h=" + h + "&mode=" + mode + "&meta=1" + procQuery();
  if (S.view) q += "&xmin=" + S.view[0] + "&xmax=" + S.view[1];
  q += "&t=" + Date.now();
  api(q).then(function (j) {
    if (S.fitView) return;        /* 期间切到了拟合/图型视图，别覆盖 */
    S.geom = j.geom;
    cv.innerHTML = '<div class="selbox" id="selbox"></div><img id="shot" alt="preview">';
    var img = $("shot");
    img.src = "data:image/png;base64," + j.png;
    img.onerror = function () { showEmpty("预览失败", "这条文件读不出光谱"); };
    $("barTitle").textContent = base(S.active);
    $("barInfo").textContent = mode === "figure" ? "出版版式" : "";
    updateRangeLabel();
    renderBottom();
  }).catch(function (e) { showEmpty("预览失败", e.message); });
}

function updateRangeLabel() {
  var g = S.geom;
  if (!g) { $("stRange").textContent = "—"; return; }
  var a = S.view ? S.view[0] : g.xmin, b = S.view ? S.view[1] : g.xmax;
  $("stRange").textContent = "视图 " + a.toFixed(0) + "–" + b.toFixed(0);
}

/* 客户端坐标 → 图片像素（img 是 object-fit:contain，要扣掉留白） */
function clientToImg(ev) {
  var img = $("shot"), g = S.geom;
  if (!img || !g) return null;
  var r = img.getBoundingClientRect();
  var scale = Math.min(r.width / g.width, r.height / g.height);
  var offX = (r.width - g.width * scale) / 2 + r.left;
  var offY = (r.height - g.height * scale) / 2 + r.top;
  return { px: (ev.clientX - offX) / scale, py: (ev.clientY - offY) / scale,
           scale: scale, offX: offX, offY: offY };
}

function imgToData(px) {
  var g = S.geom;
  var a = S.view ? S.view[0] : g.xmin, b = S.view ? S.view[1] : g.xmax;
  return a + (px - g.ml) / g.pw * (b - a);
}

function zoomAt(ev, factor) {
  var g = S.geom;
  if (!g) return;
  var c = clientToImg(ev);
  var cur = S.view || [g.xmin, g.xmax];
  var xc = c ? imgToData(c.px) : (cur[0] + cur[1]) / 2;
  var span = cur[1] - cur[0];
  var next = span * factor;
  if (next < span * 0.02 || next > span * 50) return;
  var na = xc - (xc - cur[0]) * factor;
  var nb = xc + (cur[1] - xc) * factor;
  S.view = [na, nb];
  drawCanvas();
}

/* ---------------- 选区与平移 ---------------- */
function bindCanvas() {
  var cv = $("cv");
  cv.addEventListener("wheel", function (ev) {
    if (S.ws === "struct" || !S.geom) return;
    ev.preventDefault();
    zoomAt(ev, ev.deltaY > 0 ? 1.25 : 0.8);
  }, { passive: false });

  cv.addEventListener("mousedown", function (ev) {
    if (S.ws === "struct" || !S.geom) return;
    var c = clientToImg(ev);
    if (!c) return;
    S.drag = { x0: ev.clientX, y0: ev.clientY, pan: ev.shiftKey || ev.button === 1,
               moved: false, px0: c.px };
  });

  window.addEventListener("mousemove", function (ev) {
    var d = S.drag;
    if (!d) return;
    var dx = ev.clientX - d.x0, dy = ev.clientY - d.y0;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) d.moved = true;
    if (d.pan) {
      var g = S.geom;
      var cur = S.view || [g.xmin, g.xmax];
      var perPx = (cur[1] - cur[0]) / (g.pw || 1);
      var shift = -dx * perPx / (window.devicePixelRatio || 1);
      S.view = [cur[0] + shift, cur[1] + shift];
      d.x0 = ev.clientX;
      drawCanvas();
      return;
    }
    var box = $("selbox");
    if (!box) return;
    var r = $("cv").getBoundingClientRect();
    box.style.display = "block";
    box.style.left = (Math.min(d.x0, ev.clientX) - r.left) + "px";
    box.style.top = (Math.min(d.y0, ev.clientY) - r.top) + "px";
    box.style.width = Math.abs(dx) + "px";
    box.style.height = Math.abs(dy) + "px";
  });

  window.addEventListener("mouseup", function (ev) {
    var d = S.drag;
    if (!d) return;
    S.drag = null;
    var box = $("selbox");
    if (box) box.style.display = "none";
    if (d.pan) return;
    if (!d.moved) { pickPeak(ev); return; }
    var c1 = clientToImg({ clientX: d.x0, clientY: d.y0 });
    var c2 = clientToImg(ev);
    if (!c1 || !c2) return;
    var a = imgToData(Math.min(c1.px, c2.px));
    var b = imgToData(Math.max(c1.px, c2.px));
    S.sel = [a, b];
    $("selInfo").textContent = "已选 " + a.toFixed(1) + " – " + b.toFixed(1) +
      " cm⁻¹，峰表只显示该区间。点「全谱」清除。";
    renderBottom();
  });
}

/* ---------------- 峰表 ---------------- */
function loadPeaks() {
  if (!S.active || S.ws === "struct") { clearPeaks(); return; }
  var q = "/api/peaks?thresh=" + ($("thresh").value || 7) + "&dist=" + ($("dist").value || 12) +
          procQuery();
  if (S.sel) q += "&lo=" + S.sel[0] + "&hi=" + S.sel[1];
  api(q).then(function (j) {
    S.peaks = j.peaks || [];
    var html = "<tr><th>#</th><th>峰位</th><th>相对强度</th></tr>";
    S.peaks.forEach(function (p, i) {
      html += "<tr><td>" + (i + 1) + "</td><td>" + p.x.toFixed(1) +
              "</td><td>" + p.rel.toFixed(2) + "</td></tr>";
    });
    $("peaks").innerHTML = html;
    var tag = S.sel ? "（选区内）" : "";
    $("bInfo").textContent = S.peaks.length + " 个峰" + tag;
    $("stPeaks").textContent = S.peaks.length + " 峰";
  }).catch(function () { clearPeaks(); });
}

function renderFitInfo(j) {
  var rows = j.peaks.map(function (p, i) {
    return "<tr><td>" + (i + 1) + "</td><td>" + p.center.toFixed(1) + " ± " + p.center_err.toFixed(2) +
           "</td><td>" + p.fwhm.toFixed(1) + " ± " + p.fwhm_err.toFixed(1) +
           "</td><td>" + p.height.toFixed(0) + "</td></tr>";
  }).join("");
  $("fitInfo").innerHTML =
    "R² = <b>" + j.r2.toFixed(4) + "</b>　自由度 " + j.dof +
    "　背景 " + j.background.c0.toFixed(1) + " ± " + j.background.c0_err.toFixed(1) +
    '<table style="margin-top:6px"><tr><th>#</th><th>中心</th><th>半高宽</th><th>峰高</th></tr>' +
    rows + "</table>";
}

function runFit() {
  if (!S.active) { msg("先选一条谱"); return; }
  if (S.ws === "struct") { msg("结构页签不拟合"); return; }
  var q = "/api/fit?n=" + ($("fitN").value || 4) + "&png=1" +
          ($("fitBand").checked ? "&band=1" : "") +
          ($("fitShare").checked ? "&share=1" : "");
  if (S.sel) q += "&lo=" + S.sel[0] + "&hi=" + S.sel[1];
  msg("拟合中…");
  S.fitView = true;
  api(q).then(function (j) {
    S.fit = j;
    S.geom = null;                       /* 叠图和光谱几何不同，先关掉坐标换算 */
    var cv = $("cv");
    cv.innerHTML = '<div class="selbox" id="selbox"></div><img id="shot" alt="fit">';
    $("shot").src = "data:image/png;base64," + j.png;
    $("barTitle").textContent = "分峰拟合";
    $("barInfo").textContent = "R² = " + j.r2.toFixed(4);
    renderFitInfo(j);
    msg("拟合完成：R² = " + j.r2.toFixed(4));
  }).catch(function (e) { S.fitView = false; msg("拟合失败：" + e.message); });
}

function pickPeak(ev) {
  var c = clientToImg(ev);
  if (!c || !S.peaks.length) return;
  var x = imgToData(c.px);
  var g = S.geom;
  var cur = S.view || [g.xmin, g.xmax];
  var perPx = (cur[1] - cur[0]) / (g.pw || 1);
  var tol = perPx * 12;                       /* 12 像素的吸附半径 */
  var best = null, bestD = Infinity;
  S.peaks.forEach(function (p) {
    var d = Math.abs(p.x - x);
    if (d < bestD && d <= tol) { best = p; bestD = d; }
  });
  if (!best) {
    $("peakInfo").textContent = "没点中峰（最近的峰偏离超过 " + tol.toFixed(0) + " cm⁻¹）";
    return;
  }
  S.picked = best;
  $("peakInfo").innerHTML =
    "<b>" + best.x.toFixed(1) + " cm⁻¹</b>　相对强度 " + best.rel.toFixed(2) + "<br>" +
    "半高宽 FWHM " + (best.fwhm || 0).toFixed(1) + " cm⁻¹<br>" +
    "峰高 " + (best.y || 0).toFixed(1) + "　基线 " + (best.base || 0).toFixed(1) + "<br>" +
    "净峰高 " + (best.prominence || 0).toFixed(1);
}

function renderBottom() {
  if (S.btab === "table") return loadTable();
  return loadPeaks();
}

function loadTable() {
  if (!S.active || S.ws === "struct") {
    $("peaks").innerHTML = "<tr><th>#</th><th>—</th></tr>";
    $("bInfo").textContent = "—";
    return;
  }
  api("/api/table?rows=200").then(function (j) {
    var head = "<tr><th>#</th>";
    (j.header || []).forEach(function (c) { head += "<th>" + c + "</th>"; });
    head += "</tr>";
    var body = "";
    (j.rows || []).forEach(function (r, i) {
      body += "<tr><td>" + (i + 1) + "</td>";
      r.forEach(function (c) { body += "<td>" + c + "</td>"; });
      body += "</tr>";
    });
    $("peaks").innerHTML = head + body;
    $("bInfo").textContent = (j.shown || 0) + " 行";
  }).catch(function () {
    $("peaks").innerHTML = "<tr><th>#</th><th>读不出表格</th></tr>";
    $("bInfo").textContent = "—";
  });
}

function clearPeaks() {
  $("peaks").innerHTML = "<tr><th>#</th><th>峰位</th><th>相对强度</th></tr>";
  $("bInfo").textContent = "—";
}

/* ---------------- 其它 ---------------- */
function addFiles() {
  if (window.pywebview && window.pywebview.api) {
    window.pywebview.api.pick_files().then(function (picked) {
      if (!picked || !picked.length) return;
      return api("/api/add", { method: "POST", headers: { "Content-Type": "application/json" },
                               body: JSON.stringify({ paths: picked }) });
    }).then(function (j) {
      if (!j) return;
      S.files = j.files; S.active = j.active; renderTree(); drawCanvas();
    }).catch(function (e) { msg("添加失败：" + e.message); });
    return;
  }
  var p = window.prompt("输入文件完整路径（CSV / JWS）：");
  if (!p) return;
  api("/api/add", { method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ paths: [p] }) })
    .then(function (j) { S.files = j.files; S.active = j.active; renderTree(); drawCanvas(); });
}

function toggleTheme() {
  var next = S.theme === "dark" ? "light" : "dark";
  api("/api/theme", { method: "POST", headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ name: next }) })
    .then(function (j) {
      S.theme = j.theme;
      document.body.dataset.theme = S.theme;
      $("themeBtn").textContent = S.theme === "dark" ? "◑ 浅色" : "◐ 深色";
      drawCanvas();
    });
}

function boot() {
  return api("/api/state").then(function (st) {
    S.files = st.files || [];
    S.active = st.active;
    S.theme = st.theme || "light";
    document.body.dataset.theme = S.theme;
    $("themeBtn").textContent = S.theme === "dark" ? "◑ 浅色" : "◐ 深色";
    $("stVer").textContent = "v" + (st.version || "—");
    renderTree();
    setTab("file");
    drawCanvas();
    msg("就绪");
  });
}

document.querySelectorAll(".bh span[data-btab]").forEach(function (sp) {
  sp.onclick = function () {
    S.btab = sp.dataset.btab;
    document.querySelectorAll(".bh span[data-btab]").forEach(function (o) {
      o.classList.toggle("on", o === sp);
    });
    renderBottom();
  };
});

document.querySelectorAll(".tab").forEach(function (t) {
  t.onclick = function () { setTab(t.dataset.ws); drawCanvas(); };
});
$("fitBtn").onclick = runFit;
$("fitBack").onclick = function () {
  S.fitView = false;
  if (S.ws === "plot") { S.chartType = "line"; $("chartType").value = "line"; }
  drawCanvas();
  msg("已返回光谱");
};
$("chartType").onchange = function () {
  S.chartType = $("chartType").value;
  S.fitView = false;
  drawCanvas();
};
$("addBtn").onclick = addFiles;
$("themeBtn").onclick = toggleTheme;
$("zoomIn").onclick = function () { zoomAt(null, 0.8); };
$("zoomOut").onclick = function () { zoomAt(null, 1.25); };
$("resetView").onclick = function () {
  S.view = null; S.sel = null; S.geom = null;
  $("selInfo").textContent = "在画布上按住左键拖出一段，峰表只显示该区间的峰。";
  drawCanvas();
};
["thresh", "dist"].forEach(function (id) { $(id).addEventListener("change", renderBottom); });
["smooth", "normalize"].forEach(function (id) {
  $(id).addEventListener("change", function () { drawCanvas(); });
});
["baseline", "despike"].forEach(function (id) {
  $(id).addEventListener("change", function () { drawCanvas(); });
});
$("smooth").addEventListener("change", function () { renderBottom(); });
window.addEventListener("resize", function () { if (S.active) drawCanvas(); });
document.addEventListener("keydown", function (e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); addFiles(); }
});
bindCanvas();
boot().then(function () {
  var h = (location.hash || "").replace("#", "");
  if (h === "struct" || h === "plot") { setTab(h); drawCanvas(); }
  if (h === "fit") { setTimeout(runFit, 80); }
  if (h.indexOf("chart=") === 0) {
    S.chartType = h.split("=")[1] || "stem";
    $("chartType").value = S.chartType;
    setTab("plot");
    drawCanvas();
  }
  if (h === "table") {
    S.btab = "table";
    document.querySelectorAll(".bh span[data-btab]").forEach(function (o) {
      o.classList.toggle("on", o.dataset.btab === "table");
    });
    renderBottom();
  }
}).catch(function (e) { msg("启动失败：" + e.message); });
