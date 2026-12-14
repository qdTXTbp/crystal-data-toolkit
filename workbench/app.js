"use strict";

const $ = selector => document.querySelector(selector);
const types = {raman: "拉曼", ir: "红外", xrd: "粉末 XRD", structure: "晶体结构", table: "数据表"};
const operations = {peaks: "找峰", fit: "分峰拟合", simulate: "粉末 XRD 模拟", compare: "实测与模拟比对"};
const columnLabels = {
  x: "峰位", y: "峰高", fwhm: "半高宽", prominence: "突出度", center: "中心",
  center_err: "中心 ±σ", height: "峰高", height_err: "峰高 ±σ", fwhm_err: "半高宽 ±σ",
  area: "面积", area_err: "面积 ±σ", two_theta: "2θ (°)", rel: "相对强度",
  r: "相关系数", recall: "模拟峰命中比例", precision: "实测峰解释比例", shift: "零点偏移 (°)",
  scale: "角度缩放", hit: "命中数", total: "模拟峰数", mean_delta: "平均绝对偏差 (°)",
  pred: "预测峰位", obs: "实测峰位", delta: "偏差 (°)"
};
const colors = ["#08675a", "#ae4d19", "#315f9d", "#94336f"];
const token = location.hash.slice(1);
let project = null;
let asset = null;
let result = null;
let busy = false;
let previewVersion = 0;

function element(tag, value) {
  const el = document.createElement(tag);
  if (value !== undefined) el.textContent = value;
  return el;
}

function status(message, error = false) {
  const box = $("#status");
  box.hidden = !message;
  box.dataset.error = error;
  box.textContent = message;
}

async function api(route, payload = {}, format = "json", query = null) {
  const upload = query !== null;
  const response = await fetch("/api/" + route + (upload ? "?" + new URLSearchParams(query) : ""), {
    method: "POST",
    headers: {"X-Workbench-Token": token, "Content-Type": upload ? "application/octet-stream" : "application/json"},
    body: upload ? payload : JSON.stringify(payload)
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || "服务响应失败（" + response.status + "）。");
  }
  return response[format]();
}

function redrawEnabled() {
  for (const selector of ["#create", "#projects"]) $(selector).disabled = busy;
  for (const selector of ["#example", "#report", "#import-button", "#source", "#kind"]) {
    $(selector).disabled = busy || !project;
  }
  for (const control of document.querySelectorAll("#active input,#active button,#active select,nav button")) {
    control.disabled = busy;
  }
}

async function task(label, doWork) {
  if (busy) return;
  busy = true;
  redrawEnabled();
  status(label);
  try {
    const message = await doWork();
    status(message || "");
  } catch (error) {
    status(error.message, true);
  } finally {
    busy = false;
    redrawEnabled();
  }
}

function option(select, value, label) {
  select.append(new Option(label, value));
}

function navButton(label, detail, current, action) {
  const button = element("button", label);
  button.type = "button";
  button.append(element("small", detail));
  button.setAttribute("aria-current", current ? "true" : "false");
  button.addEventListener("click", action);
  return button;
}

function dateLabel(value) {
  return new Date(value).toLocaleString("zh-CN", {hour12: false});
}

function drawNavigation() {
  const assets = $("#assets");
  const history = $("#history");
  assets.replaceChildren();
  history.replaceChildren();
  if (!project) return;
  for (const item of project.assets) {
    assets.append(navButton(item.name, types[item.kind], item.id === asset?.id,
      () => task("读取数据…", () => showAsset(item))));
  }
  for (const item of project.results) {
    const source = project.assets.find(value => value.id === item.asset);
    history.append(navButton(operations[item.operation], source?.name || dateLabel(item.created), item.id === result?.id,
      () => task("读取分析记录…", async () => {
        const data = await api("result", {project: project.id, result: item.id});
        if (source && source.id !== asset?.id) await showAsset(source);
        showResult(data);
      })));
  }
}

async function refreshProjects(preferred) {
  const choices = await api("projects");
  const select = $("#projects");
  select.replaceChildren();
  option(select, "", "选择样品");
  for (const item of choices) option(select, item.id, item.name);
  const selected = choices.find(item => item.id === preferred) || choices[0];
  await openProject(selected?.id || "");
}

