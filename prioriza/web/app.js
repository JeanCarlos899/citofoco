const el = id => document.getElementById(id);
const image = el("image");
const overlay = el("overlay");
const viewport = el("viewport");
const format = new Intl.NumberFormat("pt-BR", { style: "percent", maximumFractionDigits: 0 });
let index = [];
let slide;
let field;
let regionId;
let cellId;
let mode = "region";
let zoom = 1;
let drawing = null;
let drag = null;
let busy = false;
let dirty = false;

const statuses = { pendente: "Pendente", normal: "Normal", anormal: "Anormal", inconclusivo: "Inconclusivo" };
const regions = () => field?.analysis?.regions || [];
const cells = () => field?.analysis?.cells || [];
const region = () => regions().find(r => r.id === regionId);

async function api(path, method = "GET", body) {
  const options = { method };
  if (body instanceof FormData) options.body = body;
  else if (body) {
    options.body = JSON.stringify(body);
    options.headers = { "Content-Type": "application/json" };
  }
  const response = await fetch("/api/" + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Falha na operação.");
  return data;
}

function message(text, error = false) {
  el("message").textContent = text;
  el("message").classList.toggle("error", error);
}

async function execute(action) {
  if (busy) return;
  busy = true;
  message("");
  try {
    await action();
  } catch (error) {
    message(error.message, true);
  } finally {
    busy = false;
    controls();
  }
}

function mayLeave() {
  return !busy && (!dirty || window.confirm("Descartar as alterações ainda não salvas?"));
}

function button(label, subtitle, active, action) {
  const node = document.createElement("button");
  node.type = "button";
  const title = document.createElement("strong");
  title.textContent = label;
  const meta = document.createElement("small");
  meta.textContent = subtitle;
  node.append(title, meta);
  if (active) node.setAttribute("aria-current", "true");
  node.addEventListener("click", action);
  return node;
}

function fieldPriority(item) {
  const proposals = item.analysis?.cells;
  return proposals?.length ? Math.max(...proposals.map(cell => cell.abnormal)) : -1;
}

function orderedFields() {
  const fields = slide?.fields || [];
  if (el("field-order").value === "original") return fields;
  return [...fields].sort((a, b) => fieldPriority(b) - fieldPriority(a));
}

function renderLibrary() {
  const list = el("slides");
  list.replaceChildren();
  for (const item of index) {
    const text = (item.source === "RIVA" ? "Acervo · " : "") +
      item.fields + (item.fields === 1 ? " campo" : " campos");
    list.append(button(item.title, text + " · " + statuses[item.review.status],
      item.id === slide?.id, () => {
        if (mayLeave()) execute(() => openSlide(item.id));
      }));
  }
  el("slide-fields").hidden = !slide;
  el("fields").replaceChildren();
  const complete = Boolean(slide?.fields.length && slide.fields.every(item => item.analysis?.ran));
  el("analyze-slide").hidden = complete;
  for (const item of orderedFields()) {
    const priority = fieldPriority(item);
    const details = priority >= 0 ? " · " + format.format(priority) + " máx." : "";
    const status = statuses[item.review.status];
    el("fields").append(button(item.title, status + details, item.id === field?.id,
      () => {
        if (mayLeave()) openField(item.id);
      }));
  }
}

async function refreshIndex() {
  index = await api("slides");
}

async function openSlide(id) {
  slide = await api("slides/" + id);
  mode = slide.fields.length ? "region" : "slide";
  el("field-order").value = slide.fields.length && slide.fields.every(f => f.analysis?.ran) ? "priority" : "original";
  el("library-menu").open = !slide.fields.length;
  el("review-tools").open = !slide.fields.length;
  openField(orderedFields()[0]?.id);
}

function openField(id) {
  field = slide.fields.find(f => f.id === id);
  regionId = regions()[0]?.id;
  cellId = undefined;
  dirty = false;
  zoom = 1;
  drawing = drag = null;
  if (field) image.src = "/api/fields/" + field.id + "/image";
  else image.removeAttribute("src");
  render();
}

function cellMembers(current) {
  if (!current) return [];
  const [left, top, right, bottom] = current.box;
  return cells().filter(({ center: [x, y] }) => x >= left && x < right && y >= top && y < bottom);
}

function render() {
  renderLibrary();
  el("case-title").textContent = slide?.title || "Revisão por lâmina";
  el("case-meta").textContent = slide
    ? (slide.source === "RIVA" ? "Acervo RIVA · campos da mesma lâmina" : "Caso local") +
      " · " + statuses[slide.review.status]
    : "Abra uma lâmina ou crie uma para agrupar seus campos.";
  el("export").hidden = !slide;
  if (slide) el("export").href = "/api/slides/" + slide.id + "/export";
  el("viewer").hidden = !field;
  el("empty").hidden = Boolean(field);
  if (slide && !field) {
    el("empty").querySelector("strong").textContent = "Adicione fotos desta lâmina";
    el("empty").querySelector("p").textContent = "Use ＋ Fotos para importar os campos microscópicos.";
  }
  el("inspector").hidden = !slide;
  if (!slide) { el("library-menu").open = true; return; }
  if (field) {
    const position = orderedFields().findIndex(f => f.id === field.id);
    el("field-position").textContent = (position + 1) + " / " + slide.fields.length;
    el("field-size").textContent = field.width + " × " + field.height + " px";
    el("analysis-count").textContent = field.analysis?.ran
      ? cells().length + " células candidatas · " + regions().length + " regiões"
      : "Análise automática disponível";
  }
  fit();
  renderOverlay();
  renderInspector();
  controls();
}

function controls() {
  el("analyze-slide").disabled = busy || !slide?.fields.some(f => !f.analysis?.ran);
  if (!field) return;
  const pos = orderedFields().findIndex(f => f.id === field.id);
  el("prev-field").disabled = pos === 0;
  el("next-field").disabled = pos === slide.fields.length - 1;
  el("analyze").hidden = Boolean(field.analysis?.ran);
  el("analyze").disabled = busy || Boolean(field.analysis?.ran);
  el("analyze").textContent = field.analysis?.ran ? "Campo analisado" : "Analisar campo";
  const selected = regions().findIndex(r => r.id === regionId);
  el("prev-region").disabled = selected <= 0;
  el("next-region").disabled = selected === -1 || selected >= regions().length - 1;
}

function fit() {
  if (!field) return;
  const size = Math.min(viewport.clientWidth, viewport.clientHeight * field.width / field.height);
  el("frame").style.width = Math.max(1, size * zoom) + "px";
  el("zoom-fit").textContent = zoom === 1 ? "Ajustar" : Math.round(zoom * 100) + "%";
}

function position(node, box) {
  const [x, y, right, bottom] = box;
  node.style.left = 100 * x / field.width + "%";
  node.style.top = 100 * y / field.height + "%";
  node.style.width = 100 * (right - x) / field.width + "%";
  node.style.height = 100 * (bottom - y) / field.height + "%";
}

function renderOverlay() {
  overlay.replaceChildren();
  overlay.classList.toggle("drawing", Boolean(drawing));
  el("draw-hint").hidden = !drawing;
  el("draw-hint").textContent = "Arraste no campo para marcar a área. Esc cancela.";
  el("draw").textContent = drawing ? "Cancelar desenho" : "＋ Região";
  if (!field) return;
  if (el("show-regions").checked) {
    for (const item of regions()) {
      const marker = document.createElement("button");
      marker.type = "button";
      marker.className = "marker";
      marker.classList.toggle("selected", item.id === regionId);
      marker.setAttribute("aria-label", "Selecionar " + item.title);
      const label = document.createElement("span");
      label.textContent = item.title;
      marker.append(label);
      position(marker, item.box);
      marker.addEventListener("click", () => { el("review-tools").open = true; selectRegion(item.id); });
      overlay.append(marker);
    }
  }
  for (const cell of cells()) {
    if (!el("show-cells").checked) continue;
    const selected = cell.id === cellId;
    if (selected) {
      const box = document.createElement("div");
      box.className = "detector-box";
      position(box, cell.box);
      overlay.append(box);
    }
    const dot = document.createElement("button");
    dot.type = "button";
    dot.className = "cell-point";
    dot.setAttribute("aria-label", "Célula " + cell.id);
    dot.setAttribute("aria-pressed", String(selected));
    dot.style.left = 100 * cell.center[0] / field.width + "%";
    dot.style.top = 100 * cell.center[1] / field.height + "%";
    dot.onclick = () => inspectCell(cell);
    overlay.append(dot);
  }
}

function inspectCell(cell) {
  cellId = cell?.id;
  if (cell) el("show-cells").checked = true;
  renderOverlay();
  updateLens();
  drawCrop();
  for (const btn of el("region-cells").children) {
    if (btn.dataset.cell === String(cellId)) btn.setAttribute("aria-current", "true");
    else btn.removeAttribute("aria-current");
  }
}

function updateLens() {
  const cell = cells().find(item => item.id === cellId);
  el("cell-lens").hidden = !field;
  el("lens-detail").hidden = !cell;
  el("lens-hint").hidden = Boolean(cell);
  if (!cell) return;
  el("lens-title").textContent = "Célula " + cell.id;
  el("lens-score").textContent = format.format(cell.abnormal);
  const ctx = el("lens-crop").getContext("2d");
  ctx.fillStyle = "white";
  ctx.fillRect(0, 0, 224, 224);
  if (image.complete && image.naturalWidth) {
    // Match Python round() at half-pixel ties in crop_region.
    const nearest = n => n % 1 === 0.5 ? 2 * Math.round((n - 0.5) / 2) : Math.round(n);
    ctx.drawImage(image, 112 - nearest(cell.center[0]), 112 - nearest(cell.center[1]));
  }
}

el("clear-cell").onclick = () => inspectCell(null);

function selectRegion(id) {
  if (!mayLeave()) return;
  dirty = false;
  mode = "region";
  regionId = id;
  cellId = undefined;
  renderOverlay();
  renderInspector();
  controls();
}

function renderInspector() {
  updateLens();
  for (const btn of document.querySelectorAll("[data-mode]")) {
    btn.setAttribute("aria-pressed", btn.dataset.mode === mode);
    btn.disabled = !field && btn.dataset.mode !== "slide";
  }
  const current = region();
  el("regions-panel").hidden = mode !== "region" || !field;
  el("region-detail").hidden = !current || mode !== "region";
  const list = el("region-list");
  list.replaceChildren();
  if (!regions().length) {
    const hint = document.createElement("p");
    hint.textContent = "Analise o campo ou desenhe uma região.";
    list.append(hint);
  }
  for (const item of regions()) {
    const count = cellMembers(item).length;
    list.append(button(item.title, count + " cél. · " + statuses[item.status],
      item.id === regionId, () => selectRegion(item.id)));
  }
  const selected = list.querySelector("[aria-current]");
  if (selected) {
    const bounds = list.getBoundingClientRect();
    const rect = selected.getBoundingClientRect();
    if (rect.top < bounds.top) list.scrollTop += rect.top - bounds.top;
    if (rect.bottom > bounds.bottom) list.scrollTop += rect.bottom - bounds.bottom;
  }
  const items = el("region-cells");
  items.replaceChildren();
  const members = cellMembers(current);
  el("region-score").textContent = members.length
    ? "Maior escore anormal entre as células: " + format.format(Math.max(...members.map(c => c.abnormal)))
    : "";
  for (const cell of members) {
    const label = "Célula " + cell.id;
    const scores = "Normal " + format.format(1 - cell.abnormal) +
      " · Anormal " + format.format(cell.abnormal);
    const btn = button(label, scores, cell.id === cellId, () => inspectCell(cell));
    btn.dataset.cell = cell.id;
    items.append(btn);
  }
  if (current && !items.children.length) items.textContent = "Sem células detectadas dentro da região.";
  drawCrop();
  loadForm();
}

function drawCrop() {
  const current = region();
  if (!current || !image.complete || !image.naturalWidth) return;
  const selected = cells().find(c => c.id === cellId);
  const [x, y, right, bottom] = selected?.box || current.box;
  const canvas = el("crop");
  const ctx = canvas.getContext("2d");
  const w = right - x, h = bottom - y;
  const scale = Math.min(canvas.width / w, canvas.height / h);
  ctx.fillStyle = "#0c101b";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, x, y, w, h, (canvas.width - w * scale) / 2,
    (canvas.height - h * scale) / 2, w * scale, h * scale);
}

