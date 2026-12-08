# Pipeline experimental

## Dados e unidades

A CRIC fornece campos e centros anotados para desenvolvimento. O artigo usa 80 campos retidos para avaliar o detector e 2.298 recortes retidos para avaliar o classificador. A RIVA v1 fornece 959 campos distribuídos em 111 grupos pelo prefixo do nome do arquivo, removendo o último sufixo numérico. A publicação da RIVA descreve amostras de 115 pacientes.

Na RIVA, uma anormalidade anotada torna o setor positivo em campos com uma leitura. Quando há quatro leituras, dois leitores precisam marcar anormalidade no mesmo setor. Um campo positivo tem pelo menos um setor positivo. A avaliação da primeira posição compara 96 grupos com pelo menos um campo positivo e a avaliação espacial compara os mesmos 519 campos positivos.

## Avaliação reproduzível a partir do cache

Comece pelos comandos do [README](../README.md#recalcular-as-métricas-do-artigo). O arquivo `artigo/dados/predicoes-riva-yolo11s-convnext.jsonl` tem uma linha por campo. O índice começa em 1 e segue os caminhos PNG do ZIP em ordem lexicográfica. Cada detecção contém coordenadas `[x, y]` em pixels, confiança do detector e escore da classe anormal. O arquivo `prioridade-campos.jsonl` contém a referência operacional com o detector original, usada na comparação entre versões.

Sorteio calcula a expectativa em permutações uniformes. A contagem usa o total de centros detectados. A cascata prioriza pelo maior escore da classe anormal. Os resultados incluem a posição média do primeiro positivo, acerto no primeiro item, cobertura acumulada e intervalos por reamostragem.

| Estratégia | Primeiro campo positivo | Primeiro setor positivo |
| --- | ---: | ---: |
| Sorteio | 1,97 | 3,15 |
| Contagem | 1,66 | 1,74 |
| Cascata | 1,43 | 1,54 |

Para regenerar as figuras analíticas em `artigo/figuras/`, mantendo os nomes publicados:

```sh
python -m scripts.ilustrar_revisao_pontual --scores artigo/dados/predicoes-riva-yolo11s-convnext.jsonl --size 224 --suffix detect-retreinado --out local/exemplo-riva.json
```

## Checkpoints

Os pesos usados no artigo são identificados abaixo. Solicite os arquivos aos autores para rodar os modelos. Com o cache acima, o cálculo das métricas de ordenação independe dos pesos.

| Arquivo em `local/weights/` | SHA-256 |
| --- | --- |
| `detector-retreinado.pt` | `7596e3212781d819093b9d6265118a55ef97dbd67193c44dd911aec2c20f1c71` |
| `classifier-1.pt` | `b694a4a842552168eec033dfb3b872c95dc7b8a9730ac1c2954d1412882a74d3` |

Para inferir novamente com os dois modelos e recalcular a avaliação:

```sh
python -m scripts.inferir_riva --device cuda:0 --out local/predicoes-riva.jsonl
python -m scripts.avaliar_fila_detectores_pontuais --control local/predicoes-riva.jsonl --out local/resultados-reinferidos.json
```

A inferência usa tamanho de entrada 832, confiança do detector de 0,4864398241, NMS com IoU 0,70 e até 300 detecções por campo. O recorte é centrado na caixa e tem preenchimento branco quando ultrapassa a imagem. Use `--device cpu` se necessário.

O cache publicado reproduz os números exatos do artigo. Uma nova execução local na RTX 3060 com os checkpoints acima retornou posições médias de 1,4375 para campos e 1,5453 para setores, frente a 1,4271 e 1,5414 a partir do cache. O acerto no primeiro campo permaneceu em 74 de 96 grupos. Veja o [resultado da reinferência](../artigo/dados/resultados-riva-reinferidos.json).

## Treinamento e avaliação na CRIC

O [manifesto de detecção](../artigo/dados/particao-cric-detector.json) contém os 400 campos da CRIC com o nome da imagem, a partição e os centros de referência. Extraia as imagens originais para `local/cric/images` e use uma GPU CUDA. O parâmetro `--init` permite reproduzir uma inicialização quando o arquivo correspondente estiver disponível.

```sh
python -m scripts.treinar_yolo_pontual --task detect --images local/cric/images --split artigo/dados/particao-cric-detector.json --workspace local/treino-detector --epochs 100
python -m scripts.avaliar_detector_pontual --images local/cric/images --split artigo/dados/particao-cric-detector.json --detect-control-dir local/treino-detector/model/weights --out local/metricas-cric.json
```

A receita gera caixas quadradas de 144 pixels em torno dos centros e seleciona o checkpoint pela AP pontual da validação. A escolha publicada foi a época 80. O teste de detecção usa pareamento único por distância. O classificador usa o checkpoint original do estudo de Carvalho et al., descrito na bibliografia. Consulte o artigo para os parâmetros experimentais e os limites de interpretação.
