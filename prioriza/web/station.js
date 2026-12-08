"use strict";
const $ = id => document.getElementById(id);
const labels = ["NILM","ASC-US","LSIL","ASC-H","HSIL","SCC"];
const pct = n => (100*n).toLocaleString("pt-BR",{maximumFractionDigits:1})+"%";
const abnormalScore = n => n < 0 ? "Sem escore" : pct(n) + " · classe anormal";
const isFlagged = cell => cell.abnormal > .5;
function flaggedSummary(cells) {
  const scored = cells.filter(c => Number.isFinite(c.abnormal));
  return scored.length ? scored.filter(isFlagged).length + " / " + scored.length + " sinalizadas" : "Sem células avaliadas";
}
const opt = (value,text) => new Option(text,value);
let suppressRegionClick = false;
let slide, field, selected=null, region=-1, mode="", page=0, pending=false, dragging=null;
const analysis = () => field?.analysis || {};
const cuts = () => analysis().divisions || {x:[1/3,2/3],y:[1/3,2/3]};
const status = text => $("status").textContent=text;
function points(f=field) {
  const a=f?.analysis || {}, findings=a.findings || {};
  const points=(a.cells || []).map(c=>({...c,id:String(c.id),original:c.center,...findings[c.id]}));
  for(const [id,item] of Object.entries(findings)) if(item.source==="manual") points.push({...item,id});
  return points;
}
function cell(){return points().find(c=>c.id===selected)}
function area(c,f=field){
  const d=f.analysis?.divisions || {x:[1/3,2/3],y:[1/3,2/3]};
  const axis=(n,limits)=>limits.reduce((i,cut)=>i+Number(n>=cut),0);
  return axis(c.center[0]/f.width,d.x)+3*axis(c.center[1]/f.height,d.y);
}
function strongest(list){return labels.filter(label=>list.some(c=>c.label===label)).at(-1) || "sem classe registrada"}
function maxScore(list){return list.reduce((v,c)=>Math.max(v,c.abnormal??-1),-1)}
async function api(url,method="GET",data){
  const multipart = data instanceof FormData;
  const response = await fetch("/api/" + url, {
    method,
    headers: data && !multipart ? {"Content-Type": "application/json"} : {},
    body: multipart ? data : data ? JSON.stringify(data) : undefined,
  });
  const result=await response.json();
  if(!response.ok) throw Error(result.error||"Falha na operação.");
  return result;
}
let restorePending = false;

async function run(action, report = status){
  if(pending)return;
  pending=true; document.querySelector("main").inert=true; document.querySelector("header").inert=true; $("library").inert=true; $("field-list").inert=true;
  try { await action(); }
  catch (error) { report(error.message); }
  finally {
    pending = false;
    for (const node of [$("workspace"), document.querySelector("header"), $("library"), $("field-list")]) node.inert = false;
    if (restorePending) {
      restorePending = false;
      queueMicrotask(restoreLocation);
    }
  }
}
function renderSlideStatus() {
  const highest = strongest(slide.fields.flatMap(f => points(f)));
  $("header-finding").textContent = "Maior achado · " + highest;
}
function updateField(f) {
  field = f;
  slide.fields = slide.fields.map(item=>item.id===f.id?f:item);
  renderSlideStatus();
}
async function savePoint(c,changes){
  const next={center:c.center,label:c.label||"",note:c.note||"",...changes,revision:field.revision};
  updateField(await api("fields/"+field.id+"/findings/"+c.id,"PUT",next));
  selected=c.id;mode=""; if(region>=0)region=area(cell());render();status("Achado salvo.");
}
function ranking() {
  return [...slide.fields].sort((a,b) => {
    const first = points(a), second = points(b);
    const byCount = $("field-sort").value === "flagged" ? second.filter(isFlagged).length-first.filter(isFlagged).length : 0;
    return byCount || maxScore(second)-maxScore(first) || a.title.localeCompare(b.title);
  });
}
function priorityRegions() {
  const all = points();
  return Array.from({length: 9}, (_, id) => ({id, score: maxScore(all.filter(c => area(c) === id))}))
    .sort((a,b) => b.score - a.score || a.id - b.id);
}

