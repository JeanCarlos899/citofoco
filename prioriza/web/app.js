const element = id => document.getElementById(id);
const image = element("image");
const menu = element("examples");
const overlay = element("overlay");
const file = element("file");
const limit = element("limit");
const queue = element("queue");
const boxes = element("boxes");
const state = element("state");
let result = null;
let selected = 1;
let sequence = 0;
let localUrl;
let pending;
const percent = value => new Intl.NumberFormat("pt-BR", {
  style: "percent", maximumFractionDigits: 1,
}).format(value);

function render() {
  queue.replaceChildren();
  boxes.replaceChildren();
  element("detail").hidden = true;
  element("queue-empty").hidden = Boolean(result?.regions.length);
  if (!result?.regions.length) return;
  const visible = result.regions.slice(0, Number(limit.value));
  if (selected > visible.length) selected = 1;
  for (const region of visible) {
    const [x1, y1, x2, y2] = region.box;
    const marker = document.createElement("button");
    marker.type = "button";
    marker.className = "box";
    marker.dataset.region = region.id;
    marker.setAttribute("aria-label", "Selecionar região " + region.id);
    const label = document.createElement("span");
    label.textContent = region.id;
    marker.append(label);
    marker.style.left = percentPosition(x1, result.width);
    marker.style.top = percentPosition(y1, result.height);
    marker.style.width = percentPosition(x2 - x1, result.width);
    marker.style.height = percentPosition(y2 - y1, result.height);
    marker.addEventListener("click", () => selectRegion(region.id));
    boxes.append(marker);

    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.region = region.id;
    const number = document.createElement("span");
    number.textContent = String(region.id).padStart(2, "0");
    const score = document.createElement("b");
    score.textContent = percent(region.abnormal);
    button.append(number, document.createTextNode("Região " + region.id), score);
    button.addEventListener("click", () => selectRegion(region.id));
    row.append(button);
    queue.append(row);
  }
  selectRegion(selected);
}

function percentPosition(value, size) {
  return (100 * value / size) + "%";
}

function selectRegion(id) {
  selected = id;
  const region = result.regions[id - 1];
  for (const marker of document.querySelectorAll("[data-region]")) {
    const active = Number(marker.dataset.region) === id;
    marker.classList.toggle("selected", active);
    marker.setAttribute("aria-pressed", active);
  }
  element("detail").hidden = false;
  element("region-name").textContent = "Região " + id;
  element("score").textContent = percent(region.abnormal);
  const canvas = element("crop");
  const context = canvas.getContext("2d");
  const left = Math.round(region.center[0]) - 112;
  const top = Math.round(region.center[1]) - 112;
  context.fillStyle = "#fff";
  context.fillRect(0, 0, 224, 224);
  context.drawImage(image, -left, -top);
}

async function analyze({ example, upload, title }) {
  pending?.abort();
  pending = new AbortController();
  const token = ++sequence;
  result = null;
  selected = 1;
  render();
  element("count").textContent = "Analisando campo";
  element("queue-empty").textContent = "Buscando regiões para revisão…";
  element("filename").textContent = title;
  element("dimensions").textContent = "Campo original";
  state.classList.remove("error");
  state.textContent = "Executando os modelos…";
  overlay.disabled = true;
  const body = new FormData();
  if (localUrl) URL.revokeObjectURL(localUrl);
  localUrl = upload ? URL.createObjectURL(upload) : undefined;
  if (upload) body.append("image", upload);
  else body.append("example", example);
  image.src = localUrl || ("/api/examples/" + example);
  element("frame").hidden = true;
  element("empty").hidden = false;
  try {
    const response = await fetch("/api/analyze", { method: "POST", body, signal: pending.signal });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Falha na análise.");
    await image.decode();
    if (token !== sequence) return;
    result = data;
    element("frame").hidden = false;
    element("empty").hidden = true;
    overlay.disabled = !data.regions.length;
    element("count").textContent = data.regions.length + " regiões candidatas";
    element("dimensions").textContent = data.width + " × " + data.height + " px";
    element("queue-empty").textContent = "Nenhuma região candidata encontrada neste campo.";
    state.textContent = "Análise concluída";
    render();
  } catch (error) {
    if (token !== sequence || error.name === "AbortError") return;
    element("count").textContent = "Análise indisponível";
    element("queue-empty").textContent = "Selecione outro campo ou tente novamente.";
    state.classList.add("error");
    state.textContent = error.message;
  }
}

overlay.addEventListener("click", () => {
  boxes.hidden = !boxes.hidden;
  overlay.setAttribute("aria-pressed", !boxes.hidden);
  overlay.textContent = boxes.hidden ? "Mostrar marcações" : "Marcações visíveis";
});
limit.addEventListener("change", render);
file.addEventListener("change", () => {
  const upload = file.files[0];
  if (!upload) return;
  menu.value = "";
  analyze({ upload, title: upload.name });
  file.value = "";
});
menu.addEventListener("change", () => {
  if (menu.value) analyze({ example: menu.value, title: menu.selectedOptions[0].textContent });
});
async function loadExamples() {
  menu.replaceChildren(new Option("Selecione um campo", ""));
  try {
    const response = await fetch("/api/examples");
    if (!response.ok) throw new Error();
    for (const item of await response.json()) menu.add(new Option(item.name, item.id));
    if (menu.options.length > 1 && sequence === 0) {
      menu.selectedIndex = 1;
      menu.dispatchEvent(new Event("change"));
    }
  } catch {
    menu.disabled = true;
  }
}
loadExamples();
