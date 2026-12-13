# Locais extraídos contra a Wikidata (P840)

Fonte independente do extrator e do juiz: a P840 (*narrative location*) de 94 filmes. Um facto é confirmado quando um lugar da P840 é o conceito ou fica nele (país P17). "Por acaso" é a frequência com que o mesmo local seria confirmado para um filme ao calhas ("United States" é confirmado em 59.6% dos filmes). A Wikidata descreve o filme todo e o extrator só lê a sinopse: um facto não confirmado não é necessariamente errado.

## Por modelo (as cinco corridas da comparação)

| Modelo | Factos | Confirmados | Por acaso | Precisão segundo o juiz | Factos ≥3/5 | Confirmados ≥3/5 | Por acaso ≥3/5 |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | 179 | 49.7% | 33.0% | 11.7% | 93 | 68.8% | 41.4% |
| qwen2.5:3b | 225 | 33.8% | 25.1% | 8.0% | 126 | 40.5% | 25.8% |
| gemma3:4b | 66 | 45.5% | 29.9% | 19.7% | 44 | 47.7% | 30.7% |
| qwen2.5:7b | 115 | 63.5% | 36.0% | 16.5% | 85 | 71.8% | 39.7% |
| gemma3:12b | 47 | 76.6% | 43.5% | 29.8% | 36 | 86.1% | 45.9% |

## Por nível de confiança (as cinco corridas juntas)

| Amostras de acordo | Factos | Confirmados | Por acaso | Precisão segundo o juiz |
|---|---|---|---|---|
| 1/5 | 172 | 28.5% | 22.3% | 2.9% |
| 2/5 | 76 | 35.5% | 31.8% | 5.3% |
| 3/5 | 55 | 43.6% | 30.1% | 7.3% |
| 4/5 | 82 | 41.5% | 30.9% | 8.5% |
| 5/5 | 247 | 68.8% | 37.6% | 26.3% |

## Juiz contra Wikidata (as cinco corridas juntas)

| Etiqueta do juiz | Factos | Confirmados | Por acaso |
|---|---|---|---|
| judge correct | 85 | 96.5% | 37.4% |
| judge wrong | 547 | 40.6% | 30.2% |

## Juiz contra Wikidata (gemma3:12b, a corrida final)

| Etiqueta do juiz | Factos | Confirmados | Por acaso |
|---|---|---|---|
| judge correct | 14 | 100.0% | 35.4% |
| judge wrong | 33 | 66.7% | 46.9% |