function loadForm() {
  const current = mode === "slide" ? slide.review : mode === "field" ? field?.review : region();
  const form = el("review-form");
  const slot = el(mode === "region" ? "region-review-slot" : "general-review-slot");
  if (form.parentNode !== slot) slot.append(form);
  form.hidden = !current;
  if (!current) return;
  el("review-title").textContent = {
    slide: "Conclusão da lâmina", field: "Classificação do campo", region: "Classificação da região",
  }[mode];
  el("region-title-label").hidden = mode !== "region";
  el("slide-report").hidden = mode !== "slide";
  el("bethesda").value = current.bethesda || "";
  el("adequacy").value = current.adequacy || "";
  el("region-title").value = mode === "region" ? current.title : "";
  el("status").value = current.status;
  el("notes").value = current.notes;
}

async function saveField(nextRegions, review = field.review) {
  const updated = await api("fields/" + field.id, "PUT", { ...review, regions: nextRegions,
    revision: field.revision });
  slide.fields = slide.fields.map(f => f.id === updated.id ? updated : f);
  field = updated;
  return updated;
}

function startDraw(kind) {
  if (!field || !mayLeave()) return;
  dirty = false;
  loadForm();
  drawing = drawing === kind ? null : kind;
  renderOverlay();
}

function point(event) {
  const area = overlay.getBoundingClientRect();
  const bound = value => Math.max(0, Math.min(1, value));
  return [bound((event.clientX - area.left) / area.width) * field.width,
    bound((event.clientY - area.top) / area.height) * field.height];
}

