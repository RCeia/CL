# Onde falham os sistemas (mixed_dev, grafo enriquecido)

Oráculo (o caminho certo corrido no grafo enriquecido): F1 49.6%, 28 perguntas perfeitas; faltam respostas em 35, sobram em 19.

| Relação | F1 do oráculo |
|---|---|
| antagonistType | 64.3% |
| narrativeLocation | 41.0% |
| plotEvent | 35.7% |
| protagonistAgeGroup | 45.2% |
| protagonistGoal | 37.8% |
| protagonistOccupation | 65.8% |
| settingEnvironment | 66.7% |
| theme | 37.5% |
| timePeriod | 51.1% |

## S1

| Causa | Perguntas | % |
|---|---|---|
| correct | 5 | 7% |
| extraction | 14 | 19% |
| no plot filter | 3 | 4% |
| wrong plot relation | 13 | 17% |
| wrong plot value | 1 | 1% |
| wrong metadata path | 39 | 52% |

Exemplos:
- **wrong metadata path**: MD001: Which films directed by Frank Darabont whose protagonist wants to protect someone? | gold: follow directed > filter protagonistGoal = protect someone | system: follow directed_by > filter protagonistGoal = protect someone
- **wrong metadata path**: MD003: Which films directed by Joe Russo whose plot involves a betrayal? | gold: follow directed > filter plotEvent = betrayal | system: follow directed_by > filter plotEvent = betrayal
- **wrong plot relation**: MD002: Which films directed by James Cameron that are set in the far future? | gold: follow directed > filter timePeriod = far future | system: follow directed_by > filter settingEnvironment = far future
- **wrong plot relation**: MD006: Which films directed by David Yates that are set in United States? | gold: follow directed > filter narrativeLocation = United States | system: follow directed_by > filter settingEnvironment = United States
- **extraction**: MD017: Which films starring Daniel Radcliffe whose protagonist is a student? | gold: follow starred_in > filter protagonistOccupation = student | system: follow starred_in > filter protagonistOccupation = student via cast
- **extraction**: MD025: Which films starring Michael Stuhlbarg that are about redemption? | gold: follow starred_in > filter theme = redemption | system: follow starred_in > filter theme = redemption
- **no plot filter**: MD019: Which films starring Chiwetel Ejiofor whose protagonist wants to return home? | gold: follow starred_in > filter protagonistGoal = return home | system: follow starred_in
- **no plot filter**: MD028: Which films starring Michael Stuhlbarg whose protagonist wants to save the world? | gold: follow starred_in > filter protagonistGoal = save the world | system: follow starred_in
- **wrong plot value**: MD061: Who directed a film starring Joaquin Phoenix that is set in a city? | gold: follow starred_in > filter settingEnvironment = urban > follow directed_by | system: follow starred_in > filter settingEnvironment = city > follow directed_by

## S2

| Causa | Perguntas | % |
|---|---|---|
| correct | 12 | 16% |
| extraction | 5 | 7% |
| no plot filter | 36 | 48% |
| wrong plot relation | 2 | 3% |
| wrong plot value | 1 | 1% |
| wrong metadata path | 19 | 25% |

Exemplos:
- **extraction**: MD003: Which films directed by Joe Russo whose plot involves a betrayal? | gold: follow directed > filter plotEvent = betrayal | system: follow directed > filter plotEvent = betrayal via directed
- **extraction**: MD008: Which films directed by Peter Jackson whose antagonist is a supervillain? | gold: follow directed > filter antagonistType = supervillain | system: follow directed > filter antagonistType = supervillain
- **no plot filter**: MD005: Which films directed by Jon Watts whose protagonist is a teenager? | gold: follow directed > filter protagonistAgeGroup = teenager | system: follow directed
- **no plot filter**: MD010: Which films directed by Todd Phillips whose protagonist wants to uncover the truth? | gold: follow directed > filter protagonistGoal = uncover the truth | system: follow directed
- **wrong metadata path**: MD009: Which films directed by Christopher Nolan that are about identity? | gold: follow directed > filter theme = identity | system: follow directed > filter theme = identity via genre > follow genre
- **wrong metadata path**: MD019: Which films starring Chiwetel Ejiofor whose protagonist wants to return home? | gold: follow starred_in > filter protagonistGoal = return home | system: follow starred_in > follow cast > follow starred_in > filter protagonistGoal = return home > follow cast > follow starred_in
- **wrong plot value**: MD047: Which actors who worked with Joe Johnston starred in a film that is set in the suburbs? | gold: follow directed > follow cast > filter settingEnvironment = suburban via starred_in | system: follow directed > follow cast > filter settingEnvironment = suburbs via starred_in > follow starred_in > follow cast
- **wrong plot relation**: MD060: Which actors who worked with Marc Webb starred in a film that is set in Los Angeles? | gold: follow directed > follow cast > filter narrativeLocation = Los Angeles via starred_in | system: follow directed > follow cast > follow starred_in > filter settingEnvironment = urban via genre > follow directed_by > follow directed
- **wrong plot relation**: MD063: Who directed a film starring Jessica Chastain that is set in the near future? | gold: follow starred_in > filter timePeriod = near future > follow directed_by | system: follow starred_in > filter protagonistAgeGroup = adult via cast