function slidePath(id) {
  return "/laminas/" + encodeURIComponent(id);
}

function navigate(path, target = {}) {
  if (restorePending) return;
  if (location.pathname !== path) history.pushState(target, "", path);
  else if (Object.keys(target).length) history.replaceState(target, "", path);
}

function openField(f, target = {}, writeHistory = true) {
  if (!f) return;
  if (writeHistory) navigate(slidePath(slide.id) + "/campos/" + encodeURIComponent(f.id),target);
  field = f;
  selected = target.cell || null;
  region = target.region ?? priorityRegions()[0].id;
  mode = "";
  $("field-list").hidden = true;
  $("workspace").hidden = false;
  $("image").src = "/api/fields/" + f.id + "/image";
  render();
  status("");
  if (!analysis().ran) setTimeout(() => {
    if (!restorePending && field?.id === f.id && !$("workspace").hidden && !analysis().ran) run(analyzeField);
  }, 0);
}

async function analyzeField() {
  $("analyzing").hidden = false;
  $("workspace").setAttribute("aria-busy", "true");
  status("Analisando as células do campo…");
  try {
    updateField(await api("fields/" + field.id + "/analyze", "POST"));
    region = cell() ? area(cell()) : priorityRegions()[0].id;
    render();
    status("Campo analisado.");
  } finally {
    $("analyzing").hidden = true;
    $("workspace").removeAttribute("aria-busy");
  }
}

async function openSlide(id, writeHistory = true) {
  slide = await api("slides/" + id);
  fieldsPage = 0;
  $("field-sort").value = "priority";
  $("library").hidden = true;
  $("breadcrumb").hidden = false;
  $("review-actions").hidden = false;
  $("slide-name").textContent = slide.title;
  renderSlideStatus();
  if (writeHistory) navigate(slidePath(id));
  showFields();
}