function rectangle(a, b) {
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
}

overlay.addEventListener("pointerdown", event => {
  if (!drawing || event.button !== 0) return;
  const node = document.createElement("div");
  node.className = "draft";
  overlay.append(node);
  drag = { start: point(event), node };
  position(node, rectangle(drag.start, drag.start));
  overlay.setPointerCapture(event.pointerId);
});
overlay.addEventListener("pointermove", event => {
  if (drag) position(drag.node, rectangle(drag.start, point(event)));
});
overlay.addEventListener("pointercancel", () => {
  drag?.node.remove();
  drag = null;
});
overlay.addEventListener("pointerup", event => {
  if (!drag) return;
  const box = rectangle(drag.start, point(event));
  drag.node.remove();
  drag = null;
  if (box[2] - box[0] < 8 || box[3] - box[1] < 8) return;
  const kind = drawing;
  drawing = null;
  renderOverlay();
  execute(async () => {
    const newId = kind === "redraw" ? regionId : crypto.randomUUID();
    const next = kind === "redraw"
      ? regions().map(r => r.id === regionId ? { ...r, box } : r)
      : [...regions(), { id: newId, title: "Região manual " + (regions().length + 1),
          status: "pendente", notes: "", box }];
    await saveField(next);
    mode = "region";
    el("show-regions").checked = true;
    el("review-tools").open = true;
    regionId = newId;
    cellId = undefined;
    render();
    message("Região salva.");
  });
});