async function openProject(id) {
  project = id ? await api("project", {project: id}) : null;
  $("#projects").value = id;
  $("#source").value = "";
  asset = result = null;
  sessionStorage.setItem("activeProject", id);
  if (project?.assets.length) {
    await showAsset(project.assets[0]);
  } else {
    $("#active").hidden = true;
    $("#empty").hidden = false;
    $("#empty h2").textContent = project?.name || "从一个样品开始";
    $("#empty p").textContent = project ? "选择数据类型并导入文件，或载入拉曼曲线和硅晶胞示例。"
      : "创建样品，再导入仪器曲线、CIF 或数据表。分析结果会随样品保存。";
    drawNavigation();
  }
}

async function updateProject(preferredAsset) {
  project = await api("project", {project: project.id});
  const item = project.assets.find(value => value.id === preferredAsset);
  if (item) await showAsset(item);
  drawNavigation();
}

function metadataText(item) {
  const m = item.metadata;
  if (item.kind === "structure") {
    const cell = m.cell.map(value => Number(value.toPrecision(6)));
    return "晶体结构 · " + m.sites + " 个原始位点 · " + cell.slice(0, 3).join(" × ") + " Å · " + cell.slice(3).join(" / ") + "°";
  }
  if (item.kind === "table") return "普通表格 · 预览前 100 行";
  return types[item.kind] + " · " + m.axis + " · " + m.points + " 个采样点"
    + (m.source_axis ? " · 原始表头 " + m.source_axis : "");
}

async function showAsset(item) {
  asset = item;
  result = null;
  $("#empty").hidden = true;
  $("#active").hidden = false;
  $("#result").hidden = true;
  clearPlot($("#result-content"));
  $("#asset-name").textContent = item.name;
  $("#metadata").textContent = metadataText(item);
  const channels = $("#channel");
  channels.replaceChildren();
  for (const [index, name] of (item.metadata.channels || []).entries()) option(channels, index, name);
  $("#channel-label").hidden = channels.options.length <= 1;
  const select = $("#operation");
  select.replaceChildren();
  const actions = item.kind === "structure" ? ["simulate", "compare"]
    : item.kind === "table" ? [] : ["peaks", "fit"];
  for (const action of actions) option(select, action, operations[action]);
  $("#analysis").hidden = !actions.length;
  drawOptions();
  drawNavigation();
  try {
    await showPreview();
  } catch (error) {
    $("#preview").replaceChildren(element("p", "预览失败：" + error.message));
  }
}

async function showPreview() {
  const current = ++previewVersion;
  const box = $("#preview");
  clearPlot(box);
  box.append(element("p", "读取预览…"));
  const body = {project: project.id, asset: asset.id, options: {channel: Number($("#channel").value)}};
  const type = asset.kind;
  const data = await api("preview", body, type === "structure" ? "text" : "json");
  if (current !== previewVersion) return;
  clearPlot(box);
  if (type === "structure") {
    const frame = element("iframe");
    frame.title = "晶体结构 3D 预览";
    frame.setAttribute("sandbox", "allow-scripts");
    frame.srcdoc = data;
    box.append(frame);
  } else if (type === "table") {
    showTable(box, data.rows);
    if (data.truncated) box.append(element("p", "预览最多展示 100 行、64 列。"));
  } else {
    showChart(box, data);
  }
}

function numericField(key, label, value, step = "any") {
  const wrapper = element("label", label);
  const input = element("input");
  input.type = "number";
  input.name = key;
  input.step = step;
  input.value = value;
  input.required = true;
  wrapper.append(input);
  return wrapper;
}

function selectField(key, label, choices) {
  const wrapper = element("label", label);
  const select = element("select");
  select.name = key;
  select.required = true;
  for (const [value, text] of choices) option(select, value, text);
  wrapper.append(select);
  return wrapper;
}