function fit(){
  if(!field)return;
  const stage=$("stage"), scale=Math.min(stage.clientWidth/field.width,stage.clientHeight/field.height);
  $("frame").style.width=field.width*scale+"px";$("frame").style.height=field.height*scale+"px";
}
function locate(node,x,y,w,h){
  Object.assign(node.style,{left:100*x+"%",top:100*y+"%"});
  if(w!==undefined)Object.assign(node.style,{width:100*w+"%",height:100*h+"%"});
}
function marker(cls){const n=document.createElement("div");n.className=cls;$("overlay").append(n);return n}
function coords(event){
  const r=$("frame").getBoundingClientRect();
  return [Math.max(0,Math.min(field.width-1,Math.round((event.clientX-r.left)*field.width/r.width))),
    Math.max(0,Math.min(field.height-1,Math.round((event.clientY-r.top)*field.height/r.height)))];
}
function draw(){
  const overlay=$("overlay");overlay.replaceChildren();overlay.classList.toggle("action",mode==="add"||mode==="move");
  if(!field)return;
  const d=dragging?.cuts || cuts();
  for (const axis of ["x", "y"]) {
    for (const value of d[axis]) {
      const line = marker("boundary " + axis);
      if (axis === "x") { locate(line,value,0); line.style.height = "100%"; }
      else { locate(line,0,value); line.style.width = "100%"; }
    }
  }
  if (region >= 0) {
    const x = [0, ...d.x, 1], y = [0, ...d.y, 1];
    const col = region % 3, row = Math.floor(region / 3);
    locate(marker("region-area"),x[col],y[row],x[col+1]-x[col],y[row+1]-y[row]);
    if (!mode) {
      for (const i of [col,col+1]) for (const j of [row,row+1]) {
        const edges = {};
        if (i > 0 && i < 3) edges.x = i-1;
        if (j > 0 && j < 3) edges.y = j-1;
        if (!Object.keys(edges).length) continue;
        const handle = marker("corner-handle " + (edges.x === undefined ? "vertical" :
          edges.y === undefined ? "horizontal" : (i-col === j-row ? "diagonal" : "diagonal-reverse")));
        locate(handle,x[i],y[j]);
        handle.onpointerdown = event => {
          if (event.button !== 0) return;
          event.preventDefault();
          dragging = {edges, cuts: structuredClone(cuts()), origin: coords(event), changed: false};
          overlay.setPointerCapture(event.pointerId);
        };
      }
    }
  }
  for(const c of points()){
    const active=c.id===selected, elevated=isFlagged(c);
    const dot=document.createElement("button");dot.className="point"+(elevated?" high":"")+(c.label?" reviewed":"");
    dot.type="button";dot.setAttribute("aria-label","Célula "+c.id+(elevated?", escore acima de 50%":""));
    dot.setAttribute("aria-pressed",String(active));dot.title=(c.label||"Sem classe")+(c.abnormal!=null?" · "+abnormalScore(c.abnormal):" · manual");
    locate(dot,c.center[0]/field.width,c.center[1]/field.height);
    if(region>=0 && area(c)!==region && !active)dot.style.opacity=".32";
    if(mode)dot.style.pointerEvents="none";
    installPointInteraction(dot, () => c);
    overlay.append(dot);
    if(active){
      const [cx,cy]=c.center;
      const box=$("box").value==="model"&&c.box?c.box:[cx-72,cy-72,cx+72,cy+72];
      locate(marker("guide"),box[0]/field.width,box[1]/field.height,(box[2]-box[0])/field.width,(box[3]-box[1])/field.height);
    }
  }
}
function installPointInteraction(dot, getPoint, fromSidebar = false) {
  let gesture;
  let moved = false;
  dot.onpointerdown = event => {
    if (event.button !== 0 || pending || !getPoint()) return;
    moved = false;
    gesture = {x: event.clientX, y: event.clientY, id: event.pointerId};
    dot.setPointerCapture(event.pointerId);
  };
  dot.onpointermove = event => {
    if (gesture?.id !== event.pointerId) return;
    moved ||= Math.hypot(event.clientX - gesture.x, event.clientY - gesture.y) >= 4;
    if (!moved) return;
    const [x, y] = coords(event);
    const preview = fromSidebar ? $("overlay").querySelector('.point[aria-pressed="true"]') : dot;
    if (preview) {
      locate(preview, x / field.width, y / field.height);
      preview.classList.add("moving");
    }
  };
  dot.onpointerup = event => {
    if (gesture?.id !== event.pointerId) return;
    gesture = null;
    if (moved) {
      const bounds = $("frame").getBoundingClientRect();
      if (fromSidebar && (event.clientX < bounds.left || event.clientX >= bounds.right ||
          event.clientY < bounds.top || event.clientY >= bounds.bottom)) {
        draw();
        status("Solte o ponto dentro do campo.");
        return;
      }
      const center = coords(event);
      const point = getPoint();
      if (!point) return;
      run(async () => {
        try { await savePoint(point, {center}); }
        finally { render(); }
      });
    }
  };
  dot.onpointercancel = () => { gesture = null; draw(); };
  dot.onclick = event => {
    event.stopPropagation();
    if (moved) return;
    if (fromSidebar) {
      setMode("move","Clique na nova posição no campo ou arraste a partir do botão.");
      return;
    }
    const point = getPoint();
    selected = point.id;
    region = area(point);
    render();
    $("classes").querySelector("button").focus({preventScroll:true});
    status("Selecione a classe para salvar.");
  };
}

installPointInteraction($("move-point"), cell, true);