el("show-regions").onchange = renderOverlay;
el("show-cells").onchange = () => inspectCell(null);
el("draw").onclick = () => startDraw("new");
el("redraw").onclick = () => startDraw("redraw");
el("remove").onclick = () => {
  if (!mayLeave() || !window.confirm("Remover a região selecionada?")) return;
  execute(async () => {
    await saveField(regions().filter(r => r.id !== regionId));
    dirty = false;
    regionId = regions()[0]?.id;
    cellId = undefined;
    render();
    message("Região removida.");
  });
};
image.onload = () => { drawCrop(); updateLens(); };
window.addEventListener("resize", fit);
window.addEventListener("keydown", event => {
  if (event.key === "Escape" && drawing) {
    drawing = drag = null;
    renderOverlay();
  }
});
window.addEventListener("beforeunload", event => {
  if (dirty) event.preventDefault();
});
el("zoom-in").onclick = () => { zoom = Math.min(4, zoom * 1.35); fit(); };
el("zoom-out").onclick = () => { zoom = Math.max(1, zoom / 1.35); fit(); };
el("zoom-fit").onclick = () => { zoom = 1; fit(); };

function moveField(delta) {
  if (!mayLeave()) return;
  const ordered = orderedFields();
  const pos = ordered.findIndex(f => f.id === field.id);
  const next = ordered[pos + delta];
  if (next) openField(next.id);
}
function moveRegion(delta) {
  const next = regions()[regions().findIndex(r => r.id === regionId) + delta];
  if (next) selectRegion(next.id);
}
el("prev-field").onclick = () => moveField(-1);
el("next-field").onclick = () => moveField(1);
el("prev-region").onclick = () => moveRegion(-1);
el("next-region").onclick = () => moveRegion(1);
for (const tab of document.querySelectorAll("[data-mode]")) {
  tab.onclick = () => {
    if (!mayLeave()) return;
    dirty = false;
    mode = tab.dataset.mode;
    renderInspector();
  };
}

