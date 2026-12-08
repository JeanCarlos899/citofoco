# CitoFoco

O CitoFoco prioriza campos e setores de imagens de citologia cervical para revisão. O YOLO11s detecta centros celulares, o ConvNeXt-Tiny avalia recortes de 224 × 224 pixels e o maior escore celular define a prioridade de cada campo ou setor. A estação permite revisar os achados e registrar anotações.

Trabalho de Jean Carlos Rodrigues Sousa e Karielly de Carvalho, UFPI, Campus de Picos.

- [Artigo em PDF](artigo/output/pdf/citofoco-priorizacao-detect-retreinado.pdf)
- [Fonte LaTeX e instruções de compilação](artigo/README.md)
- [Apresentação em PDF](apresentacao/output/pdf/CitoFoco%20-%20apresentacao.pdf)
- [Pipeline e protocolo de reprodução](docs/pipeline.md)

## Recalcular as métricas do artigo

Com Python 3.12, crie um ambiente virtual e instale `requirements.txt`. Os comandos abaixo partem da raiz do repositório e usam as predições distribuídas. O download da RIVA é necessário para recuperar as anotações.

```sh
python -m pip install -r requirements.txt
python -m scripts.baixar_riva
python -m scripts.avaliar_fila_detectores_pontuais --control artigo/dados/predicoes-riva-yolo11s-convnext.jsonl --out local/resultados-riva.json
python -m unittest discover -s tests -v
```

O resultado da cascata é **1,43 campo** até o primeiro campo positivo e **1,54 setor** até o primeiro setor positivo, em média. Os resultados usam a RIVA como avaliação externa exploratória, com campos já selecionados para documentação.

## Abrir a aplicação

1. Obtenha os checkpoints com os autores e coloque-os em `local/weights/`, conforme a [identificação dos modelos](docs/pipeline.md#checkpoints).
2. Execute `python -m scripts.exemplos_riva` para preparar o acervo de demonstração.
3. Execute `docker compose up -d --build --wait` e abra [CitoFoco](http://127.0.0.1:3000). Para CUDA, use `docker compose -f compose.yaml -f compose.gpu.yaml up -d --build --wait` com o runtime NVIDIA configurado.

O Compose monta imagens e pesos para leitura e guarda revisões em `local/docker-state/`. A interface é publicada apenas no endereço local. Use a estação como protótipo de pesquisa.

## Organização

| Diretório | Conteúdo |
| --- | --- |
| `prioriza/` | Inferência, API e persistência da revisão |
| `citofoco-next/` | Interface de revisão em Next.js |
| `scripts/` | Dados, treinamento do detector, avaliação e figuras |
| `artigo/` | Manuscrito, bibliografia, figuras e predições para auditoria |
| `apresentacao/` | Slides em HTML e PDF |
| `tests/` | Testes de referência, ordenação e revisão |

As imagens usadas no artigo e na apresentação são creditadas nas respectivas figuras. Consulte as fontes e as licenças dos conjuntos [CRIC](https://doi.org/10.1038/s41597-021-00933-8) e [RIVA](https://zenodo.org/records/17288879). Os checkpoints, as bases completas e os bancos de revisão ficam fora do Git.