$("overlay").onpointermove = event => {
  if (!dragging) return;
  const {edges, cuts: divisions, origin} = dragging;
  const position = coords(event);
  if (Math.hypot(position[0]-origin[0],position[1]-origin[1]) < 2 && !dragging.changed) return;
  dragging.changed = true;
  const original = cuts();
  for (const [axis,index] of Object.entries(edges)) {
    const coordinate = axis === "x" ? 0 : 1;
    const size = axis === "x" ? field.width : field.height;
    const values = divisions[axis];
    const next = original[axis][index] + (position[coordinate]-origin[coordinate])/size;
    values[index] = Math.max((index ? values[0] : 0)+.041, Math.min((index ? 1 : values[1])-.041,next));
  }
  draw();
};
$("overlay").onpointercancel = () => { dragging=null; draw(); };
$("overlay").onpointerup = () => {
  if (!dragging) return;
  const {cuts: divisions, changed} = dragging;
  dragging=null;
  suppressRegionClick = true;
  setTimeout(() => { suppressRegionClick = false; },0);
  if (!changed) return;
  run(async () => {
    try {
      updateField(await api("fields/"+field.id+"/divisions","PUT",{...divisions,revision:field.revision}));
      status("Limites salvos.");
    } finally { render(); }
  });
};
$("overlay").onclick=e=>{
  if (suppressRegionClick || e.target.closest(".corner-handle")) return;
  const center=coords(e);
  if(!mode){region=area({center});selected=null;render();return}
  if (mode === "move" && cell()) { const point = cell(); run(() => savePoint(point,{center})); return; }
  if(mode!=="add")return;
  const c={id:"manual-"+crypto.randomUUID(),center};
  run(()=>savePoint(c,{center}));
};
function inspect(){
  const c=cell();$("inspect").hidden=!c;$("hint").hidden=!!c;
  $("cell-title").textContent=c?(c.source==="manual"?"Célula manual":"Célula "+c.id):"Inspeção celular";
  if(!c)return;
  $("box").options[1].disabled=!c.box;if(!c.box)$("box").value="fixed";
  const ctx=$("crop").getContext("2d");ctx.fillStyle="white";ctx.fillRect(0,0,224,224);
  // Preserve the classifier input and its score after the annotation moves.
  const [x,y]=c.original||c.center;
  const round=n=>n%1===.5?2*Math.round((n-.5)/2):Math.round(n);
  if($("image").complete && $("image").naturalWidth)ctx.drawImage($("image"),112-round(x),112-round(y));
  $("score").textContent=c.abnormal!=null?"IA · "+abnormalScore(c.abnormal):"Ponto manual";
  for(const btn of $("classes").children)btn.setAttribute("aria-pressed",String(btn.textContent===c.label));
}
function render(){
  const ordered=ranking();$("fields").replaceChildren(...ordered.map((f,i)=>opt(f.id,f.title+" · "+(f.analysis?.ran ? flaggedSummary(points(f)) : "A analisar")+(f.analysis?.finished?" · Finalizado":""))));
  if(field)$("fields").value=field.id;
  const idx=ordered.findIndex(f=>f.id===field?.id);
  $("prev").disabled=idx<=0;$("next").disabled=idx<0||idx>=ordered.length-1;
  $("analyze").hidden=!field||!!analysis().ran;
  const all=points(), areas=priorityRegions();
  $("regions").replaceChildren(opt(-1,"Campo inteiro"),...areas.map(({id,score})=>opt(id,"Região "+(id+1)+" · "+(score < 0 ? "Sem células avaliadas" : "Pico celular "+pct(score)))));
  $("finish").textContent = analysis().finished ? "Reabrir campo" : "Finalizar campo";
  $("next-open").hidden = !analysis().finished || !nextOpenField();
  const noteLabel = region < 0 ? "Nota do campo" : "Nota da região " + (region+1);
  $("context-note").setAttribute("aria-label",noteLabel);
  $("context-note").title = noteLabel;
  $("regions").value=region;
  $("summary").textContent=field?(region>=0?"Região "+(region+1)+" · "+strongest(all.filter(c=>area(c)===region))+" | ":"")+"Campo · "+strongest(all):"";
  for(const [id,name] of [["add","add"]]) $(id).setAttribute("aria-pressed",String(mode===name));
  for(const id of ["add","regions","context-note"])$(id).disabled=!field;
  $("move-point").setAttribute("aria-pressed",String(mode==="move"));
  $("field-evidence").textContent = field?.analysis?.ran ? flaggedSummary(all) + " no campo" : "";
  $("frame").hidden=!field;fit();inspect();draw();renderSideNotes();
}
function setMode(next,hint){if(!field)return;mode=mode===next?"":next;render();status(mode?hint:"");}
$("add").onclick=()=>setMode("add","Clique no campo para adicionar uma célula.");
$("box").onchange=draw;
$("regions").onchange=()=>{region=Number($("regions").value);selected=null;mode="";render()};
$("fields").onchange=()=>openField(slide.fields.find(f=>f.id===$("fields").value));
$("prev").onclick=()=>openField(ranking()[$("fields").selectedIndex-1]);
$("next").onclick=()=>openField(ranking()[$("fields").selectedIndex+1]);
$("analyze").onclick = () => run(analyzeField);
function nextOpenField() {
  const fields = ranking();
  const i = fields.indexOf(field);
  return [...fields.slice(i+1), ...fields.slice(0,i)].find(f => !f.analysis?.finished);
}
async function saveProgress(changes) {
  updateField(await api("fields/" + field.id + "/review-progress", "PATCH", {...changes, revision:field.revision}));
  render();
}
$("finish").onclick = () => run(async () => {
  const finished = !analysis().finished;
  await saveProgress({finished});
  status(finished ? (nextOpenField() ? "Campo finalizado. Continue no próximo campo em aberto." : "Todos os campos foram finalizados.") : "Campo reaberto.");
});
$("next-open").onclick = () => openField(nextOpenField());
for(const label of labels){
  const b=document.createElement("button");b.textContent=label;
  b.onclick=()=>run(()=>savePoint(cell(),{label}));$("classes").append(b);
}
let noteRegion = null;
function editNote(regionIndex) {
  noteRegion = regionIndex;
  const title = noteRegion === null ? "Observação da célula" :
    noteRegion < 0 ? "Observação do campo" : "Observação da região " + (noteRegion+1);
  $("note-title").textContent = title;
  $("note-error").textContent = "";
  $("text").value = (noteRegion === null ? cell().note :
    noteRegion < 0 ? field.review?.notes : analysis().region_notes?.[noteRegion]) || "";
  $("notes").showModal();
  $("text").focus();
}
function renderSideNotes() {
  const entries = [
    ["Campo", field?.review?.notes, -1],
    ["Região " + (region+1), region >= 0 && analysis().region_notes?.[region], region],
    ["Célula", cell()?.note, null],
  ].filter(([,note]) => note);
  const panel = $("side-notes");
  panel.replaceChildren();
  panel.hidden = !entries.length;
  for (const [title,note,target] of entries) {
    const preview = document.createElement("button");
    preview.type = "button";
    preview.className = "note-preview";
    const label = document.createElement("strong");
    label.textContent = "Nota · " + title;
    const text = document.createElement("span");
    text.textContent = note;
    preview.append(label,text);
    preview.onclick = () => editNote(target);
    panel.append(preview);
  }
}
$("note").onclick = () => editNote(null);
$("context-note").onclick = () => editNote(region);
$("save-note").onclick = () => run(async () => {
  const note = $("text").value;
  if (noteRegion === null) await savePoint(cell(), {note});
  else if (noteRegion < 0) await saveProgress({field_note:note});
  else await saveProgress({region:noteRegion, note});
  $("notes").close();
  status("Observação salva.");
}, message => $("note-error").textContent = message);
for(const b of document.querySelectorAll("[data-close]"))b.onclick=()=>b.closest("dialog").close();
$("filter").replaceChildren(opt("","Todas as classes"),...labels.map(l=>opt(l,l)));
function records(){
  $("slide-summary").textContent="Maior achado registrado · "+strongest(slide.fields.flatMap(f=>points(f)));
  const entries=slide.fields.flatMap(f=>points(f).filter(c=>(c.label||c.note||c.source==="manual")&&(!$("filter").value||c.label===$("filter").value)).map(c=>({f,c})));
  entries.sort((a,b)=>labels.indexOf(b.c.label)-labels.indexOf(a.c.label));
  const size=Math.max(1,Math.min(6,Math.floor((window.innerHeight-205)/48)));
  const pages=Math.max(1,Math.ceil(entries.length/size));page=Math.min(page,pages-1);
  $("records").replaceChildren();
  if(!entries.length)$("records").textContent="Nenhum achado para este filtro.";
  for(const {f,c} of entries.slice(page*size,(page+1)*size)){
    const b=document.createElement("button");b.textContent=(c.label||"Sem classe")+" · "+f.title+" · Região "+(area(c,f)+1)+(c.note?" · "+c.note:"");b.title=c.note||"";
    b.onclick=()=>{$("collection").close();openField(f,{cell:c.id,region:area(c,f)})};$("records").append(b);
  }
  $("page").textContent=(page+1)+" / "+pages+" · "+entries.length+" achados";
  $("back").disabled=!page;$("forward").disabled=page===pages-1;
}
$("archive").onclick=()=>{if(!slide)return;page=0;records();$("collection").showModal()};
$("filter").onchange=()=>{page=0;records()};$("back").onclick=()=>{page--;records()};$("forward").onclick=()=>{page++;records()};
document.onkeydown=e=>{if(e.key==="Escape"&&!dragging){mode="";if(slide)render()}};
$("image").onload=()=>{fit();inspect()};
new ResizeObserver(fit).observe($("stage"));
let libraryPage = 0;
let librarySlides = [];

