import { stationUi } from "@/components/review-lists"

export function mountStation() {
  const $ = (id) => document.getElementById(id)
  const labels = ["NILM", "ASC-US", "LSIL", "ASC-H", "HSIL", "SCC"]
  const pct = (n) =>
    (100 * n).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + "%"
  const abnormalScore = (n) =>
    n < 0 ? "Sem escore" : pct(n) + " · classe anormal"
  const isFlagged = (cell) => cell.abnormal > 0.5
  function flaggedSummary(cells) {
    const scored = cells.filter((c) => Number.isFinite(c.abnormal))
    return scored.length
      ? scored.filter(isFlagged).length + " / " + scored.length + " sinalizadas"
      : "Sem células avaliadas"
  }
  const opt = (value, text) => new Option(text, value)
  let suppressRegionClick = false
  let slide,
    field,
    selected = null,
    region = -1,
    mode = "",
    page = 0,
    pending = false,
    dragging = null
  const analysis = () => field?.analysis || {}
  const cuts = () =>
    analysis().divisions || { x: [1 / 3, 2 / 3], y: [1 / 3, 2 / 3] }
  const status = (text) => ($("status").textContent = text)
  function points(f = field) {
    const a = f?.analysis || {},
      findings = a.findings || {}
    const points = (a.cells || []).map((c) => ({
      ...c,
      id: String(c.id),
      original: c.center,
      ...findings[c.id],
    }))
    for (const [id, item] of Object.entries(findings))
      if (item.source === "manual") points.push({ ...item, id })
    return points
  }
  function cell() {
    return points().find((c) => c.id === selected)
  }
  function area(c, f = field) {
    const d = f.analysis?.divisions || { x: [1 / 3, 2 / 3], y: [1 / 3, 2 / 3] }
    const axis = (n, limits) =>
      limits.reduce((i, cut) => i + Number(n >= cut), 0)
    return (
      axis(c.center[0] / f.width, d.x) + 3 * axis(c.center[1] / f.height, d.y)
    )
  }
  function strongest(list) {
    return (
      labels.filter((label) => list.some((c) => c.label === label)).at(-1) ||
      "sem classe registrada"
    )
  }
  function maxScore(list) {
    return list.reduce((v, c) => Math.max(v, c.abnormal ?? -1), -1)
  }
  async function api(url, method = "GET", data) {
    const multipart = data instanceof FormData
    const response = await fetch("/api/" + url, {
      method,
      headers: data && !multipart ? { "Content-Type": "application/json" } : {},
      body: multipart ? data : data ? JSON.stringify(data) : undefined,
    })
    const result = await response.json()
    if (!response.ok) throw Error(result.error || "Falha na operação.")
    return result
  }
  let restorePending = false
  let slideAnalysis = null
  const activeAnalyses = new Map()

  async function run(action, report = status) {
    if (pending) return
    pending = true
    document.querySelector("main").inert = true
    document.querySelector("header").inert = true
    $("library").inert = true
    $("field-list").inert = true
    try {
      await action()
    } catch (error) {
      report(error.message)
    } finally {
      pending = false
      for (const node of [
        $("workspace"),
        document.querySelector("header"),
        $("library"),
        $("field-list"),
      ])
        node.inert = false
      if (restorePending) {
        restorePending = false
        queueMicrotask(restoreLocation)
      }
    }
  }
  function renderSlideStatus() {
    const highest = strongest(slide.fields.flatMap((f) => points(f)))
    $("header-finding").textContent = "Maior achado · " + highest
  }
  function updateField(f) {
    field = f
    slide.fields = slide.fields.map((item) => (item.id === f.id ? f : item))
    renderSlideStatus()
  }
  async function savePoint(c, changes) {
    const next = {
      center: c.center,
      label: c.label || "",
      note: c.note || "",
      ...changes,
      revision: field.revision,
    }
    updateField(
      await api("fields/" + field.id + "/findings/" + c.id, "PUT", next)
    )
    selected = c.id
    mode = ""
    if (region >= 0) region = area(cell())
    render()
    status("Achado salvo.")
  }
  function ranking() {
    return [...slide.fields].sort((a, b) => {
      const first = points(a),
        second = points(b)
      const byCount =
        $("field-sort").value === "flagged"
          ? second.filter(isFlagged).length - first.filter(isFlagged).length
          : 0
      return (
        byCount ||
        maxScore(second) - maxScore(first) ||
        a.title.localeCompare(b.title)
      )
    })
  }
  function priorityRegions() {
    const all = points()
    return Array.from({ length: 9 }, (_, id) => ({
      id,
      score: maxScore(all.filter((c) => area(c) === id)),
    })).sort((a, b) => b.score - a.score || a.id - b.id)
  }

  function slidePath(id) {
    return "/laminas/" + encodeURIComponent(id)
  }

  function navigate(path, target = {}) {
    if (restorePending) return
    if (location.pathname !== path) history.pushState(target, "", path)
    else if (Object.keys(target).length) history.replaceState(target, "", path)
  }

  function openField(f, target = {}, writeHistory = true) {
    if (!f) return
    if (writeHistory)
      navigate(
        slidePath(slide.id) + "/campos/" + encodeURIComponent(f.id),
        target
      )
    field = f
    resetViewport()
    selected = target.cell || null
    region = target.region ?? priorityRegions()[0].id
    mode = ""
    $("field-list").hidden = true
    $("workspace").hidden = false
    $("image").src = "/api/fields/" + f.id + "/image"
    render()
    status("")
    if (needsAnalysis(f))
      setTimeout(() => {
        if (
          !restorePending &&
          field?.id === f.id &&
          !$("workspace").hidden &&
          needsAnalysis(field)
        )
          run(analyzeField)
      }, 0)
  }

  function requestAnalysis(id) {
    if (!activeAnalyses.has(id)) {
      activeAnalyses.set(
        id,
        api("fields/" + id + "/analyze", "POST").finally(() =>
          activeAnalyses.delete(id)
        )
      )
    }
    return activeAnalyses.get(id)
  }

  async function analyzeField() {
    const id = field.id
    $("analyzing").hidden = false
    $("workspace").setAttribute("aria-busy", "true")
    status("Analisando as células do campo…")
    try {
      const result = await requestAnalysis(id)
      if (field?.id !== id) return
      updateField(result)
      region = cell() ? area(cell()) : priorityRegions()[0].id
      render()
      status("Campo analisado.")
    } finally {
      $("analyzing").hidden = true
      $("workspace").removeAttribute("aria-busy")
    }
  }

  const needsAnalysis = (f) => !f.analysis?.ran && !f.analysis?.finished

  function renderAnalysisProgress() {
    const batch = slideAnalysis?.id === slide.id ? slideAnalysis : null
    const analyzed = slide.fields.filter((f) => f.analysis?.ran).length
    const total = slide.fields.length
    const bar = $("slide-inference-progress")
    bar.hidden = !batch?.running
    bar.max = total || 1
    bar.value = analyzed
    $("slide-analysis-progress").textContent = total
      ? (batch?.running ? "Analisando · " : "IA · ") + analyzed + "/" + total
        + " (" + Math.floor((100 * analyzed) / total) + "%)"
      : "Sem campos"
    $("slide-inference-message").textContent = batch?.running
      ? "Processando " + (batch.current || "campos da lâmina") + "…"
      : batch?.failed
        ? batch.failed + " campo(s) ficaram pendentes. Reabra a lâmina para tentar novamente."
        : ""
  }

  async function analyzeSlide() {
    if (!slide || !slide.fields.some(needsAnalysis) || slideAnalysis?.running && slideAnalysis.id === slide.id) return
    const batch = { id: slide.id, running: true, failed: 0, current: "" }
    const attempted = new Set()
    slideAnalysis = batch
    renderAnalysisProgress()
    try {
      while (slideAnalysis === batch && slide.id === batch.id) {
        const candidate = slide.fields.find((f) => needsAnalysis(f) && !attempted.has(f.id))
        if (!candidate) break
        attempted.add(candidate.id)
        batch.current = candidate.title
        renderAnalysisProgress()
        try {
          const result = await requestAnalysis(candidate.id)
          if (slideAnalysis !== batch || slide.id !== batch.id) return
          slide.fields = slide.fields.map((f) =>
            f.id === result.id && f.revision <= result.revision ? result : f
          )
          if (!$("workspace").hidden && field?.id === result.id &&
              !activeAnalyses.has(result.id) && !pending &&
              !analysis().ran && field.revision <= result.revision) {
            field = result
            region = cell() ? area(cell()) : priorityRegions()[0].id
            render()
          }
          if (!$("field-list").hidden) showFields()
          renderAnalysisProgress()
        } catch {
          batch.failed++
        }
      }
    } finally {
      batch.running = false
      if (slideAnalysis === batch) renderAnalysisProgress()
    }
  }

  async function openSlide(id, writeHistory = true) {
    slide = await api("slides/" + id)
    if (slideAnalysis?.id !== id) slideAnalysis = null
    fieldsPage = 0
    $("field-sort").value = "priority"
    $("library").hidden = true
    $("clear-ai").hidden = true
    $("breadcrumb").hidden = false
    $("review-actions").hidden = false
    $("slide-name").textContent = slide.title
    renderSlideStatus()
    if (writeHistory) navigate(slidePath(id))
    showFields()
    setTimeout(() => {
      if (slide?.id === id && $("library").hidden) void analyzeSlide()
    }, 0)
  }

  const viewport = { zoom: 1, x: null, y: null }
  const stage = $("stage")
  let pan
  let suppressPanClick = false
  let lastPointer
  stage.addEventListener("pointermove", (event) => {
    lastPointer = { clientX: event.clientX, clientY: event.clientY }
  })
  stage.addEventListener("pointerleave", () => {
    lastPointer = null
  })

  function resetViewport() {
    Object.assign(viewport, { zoom: 1, x: null, y: null })
  }

  function frameSize() {
    const stage = $("stage")
    const fitScale = Math.min(
      stage.clientWidth / field.width,
      stage.clientHeight / field.height
    )
    return {
      width: field.width * fitScale * viewport.zoom,
      height: field.height * fitScale * viewport.zoom,
    }
  }

  function fit() {
    if (!field) return
    const stage = $("stage")
    const { width, height } = frameSize()
    if (!width || !height) return
    function imageOffset(viewSize, imageSize, offset) {
      if (offset === null) return (viewSize - imageSize) / 2
      // Leave room around the image while keeping a strip reachable for panning.
      const visible = Math.min(32, viewSize / 2, imageSize / 2)
      return Math.max(visible - imageSize, Math.min(viewSize - visible, offset))
    }
    stage.classList.toggle("miniature", Math.min(width, height) < 48)
    const x = imageOffset(stage.clientWidth, width, viewport.x)
    const y = imageOffset(stage.clientHeight, height, viewport.y)
    if (viewport.x !== null) viewport.x = x
    if (viewport.y !== null) viewport.y = y
    Object.assign($("frame").style, {
      width: width + "px",
      height: height + "px",
      left: x + "px",
      top: y + "px",
    })
  }

  stage.addEventListener(
    "wheel",
    (event) => {
      const wheelDelta = event.deltaY || (event.altKey ? event.deltaX : 0)
      if (!field || !wheelDelta) return
      event.preventDefault()
      if (
        dragging ||
        pan?.active ||
        $("overlay").querySelector(
          ".point-drag-preview:not(.point-placement-preview)"
        )
      )
        return
      const frame = $("frame").getBoundingClientRect()
      if (!frame.width || !frame.height) return
      const stage = $("stage")
      const bounds = stage.getBoundingClientRect()
      const delta =
        wheelDelta *
        (event.deltaMode === 1
          ? 16
          : event.deltaMode === 2
            ? stage.clientHeight
            : 1)
      const fittedSide = Math.max(frame.width, frame.height) / viewport.zoom
      // Keep the frame renderable even after repeated wheel events.
      const zoom = Math.max(
        1 / fittedSide,
        Math.min(1e6 / fittedSide, viewport.zoom * Math.exp(-delta * 0.002))
      )
      if (zoom === viewport.zoom) return
      const x = event.clientX - bounds.left - stage.clientLeft
      const y = event.clientY - bounds.top - stage.clientTop
      const sourceX = Math.max(
        0,
        Math.min(1, (event.clientX - frame.left) / frame.width)
      )
      const sourceY = Math.max(
        0,
        Math.min(1, (event.clientY - frame.top) / frame.height)
      )
      viewport.zoom = zoom
      const { width, height } = frameSize()
      viewport.x = x - sourceX * width
      viewport.y = y - sourceY * height
      fit()
    },
    { passive: false }
  )

  stage.addEventListener("pointerdown", (event) => {
    if (
      !field ||
      mode ||
      pending ||
      event.button !== 0 ||
      event.target.closest(".point,.corner-handle")
    )
      return
    pan = {
      id: event.pointerId,
      pointerX: event.clientX,
      pointerY: event.clientY,
      x: parseFloat($("frame").style.left),
      y: parseFloat($("frame").style.top),
      active: false,
    }
  })
  stage.addEventListener("pointermove", (event) => {
    if (pan?.id !== event.pointerId || !event.buttons) return
    const dx = event.clientX - pan.pointerX,
      dy = event.clientY - pan.pointerY
    if (!pan.active && Math.hypot(dx, dy) < 4) return
    if (!pan.active) {
      stage.setPointerCapture(event.pointerId)
      stage.classList.add("panning")
      pan.active = true
    }
    viewport.x = pan.x + dx
    viewport.y = pan.y + dy
    fit()
  })
  function stopPan(event) {
    if (pan?.id !== event.pointerId) return
    suppressPanClick = event.type === "pointerup" && pan.active
    if (suppressPanClick)
      setTimeout(() => {
        suppressPanClick = false
      }, 0)
    pan = null
    stage.classList.remove("panning")
  }
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
    stage.addEventListener(type, stopPan)
  stage.addEventListener(
    "click",
    (event) => {
      if (!suppressPanClick) return
      event.preventDefault()
      event.stopPropagation()
    },
    true
  )

  $("stage").addEventListener("dblclick", (event) => {
    if (!field || mode || event.target.closest(".point,.corner-handle")) return
    event.preventDefault()
    resetViewport()
    fit()
  })

  function locate(node, x, y, w, h) {
    Object.assign(node.style, { left: 100 * x + "%", top: 100 * y + "%" })
    if (w !== undefined)
      Object.assign(node.style, { width: 100 * w + "%", height: 100 * h + "%" })
  }
  function marker(cls) {
    const n = document.createElement("div")
    n.className = cls
    $("overlay").append(n)
    return n
  }
  function coords(event) {
    const r = $("frame").getBoundingClientRect()
    return [
      Math.max(
        0,
        Math.min(
          field.width - 1,
          Math.round(((event.clientX - r.left) * field.width) / r.width)
        )
      ),
      Math.max(
        0,
        Math.min(
          field.height - 1,
          Math.round(((event.clientY - r.top) * field.height) / r.height)
        )
      ),
    ]
  }
  function draw() {
    const overlay = $("overlay")
    overlay.replaceChildren()
    overlay.classList.toggle("action", mode === "add" || mode === "move")
    if (!field) return
    const d = dragging?.cuts || cuts()
    for (const axis of ["x", "y"]) {
      for (const value of d[axis]) {
        const line = marker("boundary " + axis)
        if (axis === "x") {
          locate(line, value, 0)
          line.style.height = "100%"
        } else {
          locate(line, 0, value)
          line.style.width = "100%"
        }
      }
    }
    if (region >= 0) {
      const x = [0, ...d.x, 1],
        y = [0, ...d.y, 1]
      const col = region % 3,
        row = Math.floor(region / 3)
      locate(
        marker("region-area"),
        x[col],
        y[row],
        x[col + 1] - x[col],
        y[row + 1] - y[row]
      )
      if (!mode && !analysis().finished) {
        for (const i of [col, col + 1])
          for (const j of [row, row + 1]) {
            const edges = {}
            if (i > 0 && i < 3) edges.x = i - 1
            if (j > 0 && j < 3) edges.y = j - 1
            if (!Object.keys(edges).length) continue
            const handle = marker(
              "corner-handle " +
                (edges.x === undefined
                  ? "vertical"
                  : edges.y === undefined
                    ? "horizontal"
                    : i - col === j - row
                      ? "diagonal"
                      : "diagonal-reverse")
            )
            locate(handle, x[i], y[j])
            handle.onpointerdown = (event) => {
              if (event.button !== 0) return
              event.preventDefault()
              dragging = {
                edges,
                cuts: structuredClone(cuts()),
                origin: coords(event),
                changed: false,
              }
              overlay.setPointerCapture(event.pointerId)
            }
          }
      }
    }
    for (const c of points()) {
      const active = c.id === selected,
        elevated = isFlagged(c)
      const dot = document.createElement("button")
      dot.className =
        "point" + (elevated ? " high" : "") + (c.label ? " reviewed" : "")
      dot.type = "button"
      dot.setAttribute(
        "aria-label",
        "Célula " + c.id + (elevated ? ", escore acima de 50%" : "")
      )
      dot.setAttribute("aria-pressed", String(active))
      dot.title =
        (c.label || "Sem classe") +
        (c.abnormal != null ? " · " + abnormalScore(c.abnormal) : " · manual")
      locate(dot, c.center[0] / field.width, c.center[1] / field.height)
      if (region >= 0 && area(c) !== region && !active)
        dot.style.opacity = ".32"
      if (mode) dot.style.pointerEvents = "none"
      installPointInteraction(dot, () => c)
      overlay.append(dot)
      if (active) {
        const [cx, cy] = c.center
        const box =
          $("box").value === "model" && c.box
            ? c.box
            : [cx - 72, cy - 72, cx + 72, cy + 72]
        locate(
          marker("guide"),
          box[0] / field.width,
          box[1] / field.height,
          (box[2] - box[0]) / field.width,
          (box[3] - box[1]) / field.height
        )
      }
    }
  }
  function installPointInteraction(dot, getPoint, fromSidebar = false) {
    let gesture
    let moved = false
    let preview
    function previewAt(center) {
      if (!preview?.isConnected) preview = marker("point-drag-preview")
      locate(preview, center[0] / field.width, center[1] / field.height)
    }
    function clearPreview() {
      preview?.remove()
      preview = null
    }
    dot.onpointerdown = (event) => {
      moved = false
      if (event.button !== 0 || pending || !getPoint() || analysis().finished)
        return
      gesture = { x: event.clientX, y: event.clientY, id: event.pointerId }
      dot.setPointerCapture(event.pointerId)
      previewAt(getPoint().center)
    }
    dot.onpointermove = (event) => {
      if (gesture?.id !== event.pointerId) return
      moved ||=
        Math.hypot(event.clientX - gesture.x, event.clientY - gesture.y) >= 4
      if (!moved) return
      previewAt(coords(event))
    }
    dot.onpointerup = (event) => {
      if (gesture?.id !== event.pointerId) return
      gesture = null
      if (!moved) clearPreview()
      if (moved) {
        const bounds = $("frame").getBoundingClientRect()
        if (
          fromSidebar &&
          (event.clientX < bounds.left ||
            event.clientX >= bounds.right ||
            event.clientY < bounds.top ||
            event.clientY >= bounds.bottom)
        ) {
          clearPreview()
          draw()
          status("Solte o ponto dentro do campo.")
          return
        }
        const center = coords(event)
        const point = getPoint()
        if (!point) return
        run(async () => {
          try {
            await savePoint(point, { center })
          } finally {
            render()
          }
        })
      }
    }
    dot.onpointercancel = () => {
      gesture = null
      clearPreview()
      draw()
    }
    dot.onclick = (event) => {
      event.stopPropagation()
      if (moved) return
      if (fromSidebar) {
        setMode(
          "move",
          "Clique na nova posição no campo ou arraste a partir do botão."
        )
        return
      }
      const point = getPoint()
      selected = point.id
      region = area(point)
      render()
      $("classes").querySelector("button").focus({ preventScroll: true })
      status("Selecione a classe para salvar.")
    }
  }

  installPointInteraction($("move-point"), cell, true)

  $("overlay").onpointermove = (event) => {
    if (!dragging) {
      if (mode === "add" || mode === "move") {
        const [x, y] = coords(event)
        const preview =
          $("overlay").querySelector(".point-placement-preview") ||
          marker("point-drag-preview point-placement-preview")
        locate(preview, x / field.width, y / field.height)
      }
      return
    }
    const { edges, cuts: divisions, origin } = dragging
    const position = coords(event)
    if (
      Math.hypot(position[0] - origin[0], position[1] - origin[1]) < 2 &&
      !dragging.changed
    )
      return
    dragging.changed = true
    const original = cuts()
    for (const [axis, index] of Object.entries(edges)) {
      const coordinate = axis === "x" ? 0 : 1
      const size = axis === "x" ? field.width : field.height
      const values = divisions[axis]
      const next =
        original[axis][index] +
        (position[coordinate] - origin[coordinate]) / size
      values[index] = Math.max(
        (index ? values[0] : 0) + 0.041,
        Math.min((index ? 1 : values[1]) - 0.041, next)
      )
    }
    draw()
  }
  $("overlay").onpointercancel = () => {
    dragging = null
    draw()
  }
  $("overlay").onpointerup = () => {
    if (!dragging) return
    const { cuts: divisions, changed } = dragging
    dragging = null
    suppressRegionClick = true
    setTimeout(() => {
      suppressRegionClick = false
    }, 0)
    if (!changed) return
    run(async () => {
      try {
        updateField(
          await api("fields/" + field.id + "/divisions", "PUT", {
            ...divisions,
            revision: field.revision,
          })
        )
        status("Limites salvos. As regiões alteradas voltaram para pendente.")
      } finally {
        render()
      }
    })
  }
  $("overlay").onpointerleave = () =>
    $("overlay").querySelector(".point-placement-preview")?.remove()
  $("overlay").onclick = (e) => {
    if (suppressRegionClick || e.target.closest(".corner-handle")) return
    const center = coords(e)
    if (!mode) {
      region = area({ center })
      selected = null
      render()
      return
    }
    if (mode === "move" && cell()) {
      const point = cell()
      run(() => savePoint(point, { center }))
      return
    }
    if (mode !== "add") return
    addManualPoint(center)
  }
  function inspect() {
    const c = cell()
    $("inspect").hidden = !c
    $("hint").hidden = !!c
    $("cell-title").textContent = c
      ? c.source === "manual"
        ? "Célula manual"
        : "Célula " + c.id
      : "Inspeção celular"
    if (!c) return
    $("box").options[1].disabled = !c.box
    if (!c.box) $("box").value = "fixed"
    const ctx = $("crop").getContext("2d")
    ctx.fillStyle = "white"
    ctx.fillRect(0, 0, 224, 224)
    // Preserve the classifier input and its score after the annotation moves.
    const [x, y] = c.original || c.center
    const round = (n) =>
      n % 1 === 0.5 ? 2 * Math.round((n - 0.5) / 2) : Math.round(n)
    if ($("image").complete && $("image").naturalWidth)
      ctx.drawImage($("image"), 112 - round(x), 112 - round(y))
    $("score").textContent =
      c.abnormal != null ? "IA · " + abnormalScore(c.abnormal) : "Ponto manual"
    for (const btn of $("classes").children)
      btn.setAttribute("aria-pressed", String(btn.textContent === c.label))
  }
  function render() {
    $("active-field-name").textContent = field?.title || ""
    const locked = Boolean(analysis().finished)
    $("field-locked").hidden = !locked
    $("add").textContent = mode === "add" ? "Cancelar ponto" : "＋ Ponto"
    $("add").title = locked
      ? "Reabra o campo para adicionar um ponto"
      : "Adicionar ponto manual (N)"
    $("analyze").hidden = !field || !!analysis().ran || locked
    const all = points(),
      areas = priorityRegions()
    renderRegions(areas)
    $("finish").textContent = analysis().finished
      ? "Reabrir campo"
      : "Finalizar campo"
    $("next-open").hidden = !analysis().finished || !nextOpenField()
    const noteLabel =
      region < 0 ? "Nota do campo" : "Nota da região " + (region + 1)
    $("context-note").setAttribute("aria-label", noteLabel)
    $("context-note").title = noteLabel
    $("summary").textContent = field
      ? (region >= 0
          ? "Região " +
            (region + 1) +
            " · " +
            strongest(all.filter((c) => area(c) === region)) +
            " | "
          : "") +
        "Campo · " +
        strongest(all)
      : ""
    for (const [id, name] of [["add", "add"]])
      $(id).setAttribute("aria-pressed", String(mode === name))
    $("context-note").disabled = !field
    $("add").disabled = !field || locked
    $("move-point").disabled = locked
    for (const button of $("classes").children) button.disabled = locked
    $("move-point").setAttribute("aria-pressed", String(mode === "move"))
    $("field-evidence").textContent = field?.analysis?.ran
      ? flaggedSummary(all) + " no campo"
      : ""
    $("frame").hidden = !field
    fit()
    inspect()
    draw()
    renderSideNotes()
  }
  function addManualPoint(center) {
    if (!field || analysis().finished) return
    const point = { id: "manual-" + crypto.randomUUID(), center }
    return run(() => savePoint(point, { center }))
  }

  function setMode(next, hint) {
    if (!field || analysis().finished) return
    mode = mode === next ? "" : next
    render()
    status(mode ? hint : "")
  }
  $("add").onclick = () =>
    setMode("add", "Clique no campo para adicionar uma célula.")
  $("box").onchange = draw
  function selectRegion(id) {
    region = id
    selected = null
    mode = ""
    render()
  }

  function nextPendingRegion(areas, seen) {
    const current = areas.findIndex((area) => area.id === region)
    const queue = [
      ...areas.slice(current + 1),
      ...areas.slice(0, Math.max(current, 0)),
    ]
    return queue.find((item) => !seen.has(item.id))
  }

  function renderRegions(areas) {
    const seen = new Set(analysis().seen_regions || [])
    stationUi.regions(
      $("region-list"),
      areas.map(({ id, score }) => ({
        id,
        seen: seen.has(id),
        score: score < 0 ? "Sem detecções" : "Pico celular " + pct(score),
      })),
      region,
      selectRegion,
      toggleRegionSeen,
      Boolean(analysis().finished)
    )
    const index = areas.findIndex((item) => item.id === region)
    $("region-position").textContent =
      index < 0 ? "Campo inteiro" : "Região " + (region + 1)
    $("prev").disabled = index <= 0
    $("next").disabled = index >= areas.length - 1
    $("regions-progress-label").textContent =
      seen.size + " de " + areas.length + " vistas"
    $("regions-progress").value = seen.size
    $("whole-field").setAttribute("aria-pressed", String(region < 0))
    $("suggest-finish").hidden =
      !analysis().ran || seen.size !== areas.length || !!analysis().finished
  }

  $("whole-field").onclick = () => selectRegion(-1)
  function toggleRegionSeen(id) {
    return run(async () => {
      const seen = !(analysis().seen_regions || []).includes(id)
      await saveProgress({ region: id, seen })
      if (seen) {
        region = id
        const next = nextPendingRegion(
          priorityRegions(),
          new Set(analysis().seen_regions || [])
        )
        selectRegion(next?.id ?? id)
      }
      status(
        seen ? "Região marcada como vista." : "Região voltou para pendente."
      )
    })
  }
  $("finish-from-regions").onclick = () => $("finish").click()
  function stepRegion(offset) {
    const areas = priorityRegions()
    const index = areas.findIndex((item) => item.id === region)
    const next = areas[index + offset]
    if (next) selectRegion(next.id)
  }
  $("prev").onclick = () => stepRegion(-1)
  $("next").onclick = () => stepRegion(1)
  $("analyze").onclick = () => run(analyzeField)
  function nextOpenField() {
    const fields = ranking()
    const i = fields.indexOf(field)
    return [...fields.slice(i + 1), ...fields.slice(0, i)].find(
      (f) => !f.analysis?.finished
    )
  }
  async function saveProgress(changes) {
    updateField(
      await api("fields/" + field.id + "/review-progress", "PATCH", {
        ...changes,
        revision: field.revision,
      })
    )
    render()
  }
  $("finish").onclick = () =>
    run(async () => {
      const finished = !analysis().finished
      mode = ""
      await saveProgress({ finished })
      status(
        finished
          ? nextOpenField()
            ? "Campo finalizado. Continue no próximo campo em aberto."
            : "Todos os campos foram finalizados."
          : "Campo reaberto."
      )
    })
  $("next-open").onclick = () => openField(nextOpenField())
  for (const label of labels) {
    const b = document.createElement("button")
    b.textContent = label
    b.onclick = () => run(() => savePoint(cell(), { label }))
    $("classes").append(b)
  }
  let noteRegion = null
  function editNote(regionIndex) {
    noteRegion = regionIndex
    const title =
      noteRegion === null
        ? "Observação da célula"
        : noteRegion < 0
          ? "Observação do campo"
          : "Observação da região " + (noteRegion + 1)
    $("note-title").textContent = title
    $("note-error").textContent = ""
    $("text").value =
      (noteRegion === null
        ? cell().note
        : noteRegion < 0
          ? field.review?.notes
          : analysis().region_notes?.[noteRegion]) || ""
    $("text").readOnly = Boolean(analysis().finished)
    $("save-note").hidden = Boolean(analysis().finished)
    $("notes").showModal()
    $("text").focus()
  }
  function renderSideNotes() {
    const entries = [
      ["Campo", field?.review?.notes, -1],
      [
        "Região " + (region + 1),
        region >= 0 && analysis().region_notes?.[region],
        region,
      ],
      ["Célula", cell()?.note, null],
    ].filter(([, note]) => note)
    const panel = $("side-notes")
    panel.replaceChildren()
    panel.hidden = !entries.length
    for (const [title, note, target] of entries) {
      const preview = document.createElement("button")
      preview.type = "button"
      preview.className = "note-preview"
      const label = document.createElement("strong")
      label.textContent = "Nota · " + title
      const text = document.createElement("span")
      text.textContent = note
      preview.append(label, text)
      preview.onclick = () => editNote(target)
      panel.append(preview)
    }
  }
  $("note").onclick = () => editNote(null)
  $("context-note").onclick = () => editNote(region)
  $("save-note").onclick = () =>
    run(
      async () => {
        const note = $("text").value
        if (noteRegion === null) await savePoint(cell(), { note })
        else if (noteRegion < 0) await saveProgress({ field_note: note })
        else await saveProgress({ region: noteRegion, note })
        $("notes").close()
        status("Observação salva.")
      },
      (message) => ($("note-error").textContent = message)
    )
  for (const b of document.querySelectorAll("[data-close]"))
    b.onclick = () => b.closest("dialog").close()
  $("filter").replaceChildren(
    opt("", "Todas as classes"),
    ...labels.map((l) => opt(l, l))
  )
  function records() {
    $("slide-summary").textContent =
      "Maior achado registrado · " +
      strongest(slide.fields.flatMap((f) => points(f)))
    const entries = slide.fields.flatMap((f) =>
      points(f)
        .filter(
          (c) =>
            (c.label || c.note || c.source === "manual") &&
            (!$("filter").value || c.label === $("filter").value)
        )
        .map((c) => ({ f, c }))
    )
    entries.sort(
      (a, b) => labels.indexOf(b.c.label) - labels.indexOf(a.c.label)
    )
    const size = Math.max(
      1,
      Math.min(6, Math.floor((window.innerHeight - 205) / 48))
    )
    const pages = Math.max(1, Math.ceil(entries.length / size))
    page = Math.min(page, pages - 1)
    $("records").replaceChildren()
    if (!entries.length)
      $("records").textContent = "Nenhum achado para este filtro."
    for (const { f, c } of entries.slice(page * size, (page + 1) * size)) {
      const b = document.createElement("button")
      b.textContent =
        (c.label || "Sem classe") +
        " · " +
        f.title +
        " · Região " +
        (area(c, f) + 1) +
        (c.note ? " · " + c.note : "")
      b.title = c.note || ""
      b.onclick = () => {
        $("collection").close()
        openField(f, { cell: c.id, region: area(c, f) })
      }
      $("records").append(b)
    }
    $("page").textContent =
      page + 1 + " / " + pages + " · " + entries.length + " achados"
    $("back").disabled = !page
    $("forward").disabled = page === pages - 1
  }
  $("archive").onclick = () => {
    if (!slide) return
    page = 0
    records()
    $("collection").showModal()
  }
  $("filter").onchange = () => {
    page = 0
    records()
  }
  $("back").onclick = () => {
    page--
    records()
  }
  $("forward").onclick = () => {
    page++
    records()
  }
  document.addEventListener("keydown", (event) => {
    if (
      event.target.closest?.("input, textarea, select, [contenteditable]") ||
      document.querySelector("dialog[open]")
    )
      return
    if ($("workspace").hidden || !field) return
    if (event.key === "Escape" && !dragging) {
      mode = ""
      render()
      return
    }
    if (
      event.key.toLowerCase() !== "n" ||
      event.repeat ||
      event.altKey ||
      event.ctrlKey ||
      event.metaKey ||
      pending ||
      dragging ||
      pan?.active ||
      analysis().finished
    )
      return
    event.preventDefault()
    const hovered =
      lastPointer &&
      document.elementFromPoint(lastPointer.clientX, lastPointer.clientY)
    if (hovered && $("frame").contains(hovered)) {
      addManualPoint(coords(lastPointer))
    } else if (mode !== "add") {
      setMode("add", "Clique no campo para adicionar uma célula.")
    }
  })
  $("image").onload = () => {
    fit()
    inspect()
  }
  new ResizeObserver(fit).observe($("stage"))
  let libraryPage = 0
  let librarySlides = []

  $("clear-ai").onclick = () => {
    $("clear-ai-error").textContent = ""
    $("clear-ai-dialog").showModal()
    $("cancel-clear-ai").focus()
  }
  $("clear-ai-dialog").oncancel = (event) => {
    if ($("confirm-clear-ai").disabled) event.preventDefault()
  }

  $("confirm-clear-ai").onclick = () =>
    run(
      async () => {
        const button = $("confirm-clear-ai")
        const cancel = $("cancel-clear-ai")
        button.disabled = true
        cancel.disabled = true
        $("clear-ai-error").textContent = ""
        try {
          slideAnalysis = null
          await Promise.allSettled(activeAnalyses.values())
          const { cleared } = await api("analyses", "DELETE")
          $("clear-ai-dialog").close()
          await showLibrary()
          $("library-status").textContent = cleared === 0
            ? "Nenhuma análise da IA para limpar."
            : cleared === 1 ? "Análise da IA removida de 1 campo."
            : `Análises da IA removidas de ${cleared} campos.`
        } finally {
          button.disabled = false
          cancel.disabled = false
        }
      },
      (message) => {
        const target = $("clear-ai-dialog").open ? "clear-ai-error" : "library-status"
        $(target).textContent = message
      }
    )

  let deletion

  function confirmDeletion(item, kind) {
    const isSlide = kind === "lâmina"
    const slideId = isSlide ? item.id : slide.id
    deletion = {
      item,
      isSlide,
      path:
        "slides/" +
        encodeURIComponent(slideId) +
        (isSlide ? "" : "/fields/" + encodeURIComponent(item.id)),
    }
    $("delete-slide-title").textContent = "Excluir " + kind
    $("confirm-delete").textContent = "Excluir " + kind
    $("delete-slide-error").textContent = ""
    $("delete-slide-description").textContent =
      "Excluir “" +
      item.title +
      "”? " +
      (isSlide
        ? "Os campos e as anotações desta lâmina serão removidos."
        : "A imagem e as anotações deste campo serão removidas da lâmina.")
    $("delete-slide").showModal()
    $("cancel-delete").focus()
  }

  $("confirm-delete").onclick = () =>
    run(
      async () => {
        const button = $("confirm-delete")
        button.disabled = true
        const { item, isSlide, path } = deletion
        try {
          await api(path, "DELETE")
          $("delete-slide").close()
          if (isSlide) {
            librarySlides = librarySlides.filter(
              (entry) => entry.id !== item.id
            )
            paintLibrary()
            $("library-status").textContent = "Lâmina excluída."
            $("new-slide").focus()
          } else {
            slide.fields = slide.fields.filter((entry) => entry.id !== item.id)
            renderSlideStatus()
            showFields()
            $("field-list-status").textContent = "Campo excluído."
            $("review-notes").focus()
          }
        } finally {
          button.disabled = false
        }
      },
      (message) => ($("delete-slide-error").textContent = message)
    )

  function paintLibrary() {
    const columns = innerWidth < 620 ? 1 : innerWidth < 920 ? 2 : 3
    const pageSize = columns * (innerHeight < 540 ? 1 : 2)
    const total = Math.max(1, Math.ceil(librarySlides.length / pageSize))
    libraryPage = Math.min(libraryPage, total - 1)
    stationUi.library(
      $("library-grid"),
      librarySlides.slice(libraryPage * pageSize, (libraryPage + 1) * pageSize),
      (id) =>
        run(
          () => openSlide(id),
          (message) => ($("library-status").textContent = message)
        ),
      (item) => confirmDeletion(item, "lâmina")
    )
    $("library-pages").hidden = total === 1
    $("library-prev").disabled = libraryPage === 0
    $("library-next").disabled = libraryPage + 1 === total
    $("library-count").textContent = libraryPage + 1 + " de " + total
    $("library-status").textContent = librarySlides.length
      ? ""
      : "A biblioteca ainda está vazia."
  }

  async function showLibrary() {
    slideAnalysis = null
    $("library").hidden = false
    $("clear-ai").hidden = false
    $("workspace").hidden = true
    $("field-list").hidden = true
    $("breadcrumb").hidden = true
    $("review-actions").hidden = true
    librarySlides = await api("slides")
    paintLibrary()
  }

  function loadLibrary() {
    return run(
      async () => {
        await showLibrary()
        navigate("/")
      },
      (message) => ($("library-status").textContent = message)
    )
  }
  $("home").onclick = (event) => {
    event.preventDefault()
    loadLibrary()
  }
  $("show-library").onclick = loadLibrary
  $("library-prev").onclick = () => {
    libraryPage--
    paintLibrary()
  }
  $("library-next").onclick = () => {
    libraryPage++
    paintLibrary()
  }
  window.addEventListener("resize", () => {
    if (!$("library").hidden) paintLibrary()
  })
  $("new-slide").onclick = () => {
    $("create-form").reset()
    $("create-error").textContent = ""
    $("create-slide").showModal()
    $("new-title").focus()
  }
  $("create-form").onsubmit = (event) => {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    if (!$("new-images").files.length) data.delete("images")
    $("create-error").textContent = ""
    run(
      async () => {
        const submit = form.querySelector('[type="submit"]')
        submit.disabled = true
        try {
          const { id } = await api("slides", "POST", data)
          $("create-slide").close()
          await openSlide(id)
        } finally {
          submit.disabled = false
        }
      },
      (message) => {
        const target = $("create-slide").open
          ? "create-error"
          : "library-status"
        $(target).textContent = message
      }
    )
  }
  $("add-fields").onclick = () => $("more-files").click()
  $("more-files").onchange = (event) => {
    const input = event.currentTarget
    const data = new FormData()
    for (const file of input.files) data.append("images", file)
    input.value = ""
    if (!data.has("images")) return
    run(
      async () => {
        const { ids } = await api(
          "slides/" + slide.id + "/fields",
          "POST",
          data
        )
        slide = await api("slides/" + slide.id)
        navigate(slidePath(slide.id))
        showFields()
        void analyzeSlide()
        $("field-list-status").textContent =
          ids.length +
          (ids.length === 1 ? " campo adicionado." : " campos adicionados.")
      },
      (message) => {
        if ($("field-list").hidden) status(message)
        else $("field-list-status").textContent = message
      }
    )
  }
  let fieldsPage = 0
  let observationsPage = 0

  function showFields() {
    $("workspace").hidden = true
    $("field-list").hidden = false
    $("field-list-title").textContent = slide.title
    const finished = slide.fields.filter((f) => f.analysis?.finished).length
    const total = slide.fields.length
    const highest = strongest(slide.fields.flatMap((f) => points(f)))
    const manuallyFinished = Boolean(slide.review.finished)
    $("field-list-summary").textContent = "Maior achado: " + highest
    renderAnalysisProgress()
    $("slide-review-progress").textContent =
      "Revisão · " + finished + "/" + total + " campos finalizados"
    $("slide-manual-status").textContent = manuallyFinished
      ? "Lâmina finalizada"
      : "Lâmina em aberto"
    $("slide-manual-status").dataset.finished = String(manuallyFinished)
    $("finish-slide").textContent = manuallyFinished
      ? "Reabrir lâmina"
      : "Finalizar lâmina"
    $("field-list-status").textContent = total
      ? ""
      : "Adicione imagens para começar."
    const size = Math.max(1, Math.min(8, Math.floor((innerHeight - 270) / 68)))
    const pages = Math.max(1, Math.ceil(total / size))
    fieldsPage = Math.min(fieldsPage, pages - 1)
    const rows = ranking()
      .slice(fieldsPage * size, (fieldsPage + 1) * size)
      .map((f) => ({
        id: f.id,
        title: f.title,
        score: f.analysis?.ran ? flaggedSummary(points(f)) : "A analisar",
        peak:
          maxScore(points(f)) < 0
            ? ""
            : "Pico celular " + pct(maxScore(points(f))),
        finished: Boolean(f.analysis?.finished),
        finding: strongest(points(f)),
      }))
    stationUi.fields(
      $("field-rows"),
      rows,
      (id) => openField(slide.fields.find((f) => f.id === id)),
      (item) => confirmDeletion(item, "campo")
    )
    $("field-pagination").hidden = pages === 1
    $("fields-page").textContent = fieldsPage + 1 + " de " + pages
    $("fields-back").disabled = fieldsPage === 0
    $("fields-forward").disabled = fieldsPage + 1 === pages
  }

  function renderObservations() {
    const records = ranking().flatMap((f) => [
      ...(f.review?.notes
        ? [
            {
              f,
              title: "Campo inteiro",
              note: f.review.notes,
              target: { region: -1 },
            },
          ]
        : []),
      ...Object.entries(f.analysis?.region_notes || {}).map(([id, note]) => ({
        f,
        title: "Região " + (Number(id) + 1),
        note,
        target: { region: Number(id) },
      })),
      ...points(f)
        .filter((c) => c.note)
        .map((c) => ({
          f,
          title: c.source === "manual" ? "Ponto manual" : "Célula " + c.id,
          note: c.note,
          target: { cell: c.id, region: area(c, f) },
        })),
    ])
    const pages = Math.max(1, records.length)
    observationsPage = Math.min(observationsPage, pages - 1)
    $("observation-entries").replaceChildren()
    const record = records[observationsPage]
    if (record) {
      const title = document.createElement("h3")
      title.textContent = record.f.title + " · " + record.title
      const note = document.createElement("p")
      note.className = "observation-text"
      note.textContent = record.note
      const open = document.createElement("button")
      open.textContent = "Ir para " + record.title.toLowerCase()
      open.onclick = () => {
        $("observations").close()
        openField(record.f, record.target)
      }
      $("observation-entries").append(title, note, open)
    } else
      $("observation-entries").textContent = "Nenhuma observação registrada."
    $("obs-page").textContent = records.length
      ? observationsPage + 1 + " de " + records.length
      : ""
    $("obs-back").disabled = observationsPage === 0
    $("obs-forward").disabled = observationsPage + 1 === pages
  }

  $("finish-slide").onclick = () =>
    run(
      async () => {
        const finished = !slide.review.finished
        slide = await api(
          "slides/" + encodeURIComponent(slide.id) + "/progress",
          "PATCH",
          {
            finished,
            revision: slide.revision,
          }
        )
        showFields()
        $("field-list-status").textContent = finished
          ? "Lâmina finalizada."
          : "Lâmina reaberta."
      },
      (message) => ($("field-list-status").textContent = message)
    )

  $("show-fields").onclick = () => {
    navigate(slidePath(slide.id))
    showFields()
  }
  $("field-sort").onchange = () => {
    fieldsPage = 0
    showFields()
  }
  $("fields-back").onclick = () => {
    fieldsPage--
    showFields()
  }
  $("fields-forward").onclick = () => {
    fieldsPage++
    showFields()
  }
  $("review-notes").onclick = () => {
    observationsPage = 0
    renderObservations()
    $("observations").showModal()
  }
  $("obs-back").onclick = () => {
    observationsPage--
    renderObservations()
  }
  $("obs-forward").onclick = () => {
    observationsPage++
    renderObservations()
  }
  window.addEventListener("resize", () => {
    if (!$("field-list").hidden) showFields()
  })
  async function restoreLocation() {
    if (pending) {
      restorePending = true
      return
    }
    const parts = location.pathname.split("/").filter(Boolean)
    const target = history.state || {}
    for (const dialog of document.querySelectorAll("dialog[open]"))
      dialog.close()
    await run(
      async () => {
        try {
          if (!parts.length) {
            await showLibrary()
            return
          }
          if (
            parts[0] !== "laminas" ||
            ![2, 4].includes(parts.length) ||
            (parts.length === 4 && parts[2] !== "campos")
          )
            throw Error("Endereço inválido.")
          await openSlide(decodeURIComponent(parts[1]), false)
          if (parts.length === 4) {
            const fieldId = decodeURIComponent(parts[3])
            const requested = slide.fields.find((item) => item.id === fieldId)
            if (!requested) {
              history.replaceState({}, "", slidePath(slide.id))
              $("field-list-status").textContent =
                "Campo não encontrado nesta lâmina."
              return
            }
            openField(requested, target, false)
          }
        } catch (error) {
          await showLibrary()
          history.replaceState({}, "", "/")
          $("library-status").textContent = error.message
        }
      },
      (message) => ($("library-status").textContent = message)
    )
  }

  window.addEventListener("popstate", restoreLocation)
  restoreLocation()
}
