# Resultados de perguntas e respostas

## Perguntas mistas (desenvolvimento)

| Corrida | Perguntas | Hits@1 | F1 | Respondidas | Alucinação | Faithfulness | Chamadas/perg. | s/perg. |
|---|---|---|---|---|---|---|---|---|
| S3_enriched | 75 | 68.0% | 67.8% | 100.0% | 0.0% | 100.0% | 1.0 | 7.27 |

## Comparações (F1, bootstrap emparelhado)

| Hipótese | Perguntas | A | B | Δ F1 (B−A) | IC 95% | P(B > A) |
|---|---|---|---|---|---|---|

## H3: risco–cobertura (perguntas mistas, grafo enriquecido)

| Corrida | Limiar | Cobertura | Risco (1 − Hits@1 respondidas) | Precisão respondidas | F1 (todas) |
|---|---|---|---|---|---|
| S3_enriched | 0.0 | 100.0% | 32.0% | 63.4% | 67.8% |
| S3_enriched | 0.2 | 100.0% | 32.0% | 63.4% | 67.8% |
| S3_enriched | 0.4 | 97.3% | 31.5% | 65.2% | 67.6% |
| S3_enriched | 0.6 | 92.0% | 31.9% | 66.9% | 64.9% |
| S3_enriched | 0.8 | 85.3% | 31.2% | 68.3% | 61.1% |
| S3_enriched | 1.0 | 77.3% | 32.8% | 70.4% | 56.5% |