function paintLibrary() {
  const columns = innerWidth < 620 ? 1 : innerWidth < 920 ? 2 : 3;
  const pageSize = columns * (innerHeight < 540 ? 1 : 2);
  const total = Math.max(1, Math.ceil(librarySlides.length / pageSize));
  libraryPage = Math.min(libraryPage, total - 1);
  window.citoUI.library($("library-grid"), librarySlides.slice(libraryPage*pageSize,(libraryPage+1)*pageSize),
    id => run(() => openSlide(id), message => $("library-status").textContent = message));
  $("library-pages").hidden = total === 1;
  $("library-prev").disabled = libraryPage === 0;
  $("library-next").disabled = libraryPage + 1 === total;
  $("library-count").textContent = (libraryPage + 1) + " de " + total;
  $("library-status").textContent = librarySlides.length ? "" : "A biblioteca ainda está vazia.";
}

async function showLibrary() {
  $("library").hidden = false;
  $("workspace").hidden = true;
  $("field-list").hidden = true;
  $("breadcrumb").hidden = true;
  $("review-actions").hidden = true;
  librarySlides = await api("slides");
  paintLibrary();
}

function loadLibrary() {
  return run(async () => {
    await showLibrary();
    navigate("/");
  }, message => $("library-status").textContent = message);
}
$("home").onclick = event => { event.preventDefault(); loadLibrary(); };
$("show-library").onclick = loadLibrary;
$("library-prev").onclick = () => { libraryPage--; paintLibrary(); };
$("library-next").onclick = () => { libraryPage++; paintLibrary(); };
window.addEventListener("resize", () => { if (!$("library").hidden) paintLibrary(); });
$("new-slide").onclick = () => {
  $("create-form").reset();
  $("create-error").textContent = "";
  $("create-slide").showModal();
  $("new-title").focus();
};
$("create-form").onsubmit = event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  if (!$("new-images").files.length) data.delete("images");
  $("create-error").textContent = "";
  run(async () => {
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const {id} = await api("slides", "POST", data);
      $("create-slide").close();
      await openSlide(id);
    } finally { submit.disabled = false; }
  }, message => {
    const target = $("create-slide").open ? "create-error" : "library-status";
    $(target).textContent = message;
  });
};
$("add-fields").onclick = () => $("more-files").click();
$("more-files").onchange = event => {
  const input = event.currentTarget;
  const data = new FormData();
  for (const file of input.files) data.append("images", file);
  input.value = "";
  if (!data.has("images")) return;
  run(async () => {
    const {ids} = await api("slides/" + slide.id + "/fields", "POST", data);
    slide = await api("slides/" + slide.id);
    navigate(slidePath(slide.id));
    showFields();
    $("field-list-status").textContent = ids.length + (ids.length === 1 ? " campo adicionado." : " campos adicionados.");
  }, message => { if ($("field-list").hidden) status(message); else $("field-list-status").textContent = message; });
};
let fieldsPage = 0;
let observationsPage = 0;