function drawOptions() {
  const box = $("#options");
  box.replaceChildren();
  if (!asset) return;
  const operation = $("#operation").value;
  if (operation === "peaks") {
    const [lo, hi] = asset.metadata.range;
    box.append(selectField("baseline", "基线扣除", [["none", "无"], ["linear", "线性"], ["asls", "AsLS"], ["snip", "SNIP"]]),
      numericField("threshold", "峰高阈值 (%)", 7),
      numericField("distance", "最小峰距", Math.min(asset.kind === "xrd" ? 0.15 : 12, hi - lo)));
  }
  if (operation === "fit") {
    const [lo, hi] = asset.metadata.range;
    box.append(numericField("lo", "区间起点", lo), numericField("hi", "区间终点", hi),
      numericField("max_peaks", "最大峰数", 4, "1"));
  }
  if (operation === "simulate" || operation === "compare") {
    if (operation === "simulate") {
      box.append(numericField("lo", "最小 2θ (°)", 5), numericField("hi", "最大 2θ (°)", 90));
    } else {
      const patterns = project.assets.filter(item => item.kind === "xrd");
      box.append(selectField("measured", "实测 XRD", patterns.length ? patterns.map(item => [item.id, item.name])
        : [["", "请先导入粉末 XRD"]]), numericField("channel", "实测通道序号（从 1 起）", 1, "1"),
        numericField("tolerance", "峰位容差 (°)", 0.3));
    }
    box.append(numericField("wavelength", "波长 (Å)", 1.5406), numericField("fwhm", "半高宽 (°)", 0.12));
  }
}

function showChart(target, data) {
  if (!data.series?.length) return;
  const legend = element("ul");
  legend.className = "legend";
  const canvas = element("canvas");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", data.axis + "对强度的曲线图");
  const context = canvas.getContext("2d");
  let xMin = Infinity, xMax = -Infinity, yMin = Infinity, yMax = -Infinity;
  for (const [index, line] of data.series.entries()) {
    for (const x of line.x) { xMin = Math.min(xMin, x); xMax = Math.max(xMax, x); }
    for (const y of line.y) { yMin = Math.min(yMin, y); yMax = Math.max(yMax, y); }
    const label = element("li");
    const swatch = element("i");
    swatch.style.backgroundColor = colors[index % colors.length];
    label.append(swatch, line.label || "曲线");
    legend.append(label);
  }
  if (yMax === yMin) { yMax += 1; yMin -= 1; }
  target.append(legend, canvas);
  if (!context || !Number.isFinite(xMin)) return;
  const draw = () => {
    if (!canvas.isConnected) return;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (width < 100 || height < 90) return;
    const dpi = devicePixelRatio || 1;
    canvas.width = width * dpi;
    canvas.height = height * dpi;
    context.setTransform(dpi, 0, 0, dpi, 0, 0);
    const left = 70, top = 16, right = width - 20, bottom = height - 48;
    const px = value => left + (value - xMin) / (xMax - xMin || 1) * (right - left);
    const py = value => bottom - (value - yMin) / (yMax - yMin) * (bottom - top);
    context.font = "11px system-ui";
    context.fillStyle = "#435d58";
    const stepCount = width < 450 ? 3 : 5;
    for (let i = 0; i <= stepCount; i++) {
      const fraction = i / stepCount;
      const x = left + (right - left) * fraction;
      const y = bottom - (bottom - top) * fraction;
      context.strokeStyle = "#dce6e1";
      context.lineWidth = 1;
      context.beginPath(); context.moveTo(x, top); context.lineTo(x, bottom);
      context.moveTo(left, y); context.lineTo(right, y); context.stroke();
      context.textAlign = "center";
      context.fillText(formatNumber(xMin + (xMax - xMin) * fraction), x, bottom + 16);
      context.textAlign = "right";
      context.fillText(formatNumber(yMin + (yMax - yMin) * fraction), left - 8, y + 4);
    }
    for (const [i, line] of data.series.entries()) {
      context.strokeStyle = colors[i % colors.length];
      context.lineWidth = 1.4;
      context.beginPath();
      for (const [index, x] of line.x.entries()) {
        const point = [px(x), py(line.y[index])];
        if (index) context.lineTo(...point);
        else context.moveTo(...point);
      }
      context.stroke();
    }
    context.textAlign = "center";
    context.fillText(data.axis || "横坐标", (left + right) / 2, height - 9);
    context.save();
    context.translate(12, (top + bottom) / 2);
    context.rotate(-Math.PI / 2);
    context.fillText("强度", 0, 0);
    context.restore();
  };
  draw();
  const observer = new ResizeObserver(draw);
  observer.observe(canvas);
  canvas.cleanup = () => observer.disconnect();
}

function clearPlot(target) {
  for (const canvas of target.querySelectorAll("canvas")) canvas.cleanup?.();
  target.replaceChildren();
}

function formatNumber(value) {
  if (typeof value !== "number") return value == null ? "" : String(value);
  return String(Number(value.toPrecision(6)));
}