el("new-slide").onclick = () => {
  if (!mayLeave()) return;
  el("create-form").reset();
  el("create-dialog").showModal();
};
el("cancel-create").onclick = () => el("create-dialog").close();
el("create-form").onsubmit = event => {
  event.preventDefault();
  execute(async () => {
    const { id } = await api("slides", "POST", { title: el("slide-name").value });
    el("create-dialog").close();
    await refreshIndex();
    await openSlide(id);
  });
};
el("add-images").onclick = () => {
  if (mayLeave()) el("images").click();
};
el("images").onchange = event => {
  const files = [...event.target.files];
  event.target.value = "";
  if (!files.length) return;
  execute(async () => {
    const form = new FormData();
    for (const file of files) form.append("images", file);
    const { ids } = await api("slides/" + slide.id + "/fields", "POST", form);
    slide = await api("slides/" + slide.id);
    mode = "region";
    await refreshIndex();
    openField(ids[0]);
    message(ids.length + " campo(s) adicionado(s).");
  });
};
el("field-order").onchange = () => {
  renderLibrary();
  if (field) el("field-position").textContent = (orderedFields().findIndex(f => f.id === field.id) + 1)
    + " / " + slide.fields.length;
  controls();
};
el("analyze-slide").onclick = () => {
  if (!mayLeave()) return;
  dirty = false;
  loadForm();
  execute(async () => {
    const pending = slide.fields.filter(f => !f.analysis?.ran);
    controls();
    for (const [i, item] of pending.entries()) {
      message("Analisando campos da lâmina: " + (i + 1) + " / " + pending.length);
      const updated = await api("fields/" + item.id + "/analyze", "POST");
      slide.fields = slide.fields.map(f => f.id === updated.id ? updated : f);
      if (field?.id === updated.id) {
        field = updated;
        regionId = regions()[0]?.id;
      }
      render();
    }
    el("field-order").value = "priority";
    render();
    message("Análise da lâmina concluída.");
  });
};
el("analyze").onclick = () => {
  if (!mayLeave()) return;
  dirty = false;
  loadForm();
  execute(async () => {
    controls();
    message("Localizando e classificando células…");
    const updated = await api("fields/" + field.id + "/analyze", "POST");
    slide.fields = slide.fields.map(f => f.id === updated.id ? updated : f);
    field = updated;
    regionId = regions()[0]?.id;
    mode = "region";
    render();
    message("Análise concluída.");
  });
};
el("review-form").oninput = () => { dirty = true; };
el("review-form").onsubmit = event => {
  event.preventDefault();
  execute(async () => {
    const update = { status: el("status").value, notes: el("notes").value };
    if (mode === "slide") {
      slide = await api("slides/" + slide.id, "PUT", { ...update, revision: slide.revision,
        bethesda: el("bethesda").value, adequacy: el("adequacy").value });
      await refreshIndex();
    } else if (mode === "field") {
      await saveField(regions(), update);
    } else {
      await saveField(regions().map(item => item.id === regionId
        ? { ...item, ...update, title: el("region-title").value.trim() } : item));
    }
    dirty = false;
    render();
    message("Revisão salva.");
  });
};

execute(async () => {
  await refreshIndex();
  if (index.length) await openSlide(index[0].id);
  else render();
});