function showFields() {
  $("workspace").hidden = true;
  $("field-list").hidden = false;
  $("field-list-title").textContent = slide.title;
  const finished = slide.fields.filter(f => f.analysis?.finished).length;
  const total = slide.fields.length;
  const highest = strongest(slide.fields.flatMap(f => points(f)));
  $("field-list-summary").textContent = finished + " de " + total + " finalizados · Maior achado: " + highest;
  $("field-list-status").textContent = total ? "" : "Adicione imagens para começar.";
  const size = Math.max(1, Math.min(8, Math.floor((innerHeight-230)/48)));
  const pages = Math.max(1, Math.ceil(total/size));
  fieldsPage = Math.min(fieldsPage, pages-1);
  const rows = ranking().slice(fieldsPage*size,(fieldsPage+1)*size).map(f => ({
    id: f.id,
    title: f.title,
    score: f.analysis?.ran ? flaggedSummary(points(f)) : "A analisar",
    peak: maxScore(points(f)) < 0 ? "" : "Pico celular " + pct(maxScore(points(f))),
    finished: Boolean(f.analysis?.finished),
    finding: strongest(points(f)),
  }));
  window.citoUI.fields($("field-rows"), rows, id => openField(slide.fields.find(f => f.id === id)));
  $("field-pagination").hidden = pages === 1;
  $("fields-page").textContent = (fieldsPage+1) + " de " + pages;
  $("fields-back").disabled = fieldsPage === 0;
  $("fields-forward").disabled = fieldsPage+1 === pages;
}

