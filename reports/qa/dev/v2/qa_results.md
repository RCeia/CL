# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_base | 75 | 32.0% | 38.9% | 100.0% | 0.0% | 94.2% | 1.0 | 4.51 |
| S3_enriched | 75 | 73.3% | 70.2% | 100.0% | 0.0% | 100.0% | 1.0 | 8.16 |

## Perguntas de template (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_base | 45 | 93.3% | 93.9% | 100.0% | 0.0% | 100.0% | 1.0 | 2.54 |
| S3_enriched | 45 | 93.3% | 93.9% | 100.0% | 0.0% | 100.0% | 1.0 | 4.21 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|
| H1 | 75 | S3_base | S3_enriched | +0.314 | [+0.204, +0.425] | 1.00 |
| H1-control | 45 | S3_base | S3_enriched | +0.000 | [+0.000, +0.000] | 0.00 |

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S3_enriched | 0.0 | 100.0% | 26.7% | 66.0% | 70.2% |
| S3_enriched | 0.2 | 100.0% | 26.7% | 66.0% | 70.2% |
| S3_enriched | 0.4 | 81.3% | 27.9% | 68.3% | 59.1% |
| S3_enriched | 0.6 | 78.7% | 28.8% | 69.2% | 57.0% |
| S3_enriched | 0.8 | 73.3% | 27.3% | 71.5% | 54.4% |
| S3_enriched | 1.0 | 65.3% | 30.6% | 72.2% | 48.3% |
