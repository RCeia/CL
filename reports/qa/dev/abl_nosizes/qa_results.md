# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_enriched | 75 | 72.0% | 70.8% | 100.0% | 0.0% | 100.0% | 1.0 | 6.58 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S3_enriched | 0.0 | 100.0% | 28.0% | 66.8% | 70.8% |
| S3_enriched | 0.2 | 100.0% | 28.0% | 66.8% | 70.8% |
| S3_enriched | 0.4 | 84.0% | 28.6% | 70.3% | 62.4% |
| S3_enriched | 0.6 | 81.3% | 29.5% | 69.7% | 59.2% |
| S3_enriched | 0.8 | 77.3% | 27.6% | 71.6% | 57.6% |
| S3_enriched | 1.0 | 69.3% | 30.8% | 72.4% | 51.5% |
