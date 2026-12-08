# Artigo

- [PDF de entrega](output/pdf/citofoco-priorizacao-detect-retreinado.pdf)
- [Manuscrito em LaTeX](fila-revisao-detect-retreinado.tex)
- [Bibliografia](referencias.bib)
- [Protocolo para recalcular métricas e figuras](../docs/pipeline.md)

Para compilar com uma distribuição TeX que inclua português brasileiro, execute dentro de `artigo/`:

```sh
pdflatex -interaction=nonstopmode -halt-on-error fila-revisao-detect-retreinado.tex
bibtex fila-revisao-detect-retreinado
pdflatex -interaction=nonstopmode -halt-on-error fila-revisao-detect-retreinado.tex
pdflatex -interaction=nonstopmode -halt-on-error fila-revisao-detect-retreinado.tex
```
