"use client"

import Link from "next/link"
import { Eraser, Move, NotebookPen } from "lucide-react"
import { useEffect, useRef } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { mountStation } from "@/lib/station-controller"

export function Station() {
  const mounted = useRef(false)
  useEffect(() => {
    if (mounted.current) return
    mounted.current = true
    mountStation()
  }, [])

  return (
    <>
      <header className="masthead">
        <Link className="brand" href="/" id="home">
          Cito<span>Foco</span>
        </Link>
        <nav id="breadcrumb" hidden aria-label="Localização">
          <Button id="show-library" type="button" variant="outline">
            Biblioteca
          </Button>
          <span aria-hidden="true">/</span>
          <Button id="show-fields" type="button" variant="outline">
            <strong id="slide-name"></strong>
          </Button>
        </nav>
        <Button id="clear-ai" type="button" variant="ghost" aria-haspopup="dialog">
          <Eraser data-icon="inline-start" aria-hidden="true" />
          Limpar análises da IA
        </Button>
        <div className="header-actions" id="review-actions" hidden>
          <span id="header-finding"></span>
          <Button id="add-fields" type="button" variant="outline">
            Adicionar campos
          </Button>
          <Button id="archive" type="button" variant="outline">
            Achados da lâmina
          </Button>
          <Input
            type="file"
            id="more-files"
            accept="image/png,image/jpeg,image/webp"
            multiple
            hidden
          />
        </div>
      </header>
      <section id="library" className="library">
        <div className="library-heading">
          <div>
            <h1>Biblioteca de lâminas</h1>
            <p>Selecione uma lâmina para revisar seus campos e achados.</p>
          </div>
          <Button
            id="new-slide"
            className="primary"
            data-variant="default"
            type="button"
          >
            ＋ Nova lâmina
          </Button>
        </div>
        <div id="library-grid"></div>
        <div id="library-pages" className="line" hidden>
          <Button id="library-prev" type="button" variant="outline">
            Anterior
          </Button>
          <span id="library-count"></span>
          <Button id="library-next" type="button" variant="outline">
            Próxima
          </Button>
        </div>
        <p id="library-status" role="status"></p>
      </section>
      <section id="field-list" className="library" hidden>
        <div className="library-heading">
          <div>
            <h1 id="field-list-title"></h1>
            <p id="field-list-summary"></p>
            <div className="slide-progress-metrics" aria-live="polite">
              <span id="slide-analysis-progress"></span>
              <span id="slide-review-progress"></span>
              <span id="slide-manual-status"></span>
            </div>
            <progress
              id="slide-inference-progress"
              className="mt-2 h-2 w-44 accent-primary"
              aria-label="Progresso da análise da lâmina"
              hidden
            />
            <p id="slide-inference-message" role="status"></p>
          </div>
          <div className="slide-tools">
            <label htmlFor="field-sort">Ordenar por</label>
            <select id="field-sort" defaultValue="priority">
              <option value="priority">Maior escore celular</option>
              <option value="flagged">Mais células sinalizadas</option>
            </select>
            <Button id="finish-slide" type="button" variant="outline">
              Finalizar lâmina
            </Button>
            <Button id="review-notes" type="button" variant="outline">
              Observações
            </Button>
          </div>
        </div>
        <div id="field-rows"></div>
        <div className="line" id="field-pagination">
          <Button id="fields-back" type="button" variant="outline">
            Anterior
          </Button>
          <span id="fields-page"></span>
          <Button id="fields-forward" type="button" variant="outline">
            Próxima
          </Button>
        </div>
        <p id="field-list-status" role="status"></p>
      </section>
      <main id="workspace" hidden>
        <aside className="region-sidebar" aria-labelledby="regions-heading">
          <div className="region-heading">
            <h2 id="regions-heading">Regiões</h2>
            <span id="regions-progress-label" aria-live="polite"></span>
          </div>
          <progress
            id="regions-progress"
            max={9}
            value={0}
            aria-label="Regiões vistas"
          />
          <Button id="whole-field" type="button" variant="ghost">
            Campo inteiro
          </Button>
          <nav id="region-list" aria-label="Regiões por prioridade"></nav>
          <div
            id="suggest-finish"
            className="region-complete"
            role="status"
            hidden
          >
            <p>Todas as regiões foram vistas.</p>
            <Button
              id="finish-from-regions"
              type="button"
              className="w-full"
              data-variant="default"
            >
              Finalizar campo
            </Button>
          </div>
        </aside>
        <section className="viewer">
          <nav className="review-toolbar" aria-label="Ferramentas de revisão">
            <strong id="active-field-name"></strong>
            <span id="field-locked" hidden>
              Somente leitura
            </span>
            <div className="tool-group">
              <Button
                id="prev"
                aria-label="Região anterior"
                type="button"
                variant="outline"
              >
                ←
              </Button>
              <span id="region-position" aria-live="polite"></span>
              <Button
                id="next"
                aria-label="Próxima região"
                type="button"
                variant="outline"
              >
                →
              </Button>
            </div>
            <div className="tool-group">
              <Button
                id="add"
                aria-keyshortcuts="N"
                type="button"
                variant="outline"
              >
                ＋ Ponto
              </Button>
              <Button
                id="context-note"
                type="button"
                aria-label="Nota do campo"
                title="Nota do campo"
                variant="outline"
              >
                <svg
                  aria-hidden="true"
                  width={17}
                  height={17}
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.8}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-9z" />
                  <path d="M13 3v7h7M8 14h8m-8 3h5" />
                </svg>
              </Button>
            </div>
            <div className="tool-group review-progress">
              <Button id="analyze" type="button" variant="outline">
                Analisar campo
              </Button>
              <Button id="finish" data-variant="default" type="button">
                Finalizar campo
              </Button>
              <Button
                id="next-open"
                className="primary"
                data-variant="default"
                hidden
                type="button"
              >
                Próximo em aberto →
              </Button>
            </div>
          </nav>
          <div
            id="stage"
            title="Use a roda para ampliar e arraste o fundo para deslocar. Clique duas vezes fora das marcações para restaurar."
          >
            <div id="analyzing" role="status" hidden>
              <i></i> Analisando campo…
            </div>
            <div id="frame">
              {/* eslint-disable-next-line @next/next/no-img-element -- The viewer needs the source pixel dimensions for annotations. */}
              <img id="image" alt="Campo citológico" draggable="false" />
              <div id="overlay"></div>
            </div>
          </div>
          <footer>
            <span className="legend">
              ● Escore de anormalidade acima de 50%
            </span>
            <span id="status" role="status"></span>
          </footer>
        </section>
        <aside>
          <h2 id="cell-title">Inspeção celular</h2>
          <p id="hint">Selecione uma célula no campo.</p>
          <section id="inspect" hidden>
            <canvas width={224} height={224} id="crop"></canvas>
            <div className="line">
              <span id="score"></span>
              <select id="box" aria-label="Enquadramento">
                <option value="fixed">Guia 144 px</option>
                <option value="model">Caixa YOLO</option>
              </select>
            </div>
            <section
              className="cell-classification"
              aria-labelledby="cell-class-heading"
            >
              <h3 id="cell-class-heading">Classe da célula</h3>
              <div id="classes"></div>
            </section>
            <section
              className="cell-actions"
              aria-labelledby="cell-actions-heading"
            >
              <h3 id="cell-actions-heading">Ações da célula</h3>
              <div className="cell-action-buttons">
                <Button id="note" type="button" variant="ghost">
                  <NotebookPen data-icon="inline-start" aria-hidden="true" />
                  Nota da célula
                </Button>
                <Button id="move-point" type="button" variant="ghost">
                  <Move data-icon="inline-start" aria-hidden="true" />
                  Mover ponto
                </Button>
              </div>
            </section>
          </section>
          <p id="field-evidence"></p>
          <div id="summary"></div>
          <section
            id="side-notes"
            aria-label="Notas da revisão"
            hidden
          ></section>
        </aside>
      </main>
      <dialog id="collection" aria-labelledby="collection-title">
        <div className="dialog-heading">
          <div>
            <span className="eyebrow">Revisão da lâmina</span>
            <h2 id="collection-title">Achados classificados</h2>
          </div>
          <Button
            className="dialog-close"
            data-close=""
            aria-label="Fechar"
            type="button"
            variant="outline"
          >
            ×
          </Button>
        </div>
        <p id="slide-summary"></p>
        <select id="filter" aria-label="Filtrar por classe"></select>
        <div id="records"></div>
        <div className="line">
          <Button id="back" type="button" variant="outline">
            ←
          </Button>
          <span id="page"></span>
          <Button id="forward" type="button" variant="outline">
            →
          </Button>
        </div>
      </dialog>
      <dialog id="notes" aria-labelledby="note-title">
        <div className="dialog-heading">
          <div>
            <span className="eyebrow">Caderno de revisão</span>
            <h2 id="note-title">Observação</h2>
          </div>
          <Button
            type="button"
            className="dialog-close"
            data-close=""
            aria-label="Fechar"
            variant="outline"
          >
            ×
          </Button>
        </div>
        <Textarea
          id="text"
          rows={4}
          maxLength={4000}
          aria-labelledby="note-title"
        ></Textarea>
        <p id="note-error" role="alert"></p>
        <div className="line">
          <Button data-close="" type="button" variant="outline">
            Cancelar
          </Button>
          <Button
            id="save-note"
            className="primary"
            data-variant="default"
            type="button"
          >
            Salvar nota
          </Button>
        </div>
      </dialog>
      <dialog id="observations" aria-labelledby="observations-title">
        <div className="dialog-heading">
          <div>
            <span className="eyebrow">Caderno de revisão</span>
            <h2 id="observations-title">Observações da lâmina</h2>
          </div>
          <Button
            className="dialog-close"
            data-close=""
            aria-label="Fechar"
            type="button"
            variant="outline"
          >
            ×
          </Button>
        </div>
        <div id="observation-entries"></div>
        <div className="line">
          <Button id="obs-back" type="button" variant="outline">
            Anterior
          </Button>
          <span id="obs-page"></span>
          <Button id="obs-forward" type="button" variant="outline">
            Próxima
          </Button>
        </div>
      </dialog>
      <dialog
        id="delete-slide"
        aria-labelledby="delete-slide-title"
        aria-describedby="delete-slide-description"
      >
        <div className="dialog-heading">
          <div>
            <span className="eyebrow">Biblioteca</span>
            <h2 id="delete-slide-title">Excluir lâmina</h2>
          </div>
        </div>
        <p id="delete-slide-description"></p>
        <p id="delete-slide-error" role="alert"></p>
        <div className="line">
          <Button
            id="cancel-delete"
            type="button"
            data-close=""
            variant="outline"
          >
            Cancelar
          </Button>
          <Button id="confirm-delete" type="button" variant="destructive">
            Excluir lâmina
          </Button>
        </div>
      </dialog>
      <dialog id="clear-ai-dialog" aria-labelledby="clear-ai-title" aria-describedby="clear-ai-description">
        <div className="clear-ai-heading">
          <span className="clear-ai-icon" aria-hidden="true"><Eraser /></span>
          <div>
            <h2 id="clear-ai-title">Limpar análises da IA?</h2>
            <p id="clear-ai-description">
              As detecções e os escores da IA serão removidos de toda a biblioteca. As imagens e as revisões manuais serão preservadas.
            </p>
          </div>
        </div>
        <p id="clear-ai-error" role="alert"></p>
        <div className="clear-ai-actions">
          <Button id="cancel-clear-ai" type="button" data-close="" variant="outline">
            Cancelar
          </Button>
          <Button id="confirm-clear-ai" type="button" variant="destructive">
            Limpar análises
          </Button>
        </div>
      </dialog>
      <dialog id="create-slide" aria-labelledby="create-title">
        <form id="create-form">
          <div className="dialog-heading">
            <div>
              <span className="eyebrow">Biblioteca</span>
              <h2 id="create-title">Nova lâmina</h2>
            </div>
            <Button
              type="button"
              className="dialog-close"
              data-close=""
              aria-label="Fechar"
              variant="outline"
            >
              ×
            </Button>
          </div>
          <label htmlFor="new-title">Identificador</label>
          <Input
            id="new-title"
            name="title"
            required
            maxLength={100}
            placeholder="Ex. Lâmina 014"
          />
          <label htmlFor="new-images">Fotos dos campos · opcional</label>
          <Input
            id="new-images"
            name="images"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            multiple
          />
          <p>Até 24 imagens por envio.</p>
          <div className="line">
            <Button type="button" data-close="" variant="outline">
              Cancelar
            </Button>
            <Button className="primary" data-variant="default" type="submit">
              Criar lâmina
            </Button>
          </div>
          <p id="create-error" role="alert"></p>
        </form>
      </dialog>
    </>
  )
}