## S3

| Causa | Perguntas | % |
|---|---|---|
| correct | 18 | 24% |
| extraction | 11 | 15% |
| selection | 3 | 4% |
| no plot filter | 10 | 13% |
| keyword instead of plot | 3 | 4% |
| wrong plot relation | 8 | 11% |
| wrong plot value | 7 | 9% |
| wrong metadata path | 15 | 20% |

Exemplos:
- **wrong metadata path**: MD002: Which films directed by James Cameron that are set in the far future? | gold: follow directed > filter timePeriod = far future | system: follow directed > filter timePeriod = far future > follow cast
- **wrong metadata path**: MD009: Which films directed by Christopher Nolan that are about identity? | gold: follow directed > filter theme = identity | system: follow directed > follow cast > filter theme = identity via starred_in
- **extraction**: MD003: Which films directed by Joe Russo whose plot involves a betrayal? | gold: follow directed > filter plotEvent = betrayal | system: follow directed > filter plotEvent = betrayal
- **extraction**: MD008: Which films directed by Peter Jackson whose antagonist is a supervillain? | gold: follow directed > filter antagonistType = supervillain | system: follow directed > filter antagonistType = supervillain
- **wrong plot value**: MD005: Which films directed by Jon Watts whose protagonist is a teenager? | gold: follow directed > filter protagonistAgeGroup = teenager | system: follow directed > filter protagonistAgeGroup = young adult
- **wrong plot value**: MD011: Which films directed by Robert Zemeckis that are set in the late 20th century? | gold: follow directed > filter timePeriod = late 20th century | system: follow directed > filter timePeriod = present day > follow cast
- **wrong plot relation**: MD010: Which films directed by Todd Phillips whose protagonist wants to uncover the truth? | gold: follow directed > filter protagonistGoal = uncover the truth | system: follow directed > follow cast > filter plotEvent = investigation via starred_in
- **wrong plot relation**: MD025: Which films starring Michael Stuhlbarg that are about redemption? | gold: follow starred_in > filter theme = redemption | system: follow starred_in > follow cast > filter protagonistGoal = protect someone via starred_in
- **selection**: MD013: Which films directed by Jon Watts that are set in a city? | gold: follow directed > filter settingEnvironment = urban | system: follow directed > filter settingEnvironment = urban
- **selection**: MD022: Which films starring Irrfan Khan whose protagonist is a teenager? | gold: follow starred_in > filter protagonistAgeGroup = teenager | system: follow starred_in > filter protagonistAgeGroup = teenager
- **keyword instead of plot**: MD018: Which films starring Viggo Mortensen that are set in the mountains? | gold: follow starred_in > filter settingEnvironment = mountains | system: follow starred_in > follow cast > filter keyword = trekking via starred_in
- **keyword instead of plot**: MD027: Which films starring Orlando Bloom that are set in a fantasy world? | gold: follow starred_in > filter settingEnvironment = fantasy world | system: follow starred_in > follow cast > filter keyword = fantasy world via starred_in
- **no plot filter**: MD031: Which other films starring actors from Shutter Island whose antagonist is an artificial intelligence? | gold: follow cast > follow starred_in > filter antagonistType = artificial intelligence | system: follow cast > follow starred_in > follow cast
- **no plot filter**: MD032: Which other films starring actors from The Dark Knight Rises whose protagonist wants to save the world? | gold: follow cast > follow starred_in > filter protagonistGoal = save the world | system: follow cast > follow starred_in > follow cast
