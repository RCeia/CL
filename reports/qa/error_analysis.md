# Onde falham os sistemas (mixed, grafo enriquecido)

Oráculo (o caminho certo corrido no grafo enriquecido): F1 58.6%, 62 perguntas perfeitas; faltam respostas em 58, sobram em 48.

| Relação | F1 do oráculo |
|---|---|
| antagonistType | 63.5% |
| narrativeLocation | 60.9% |
| plotEvent | 46.9% |
| protagonistAgeGroup | 51.2% |
| protagonistGoal | 42.4% |
| protagonistOccupation | 75.6% |
| settingEnvironment | 71.4% |
| theme | 57.6% |
| timePeriod | 59.7% |

## S1

| Causa | Perguntas | % |
|---|---|---|
| correct | 39 | 26% |
| extraction | 33 | 22% |
| no plot filter | 2 | 1% |
| wrong plot relation | 12 | 8% |
| wrong plot value | 1 | 1% |
| wrong metadata path | 63 | 42% |

Exemplos:
- **extraction**: M001: Which films directed by Christopher Nolan whose protagonist wants success? | gold: follow directed > filter protagonistGoal = success | system: follow directed > filter protagonistGoal = success
- **extraction**: M002: Which films directed by Frank Darabont that are set in the early 20th century? | gold: follow directed > filter timePeriod = early 20th century | system: follow directed > filter timePeriod = early 20th century
- **wrong metadata path**: M004: Which films directed by Quentin Tarantino whose protagonist is an assassin? | gold: follow directed > filter protagonistOccupation = assassin | system: follow directed > follow cast > filter protagonistOccupation = assassin via starred_in
- **wrong metadata path**: M013: Which films directed by David Fincher whose protagonist is a businessperson? | gold: follow directed > filter protagonistOccupation = businessperson | system: follow directed > follow cast > filter protagonistOccupation = businessperson via starred_in
- **wrong plot relation**: M005: Which films directed by Quentin Tarantino that are set in United States? | gold: follow directed > filter narrativeLocation = United States | system: follow directed > filter settingEnvironment = United States
- **wrong plot relation**: M014: Which films directed by Jon Watts that are set in United States? | gold: follow directed > filter narrativeLocation = United States | system: follow directed > filter settingEnvironment = United States
- **no plot filter**: M038: Which films starring Joseph Gordon-Levitt whose protagonist wants to protect someone? | gold: follow starred_in > filter protagonistGoal = protect someone | system: follow starred_in
- **no plot filter**: M117: Which actors who worked with George Miller starred in a film whose protagonist is a spy? | gold: follow directed > follow cast > filter protagonistOccupation = spy via starred_in | system: follow starred_in
- **wrong plot value**: M127: Who directed a film starring Brad Pitt that is set in a city? | gold: follow starred_in > filter settingEnvironment = urban > follow directed_by | system: follow starred_in > filter settingEnvironment = city > follow directed_by

## S2

| Causa | Perguntas | % |
|---|---|---|
| correct | 27 | 18% |
| extraction | 16 | 11% |
| no plot filter | 67 | 45% |
| wrong plot relation | 3 | 2% |
| wrong plot value | 1 | 1% |
| wrong metadata path | 36 | 24% |

Exemplos:
- **extraction**: M001: Which films directed by Christopher Nolan whose protagonist wants success? | gold: follow directed > filter protagonistGoal = success | system: follow directed > filter protagonistGoal = success via cast
- **extraction**: M003: Which films directed by Peter Jackson whose protagonist is a young adult? | gold: follow directed > filter protagonistAgeGroup = young adult | system: follow directed > filter protagonistAgeGroup = young adult
- **no plot filter**: M002: Which films directed by Frank Darabont that are set in the early 20th century? | gold: follow directed > filter timePeriod = early 20th century | system: follow directed
- **no plot filter**: M006: Which films directed by Anthony Russo that are about friendship? | gold: follow directed > filter theme = friendship | system: follow directed
- **wrong metadata path**: M005: Which films directed by Quentin Tarantino that are set in United States? | gold: follow directed > filter narrativeLocation = United States | system: follow directed > filter narrativeLocation = United States > follow genre
- **wrong metadata path**: M039: Which films starring Ben Kingsley whose plot involves a terrorist attack? | gold: follow starred_in > filter plotEvent = terrorist attack | system: follow starred_in > filter plotEvent = terrorist attack > follow cast > follow starred_in
- **wrong plot relation**: M059: Which films starring Tom Holland that are about coming of age? | gold: follow starred_in > filter theme = coming of age | system: follow starred_in > filter protagonistAgeGroup = young adult via starred_in
- **wrong plot relation**: M092: Which actors who worked with Ryan Coogler starred in a film that is set in a fantasy world? | gold: follow directed > follow cast > filter settingEnvironment = fantasy world via starred_in | system: follow directed > follow cast > filter theme = good versus evil via starred_in > follow starred_in
- **wrong plot value**: M069: Which other films starring actors from The Revenant whose protagonist wants to rescue someone? | gold: follow cast > follow starred_in > filter protagonistGoal = rescue | system: follow cast > follow starred_in > follow cast > follow starred_in > filter protagonistGoal = protect someone

