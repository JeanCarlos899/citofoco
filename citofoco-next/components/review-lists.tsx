import { Check, ChevronRight, Trash2 } from "lucide-react"
import Image from "next/image"
import React from "react"
import { createRoot } from "react-dom/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"

const roots = new WeakMap<Element, ReturnType<typeof createRoot>>()

function render(container: Element, children: React.ReactNode) {
  let root = roots.get(container)
  if (!root) {
    root = createRoot(container)
    roots.set(container, root)
  }
  root.render(children)
}

type Slide = {
  id: string
  title: string
  source: string
  fields: number
  analyzed: number
  reviewed: number
  review: { finished?: boolean }
  preview_id?: string
}
type FieldRow = {
  id: string
  title: string
  score: string
  peak: string
  finished: boolean
  finding: string
}

type RegionRow = { id: number; score: string; seen: boolean }

function DeleteAction({
  title,
  action,
}: {
  title: string
  action: () => void
}) {
  return (
    <Button
      type="button"
      size="icon-sm"
      variant="ghost"
      className="delete-action"
      aria-label={"Excluir " + title}
      title={"Excluir " + title}
      onClick={action}
    >
      <Trash2 aria-hidden="true" />
    </Button>
  )
}

export const stationUi = {
  regions(
    container: Element,
    rows: RegionRow[],
    selected: number,
    open: (id: number) => void,
    toggle: (id: number) => void,
    locked: boolean
  ) {
    render(
      container,
      rows.map((row) => (
        <div
          key={row.id}
          className="region-entry"
          data-selected={row.id === selected}
        >
          <Button
            type="button"
            variant="ghost"
            className="region-item"
            aria-pressed={row.id === selected}
            onClick={() => open(row.id)}
          >
            <span className="region-item-label">
              <strong>Região {row.id + 1}</strong>
              <small>{row.score}</small>
            </span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="region-state"
            aria-label={
              (row.seen ? "Reabrir região " : "Marcar como vista a região ") +
              (row.id + 1)
            }
            aria-pressed={row.seen}
            disabled={locked}
            onClick={() => toggle(row.id)}
          >
            {row.seen && <Check data-icon="inline-start" />}
            {row.seen ? "Vista" : "Pendente"}
          </Button>
        </div>
      ))
    )
  },
  library(
    container: Element,
    slides: Slide[],
    open: (id: string) => void,
    remove: (slide: Slide) => void
  ) {
    render(
      container,
      slides.map((slide) => (
        <Card key={slide.id} className="cito-slide gap-0 overflow-hidden py-0">
          <Button
            variant="ghost"
            className="cito-card-action"
            onClick={() => open(slide.id)}
          >
            {slide.preview_id && (
              <Image
                src={"/api/fields/" + slide.preview_id + "/thumbnail"}
                alt=""
                width={96}
                height={108}
                unoptimized
              />
            )}
            <span className="cito-card-body">
              <Badge variant="outline">
                {slide.source === "RIVA" ? "Exemplo RIVA" : "Lâmina local"}
              </Badge>
              <strong>{slide.title}</strong>
              <span className="slide-card-progress">
                {slide.fields ? (
                  <>
                    <span>
                      {Math.floor((slide.analyzed * 100) / slide.fields)}%
                      analisados pela IA
                    </span>
                    <span>
                      {slide.reviewed}/{slide.fields} campos finalizados
                    </span>
                  </>
                ) : (
                  <span>Sem campos</span>
                )}
              </span>
              <Badge variant={slide.review.finished ? "secondary" : "outline"}>
                {slide.review.finished ? "Finalizada" : "Em aberto"}
              </Badge>
            </span>
            <ChevronRight aria-hidden="true" className="card-arrow" />
          </Button>
          <DeleteAction title={slide.title} action={() => remove(slide)} />
        </Card>
      ))
    )
  },
  fields(
    container: Element,
    rows: FieldRow[],
    open: (id: string) => void,
    remove: (field: FieldRow) => void
  ) {
    render(
      container,
      rows.map((row) => (
        <Card key={row.id} className="cito-field gap-0 py-0">
          <CardContent className="field-card-content p-0">
            <Button
              variant="ghost"
              className="field-row"
              onClick={() => open(row.id)}
            >
              <Image
                className="field-thumb"
                src={"/api/fields/" + row.id + "/thumbnail"}
                alt=""
                width={52}
                height={44}
                unoptimized
              />
              <strong>{row.title}</strong>
              <span className="score-value">
                {row.score}
                {row.peak && <small className="peak-label">{row.peak}</small>}
              </span>
              <Badge variant={row.finished ? "secondary" : "outline"}>
                {row.finished ? "Finalizado" : "Em aberto"}
              </Badge>
              <span className="muted">Maior achado · {row.finding}</span>
            </Button>
            {!row.finished && (
              <DeleteAction title={row.title} action={() => remove(row)} />
            )}
          </CardContent>
        </Card>
      ))
    )
  },
}