function showTable(target, rows, keys = []) {
  if (!rows.length) {
    target.append(element("p", "没有记录。"));
    return;
  }
  const wrap = element("div");
  wrap.className = "table-wrap";
  const table = element("table");
  if (keys.length) {
    const header = table.createTHead().insertRow();
    for (const key of keys) header.append(element("th", columnLabels[key] || key));
  }
  const body = table.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const cell of row) line.insertCell().textContent = formatNumber(cell);
  }
  wrap.append(table);
  target.append(wrap);
}

function showResult(record) {
  result = record;
  $("#result").hidden = false;
  $("#result-name").textContent = operations[record.operation] + " · " + record.data.summary;
  $("#result-source").textContent = asset.name + " · " + dateLabel(record.created);
  const box = $("#result-content");
  clearPlot(box);
  showChart(box, record.data);
  if (record.data.metrics) {
    box.append(element("p", Object.entries(record.data.metrics)
      .map(([key, value]) => (columnLabels[key] || key) + " " + formatNumber(value)).join(" · ")));
  }
  const details = element("details");
  details.className = "params";
  const params = {...record.params};
  if (params.measured) params.measured = project.assets.find(item => item.id === params.measured)?.name || params.measured;
  details.append(element("summary", "查看分析参数"), element("pre", JSON.stringify(params, null, 2)));
  box.append(details);
  const rows = record.data.rows || [];
  const keys = [...new Set(rows.flatMap(row => Object.keys(row)))];
  showTable(box, rows.slice(0, 500).map(row => keys.map(key => row[key])), keys);
  if (rows.length > 500) box.append(element("p", "此处展示前 500 条，下载 CSV 可查看全部。"));
  drawNavigation();
}

function save(blob, name) {
  const link = element("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

$("#create").onclick = () => $("#create-dialog").showModal();
$("#cancel-create").onclick = () => $("#create-dialog").close();
$("#create-form").onsubmit = event => {
  event.preventDefault();
  task("创建样品…", async () => {
    const created = await api("create", {name: $("#project-name").value});
    $("#create-dialog").close();
    $("#create-form").reset();
    await refreshProjects(created.id);
    return "已创建样品 " + created.name;
  });
};
$("#projects").onchange = event => task("打开样品…", () => openProject(event.target.value));
$("#example").onclick = () => task("载入示例…", async () => {
  const imported = await api("example", {project: project.id});
  await updateProject(imported[0].id);
  return "拉曼曲线和硅晶胞示例已载入。";
});
$("#import").onsubmit = event => {
  event.preventDefault();
  task("导入数据…", async () => {
    const errors = [];
    let last, count = 0;
    for (const file of $("#source").files) {
      try {
        last = await api("import", file, "json", {project: project.id, name: file.name, kind: $("#kind").value});
        count++;
      } catch (error) {
        errors.push(file.name + "：" + error.message);
      }
    }
    await updateProject(last?.id);
    if (errors.length) throw new Error("已导入 " + count + " 个文件。\n" + errors.join("\n"));
    $("#source").value = "";
    return "已导入 " + count + " 个文件。";
  });
};
$("#channel").onchange = () => task("读取通道…", showPreview);
$("#operation").onchange = drawOptions;
$("#analysis").onsubmit = event => {
  event.preventDefault();
  const options = {channel: Number($("#channel").value)};
  for (const input of $("#options").querySelectorAll("[name]")) {
    options[input.name] = input.type === "number" ? Number(input.value) : input.value;
  }
  const operation = $("#operation").value;
  if (operation === "compare") options.channel -= 1;
  task("运行" + operations[operation] + "…", async () => {
    const record = await api("analyze", {project: project.id, asset: asset.id, operation, options});
    project = await api("project", {project: project.id});
    showResult(record);
    $("#result").scrollIntoView({block: "nearest"});
    return "分析已保存。";
  });
};
$("#download-original").onclick = () => task("读取原始文件…", async () => {
  save(await api("original", {project: project.id, asset: asset.id}, "blob"), asset.name);
});
$("#result-csv").onclick = () => task("准备峰表…", async () => {
  save(await api("result-csv", {project: project.id, result: result.id}, "blob"), result.operation + ".csv");
});
$("#result-json").onclick = () => save(new Blob([JSON.stringify(result, null, 2)], {type: "application/json"}), result.operation + ".json");
$("#report").onclick = () => task("准备报告…", async () => {
  save(await api("report", {project: project.id}, "blob"), project.name + " · 分析报告.html");
});

task("读取样品…", () => refreshProjects(sessionStorage.getItem("activeProject")));