## S3F

| Causa | Perguntas | % |
|---|---|---|
| correct | 70 | 47% |
| extraction | 54 | 36% |
| no plot filter | 1 | 1% |
| wrong plot relation | 1 | 1% |
| wrong plot value | 24 | 16% |

Exemplos:
- **extraction**: M001: Which films directed by Christopher Nolan whose protagonist wants success? | gold: follow directed > filter protagonistGoal = success | system: follow directed > filter protagonistGoal = success
- **extraction**: M003: Which films directed by Peter Jackson whose protagonist is a young adult? | gold: follow directed > filter protagonistAgeGroup = young adult | system: follow directed > filter protagonistAgeGroup = young adult
- **wrong plot value**: M006: Which films directed by Anthony Russo that are about friendship? | gold: follow directed > filter theme = friendship | system: follow directed > filter theme = loyalty
- **wrong plot value**: M010: Which films directed by Frank Darabont whose protagonist wants to rescue someone? | gold: follow directed > filter protagonistGoal = rescue | system: follow directed > filter protagonistGoal = escape
- **no plot filter**: M118: Which actors who worked with Chris Columbus starred in a film that is set in the near future? | gold: follow directed > follow cast > filter timePeriod = near future via starred_in | system: follow directed > follow cast
- **wrong plot relation**: M139: Who directed a film starring Michael Stuhlbarg whose protagonist wants to save the world? | gold: follow starred_in > filter protagonistGoal = save the world > follow directed_by | system: follow starred_in > filter protagonistAgeGroup = adult > follow directed_by

## S3

| Causa | Perguntas | % |
|---|---|---|
| correct | 69 | 46% |
| extraction | 46 | 31% |
| selection | 3 | 2% |
| keyword instead of plot | 1 | 1% |
| wrong plot relation | 7 | 5% |
| wrong plot value | 14 | 9% |
| wrong metadata path | 10 | 7% |

Exemplos:
- **extraction**: M001: Which films directed by Christopher Nolan whose protagonist wants success? | gold: follow directed > filter protagonistGoal = success | system: follow directed > filter protagonistGoal = success
- **extraction**: M003: Which films directed by Peter Jackson whose protagonist is a young adult? | gold: follow directed > filter protagonistAgeGroup = young adult | system: follow directed > filter protagonistAgeGroup = young adult
- **selection**: M005: Which films directed by Quentin Tarantino that are set in United States? | gold: follow directed > filter narrativeLocation = United States | system: follow directed > filter settingEnvironment = urban
- **selection**: M096: Which actors who worked with Alejandro G. Iñárritu starred in a film that is set in New York City? | gold: follow directed > follow cast > filter narrativeLocation = New York City via starred_in | system: follow directed > follow cast > filter settingEnvironment = urban via starred_in
- **wrong plot value**: M006: Which films directed by Anthony Russo that are about friendship? | gold: follow directed > filter theme = friendship | system: follow directed > filter theme = loyalty
- **wrong plot value**: M013: Which films directed by David Fincher whose protagonist is a businessperson? | gold: follow directed > filter protagonistOccupation = businessperson | system: follow directed > filter protagonistOccupation = lawyer
- **wrong plot relation**: M046: Which films starring Hugo Weaving that are set in the near future? | gold: follow starred_in > filter timePeriod = near future | system: follow starred_in > filter settingEnvironment = urban
- **wrong plot relation**: M084: Which other films starring actors from Star Wars: The Force Awakens that are set in United States? | gold: follow cast > follow starred_in > filter narrativeLocation = United States | system: follow cast > follow starred_in > filter settingEnvironment = fantasy world
- **wrong metadata path**: M091: Which actors who worked with Jon Favreau starred in a film that is set in the present day? | gold: follow directed > follow cast > filter timePeriod = present day via starred_in | system: follow starred_in > follow cast > filter timePeriod = present day via starred_in
- **wrong metadata path**: M103: Which actors who worked with Jon Favreau starred in a film whose protagonist is a teenager? | gold: follow directed > follow cast > filter protagonistAgeGroup = teenager via starred_in | system: follow starred_in > follow cast > filter protagonistAgeGroup = teenager via starred_in
- **keyword instead of plot**: M145: Who directed a film starring Chris Hemsworth that is set in a fantasy world? | gold: follow starred_in > filter settingEnvironment = fantasy world > follow directed_by | system: follow starred_in > follow directed_by > filter keyword = magic via starred_in