function renderObservations() {
  const records = ranking().flatMap(f => [
    ...(f.review?.notes ? [{f,title:"Campo inteiro",note:f.review.notes,target:{region:-1}}] : []),
    ...Object.entries(f.analysis?.region_notes || {}).map(([id,note]) =>
      ({f, title:"Região "+(Number(id)+1), note, target:{region:Number(id)}})),
    ...points(f).filter(c => c.note).map(c =>
      ({f, title:c.source==="manual"?"Ponto manual":"Célula "+c.id, note:c.note, target:{cell:c.id,region:area(c,f)}})),
  ]);
  const pages = Math.max(1,records.length);
  observationsPage = Math.min(observationsPage,pages-1);
  $("observation-entries").replaceChildren();
  const record = records[observationsPage];
  if (record) {
    const title = document.createElement("h3");
    title.textContent = record.f.title + " · " + record.title;
    const note = document.createElement("p");
    note.className = "observation-text";
    note.textContent = record.note;
    const open = document.createElement("button");
    open.textContent = "Ir para " + record.title.toLowerCase();
    open.onclick = () => { $("observations").close(); openField(record.f,record.target); };
    $("observation-entries").append(title,note,open);
  } else $("observation-entries").textContent = "Nenhuma observação registrada.";
  $("obs-page").textContent = records.length ? (observationsPage+1) + " de " + records.length : "";
  $("obs-back").disabled = observationsPage === 0;
  $("obs-forward").disabled = observationsPage+1 === pages;
}

$("show-fields").onclick = () => {
  navigate(slidePath(slide.id));
  showFields();
};
$("field-sort").onchange = () => { fieldsPage=0; showFields(); };
$("fields-back").onclick = () => { fieldsPage--; showFields(); };
$("fields-forward").onclick = () => { fieldsPage++; showFields(); };
$("review-notes").onclick = () => { observationsPage=0; renderObservations(); $("observations").showModal(); };
$("obs-back").onclick = () => { observationsPage--; renderObservations(); };
$("obs-forward").onclick = () => { observationsPage++; renderObservations(); };
window.addEventListener("resize", () => { if (!$("field-list").hidden) showFields(); });
async function restoreLocation() {
  if (pending) {
    restorePending = true;
    return;
  }
  const parts = location.pathname.split("/").filter(Boolean);
  const target = history.state || {};
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  await run(async () => {
    try {
      if (!parts.length) {
        await showLibrary();
        return;
      }
      if (parts[0] !== "laminas" || ![2,4].includes(parts.length) ||
          (parts.length === 4 && parts[2] !== "campos")) throw Error("Endereço inválido.");
      await openSlide(decodeURIComponent(parts[1]),false);
      if (parts.length === 4) {
        const fieldId = decodeURIComponent(parts[3]);
        const requested = slide.fields.find(item => item.id === fieldId);
        if (!requested) {
          history.replaceState({}, "", slidePath(slide.id));
          $("field-list-status").textContent = "Campo não encontrado nesta lâmina.";
          return;
        }
        openField(requested, target, false);
      }
    } catch (error) {
      await showLibrary();
      history.replaceState({}, "", "/");
      $("library-status").textContent = error.message;
    }
  }, message => $("library-status").textContent = message);
}

window.addEventListener("popstate", restoreLocation);
restoreLocation();
