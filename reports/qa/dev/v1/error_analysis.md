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

## S2

| Causa | Perguntas | % |
|---|---|---|
| correct | 10 | 13% |
| extraction | 6 | 8% |
| no plot filter | 29 | 39% |
| wrong plot relation | 3 | 4% |
| wrong plot value | 1 | 1% |
| wrong metadata path | 26 | 35% |

Exemplos:
- **extraction**: MD003: Which films directed by Joe Russo whose plot involves a betrayal? | gold: follow directed > filter plotEvent = betrayal | system: follow directed > filter plotEvent = betrayal via directed_by
- **extraction**: MD004: Which films directed by David Yates that are set in a school? | gold: follow directed > filter settingEnvironment = school | system: follow directed > filter settingEnvironment = school
- **wrong metadata path**: MD005: Which films directed by Jon Watts whose protagonist is a teenager? | gold: follow directed > filter protagonistAgeGroup = teenager | system: follow directed > follow cast > filter protagonistAgeGroup = teenager via starred_in
- **wrong metadata path**: MD008: Which films directed by Peter Jackson whose antagonist is a supervillain? | gold: follow directed > filter antagonistType = supervillain | system: follow directed > filter antagonistType = supervillain > filter antagonistType = supervillain via directed
- **no plot filter**: MD006: Which films directed by David Yates that are set in United States? | gold: follow directed > filter narrativeLocation = United States | system: follow directed
- **no plot filter**: MD010: Which films directed by Todd Phillips whose protagonist wants to uncover the truth? | gold: follow directed > filter protagonistGoal = uncover the truth | system: follow directed
- **wrong plot relation**: MD031: Which other films starring actors from Shutter Island whose antagonist is an artificial intelligence? | gold: follow cast > follow starred_in > filter antagonistType = artificial intelligence | system: follow cast > follow starred_in > filter protagonistOccupation = serial killer via cast > follow cast > follow starred_in > follow cast
- **wrong plot relation**: MD060: Which actors who worked with Marc Webb starred in a film that is set in Los Angeles? | gold: follow directed > follow cast > filter narrativeLocation = Los Angeles via starred_in | system: follow directed > follow cast > filter settingEnvironment = urban via starred_in > filter settingEnvironment = Los Angeles via starred_in > follow starred_in
- **wrong plot value**: MD047: Which actors who worked with Joe Johnston starred in a film that is set in the suburbs? | gold: follow directed > follow cast > filter settingEnvironment = suburban via starred_in | system: follow directed > follow cast > filter settingEnvironment = suburbs via starred_in > follow starred_in > follow cast > follow starred_in

## S3

| Causa | Perguntas | % |
|---|---|---|
| correct | 30 | 40% |
| extraction | 19 | 25% |
| selection | 1 | 1% |
| wrong plot relation | 6 | 8% |
| wrong plot value | 6 | 8% |
| wrong metadata path | 13 | 17% |

Exemplos:
- **extraction**: MD003: Which films directed by Joe Russo whose plot involves a betrayal? | gold: follow directed > filter plotEvent = betrayal | system: follow directed > filter plotEvent = betrayal
- **extraction**: MD004: Which films directed by David Yates that are set in a school? | gold: follow directed > filter settingEnvironment = school | system: follow directed > filter settingEnvironment = school
- **wrong plot value**: MD005: Which films directed by Jon Watts whose protagonist is a teenager? | gold: follow directed > filter protagonistAgeGroup = teenager | system: follow directed > filter protagonistAgeGroup = young adult
- **wrong plot value**: MD011: Which films directed by Robert Zemeckis that are set in the late 20th century? | gold: follow directed > filter timePeriod = late 20th century | system: follow directed > filter timePeriod = present day
- **wrong plot relation**: MD020: Which films starring Bonnie Hunt that are set in United States? | gold: follow starred_in > filter narrativeLocation = United States | system: follow starred_in > filter settingEnvironment = urban
- **wrong plot relation**: MD025: Which films starring Michael Stuhlbarg that are about redemption? | gold: follow starred_in > filter theme = redemption | system: follow starred_in > filter plotEvent = investigation
- **selection**: MD060: Which actors who worked with Marc Webb starred in a film that is set in Los Angeles? | gold: follow directed > follow cast > filter narrativeLocation = Los Angeles via starred_in | system: follow directed > follow cast > filter settingEnvironment = urban via starred_in
- **wrong metadata path**: MD061: Who directed a film starring Joaquin Phoenix that is set in a city? | gold: follow starred_in > filter settingEnvironment = urban > follow directed_by | system: follow starred_in > follow cast > filter settingEnvironment = urban via starred_in
- **wrong metadata path**: MD062: Who directed a film starring Benedict Cumberbatch whose protagonist wants to escape? | gold: follow starred_in > filter protagonistGoal = escape > follow directed_by | system: follow starred_in > follow cast > filter protagonistGoal = escape via starred_in
