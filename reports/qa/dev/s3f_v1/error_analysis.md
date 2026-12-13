# Onde falham os sistemas (mixed_dev, grafo enriquecido)

Oráculo (o caminho certo corrido no grafo enriquecido): F1 58.4%, 32 perguntas perfeitas; faltam respostas em 28, sobram em 23.

| Relação | F1 do oráculo |
|---|---|
| antagonistType | 64.3% |
| narrativeLocation | 52.1% |
| plotEvent | 64.3% |
| protagonistAgeGroup | 59.5% |
| protagonistGoal | 37.8% |
| protagonistOccupation | 74.2% |
| settingEnvironment | 84.7% |
| theme | 39.6% |
| timePeriod | 51.1% |

## S3F

| Causa | Perguntas | % |
|---|---|---|
| correct | 37 | 49% |
| extraction | 24 | 32% |
| no plot filter | 1 | 1% |
| wrong plot relation | 5 | 7% |
| wrong plot value | 8 | 11% |

Exemplos:
- **extraction**: MD003: Which films directed by Joe Russo whose plot involves a betrayal? | gold: follow directed > filter plotEvent = betrayal | system: follow directed > filter plotEvent = betrayal
- **extraction**: MD004: Which films directed by David Yates that are set in a school? | gold: follow directed > filter settingEnvironment = school | system: follow directed > filter settingEnvironment = school
- **wrong plot value**: MD005: Which films directed by Jon Watts whose protagonist is a teenager? | gold: follow directed > filter protagonistAgeGroup = teenager | system: follow directed > filter protagonistAgeGroup = young adult
- **wrong plot value**: MD010: Which films directed by Todd Phillips whose protagonist wants to uncover the truth? | gold: follow directed > filter protagonistGoal = uncover the truth | system: follow directed > filter protagonistGoal = revenge
- **wrong plot relation**: MD020: Which films starring Bonnie Hunt that are set in United States? | gold: follow starred_in > filter narrativeLocation = United States | system: follow starred_in > filter plotEvent = investigation
- **wrong plot relation**: MD028: Which films starring Michael Stuhlbarg whose protagonist wants to save the world? | gold: follow starred_in > filter protagonistGoal = save the world | system: follow starred_in > filter protagonistAgeGroup = adult
- **no plot filter**: MD049: Which actors who worked with Frank Darabont starred in a film that is set in the early 20th century? | gold: follow directed > follow cast > filter timePeriod = early 20th century via starred_in | system: follow directed > follow cast

## S3

| Causa | Perguntas | % |
|---|---|---|
| correct | 37 | 49% |
| extraction | 19 | 25% |
| wrong plot relation | 5 | 7% |
| wrong plot value | 7 | 9% |
| wrong metadata path | 7 | 9% |

Exemplos:
- **extraction**: MD003: Which films directed by Joe Russo whose plot involves a betrayal? | gold: follow directed > filter plotEvent = betrayal | system: follow directed > filter plotEvent = betrayal
- **extraction**: MD004: Which films directed by David Yates that are set in a school? | gold: follow directed > filter settingEnvironment = school | system: follow directed > filter settingEnvironment = school
- **wrong plot value**: MD005: Which films directed by Jon Watts whose protagonist is a teenager? | gold: follow directed > filter protagonistAgeGroup = teenager | system: follow directed > filter protagonistAgeGroup = young adult
- **wrong plot value**: MD011: Which films directed by Robert Zemeckis that are set in the late 20th century? | gold: follow directed > filter timePeriod = late 20th century | system: follow directed > filter timePeriod = present day
- **wrong plot relation**: MD020: Which films starring Bonnie Hunt that are set in United States? | gold: follow starred_in > filter narrativeLocation = United States | system: follow starred_in > filter settingEnvironment = urban
- **wrong plot relation**: MD025: Which films starring Michael Stuhlbarg that are about redemption? | gold: follow starred_in > filter theme = redemption | system: follow starred_in > filter plotEvent = investigation
- **wrong metadata path**: MD061: Who directed a film starring Joaquin Phoenix that is set in a city? | gold: follow starred_in > filter settingEnvironment = urban > follow directed_by | system: follow starred_in > follow directed_by > filter settingEnvironment = urban via directed
- **wrong metadata path**: MD066: Who directed a film starring Tom Hardy whose plot involves a journey? | gold: follow starred_in > filter plotEvent = journey > follow directed_by | system: follow starred_in > follow directed_by > filter plotEvent = journey via directed
