# FitTrack

FitTrack je študentski projekt pri predmetu SUA. Spletna aplikacija povezuje načrtovanje treningov, dnevnik prehrane, telesne meritve in spremljanje osebnih ciljev.

[Kanban](https://github.com/users/delimanchev/projects/6/views/2) · [GitHub Issues](https://github.com/delimanchev/FitTrack/issues) · [Načrt in pogoji za Nalogo 2](docs/naloga-2.md)

## Kaj omogoča FitTrack

- Uporabniški račun, prijava in urejanje profila.
- Iskanje vaj po katalogu ter sestavljanje, zaključevanje in pregled treningov.
- Dnevnik obrokov s podatki o kalorijah in makrohranilih.
- Beleženje telesne teže in obsegov ter spremljanje njihove zgodovine.
- Spremljanje napredka pri ciljni teži in tedenskem številu treningov.

## Arhitektura in ekipa

React + Vite frontend kliče REST API prek gatewaya YARP. Vsaka mikrostoritev upravlja svojo bazo PostgreSQL in svoje migracije. Storitve, ki potrebujejo podatke druge storitve, uporabijo interni REST API v omrežju Docker Compose.

```mermaid
flowchart LR
    Frontend[React + Vite] --> Gateway[API Gateway · YARP]
    Gateway --> User
    Gateway --> Exercise
    Gateway --> Workout
    Gateway --> Nutrition
    Gateway --> Progress
    Gateway --> Goals
```

| Mikrostoritev | Kaj upravlja | Odgovorna oseba | Ogrodje | Baza PostgreSQL | Issue |
| --- | --- | --- | --- | --- | --- |
| User | Račune, prijavo, JWT in uporabniške nastavitve | Andrej Delimanchev (`@delimanchev`) | ASP.NET Core Web API | `user_db` | [#3](https://github.com/delimanchev/FitTrack/issues/3) |
| Exercise | Katalog vaj in mišičnih skupin | Andrej | ASP.NET Core Web API | `exercise_db` | [#5](https://github.com/delimanchev/FitTrack/issues/5) |
| Workout | Načrtovanje, izvedbo in zgodovino treningov | Andrej | ASP.NET Core Web API | `workout_db` | [#4](https://github.com/delimanchev/FitTrack/issues/4) |
| Nutrition | Obroke, sestavine, kalorije in makrohranila | Anastasija Todorov (`@AnjaTodorov`) | FastAPI | `nutrition_db` | [#7](https://github.com/delimanchev/FitTrack/issues/7) |
| Progress | Telesno težo, obsege in zgodovino meritev | Anastasija | NestJS | `progress_db` | [#6](https://github.com/delimanchev/FitTrack/issues/6) |
| Goals | Osebne cilje, nastavitve opomnikov in izračun napredka | Anastasija | FastAPI | `goals_db` | [#8](https://github.com/delimanchev/FitTrack/issues/8) |

## Lokalni zagon

Potrebujemo Docker Desktop ali Docker Engine z vtičnikom Compose. Iz korena repozitorija zaženemo celoten sistem z enim ukazom:

```powershell
docker compose --env-file .env.example up --build -d
```

Ukaz zgradi in zažene šest mikrostoritev, storitev Logs, sedem ločenih baz PostgreSQL, RabbitMQ, API Gateway in frontend. Vsaka storitev ob zagonu izvede svoje migracije. Podatki ostanejo v imenovanih volumnih tudi po `docker compose down`. Brisanje podatkov: `docker compose down -v`.

| Naslov | Kaj je tam |
| --- | --- |
| `http://localhost:5173` | Frontend (React + Vite, nginx) |
| `http://localhost:8080` | API Gateway (YARP), javne poti `/api/*` |
| `http://localhost:8081` | [Logs](services/logs/README.md), prenos in pregled logov za administratorja |
| `http://localhost:15672` | RabbitMQ management |

Gateway, frontend, Logs in RabbitMQ management so na gostitelju dostopni prek lokalnega vmesnika 127.0.0.1. Baze in vrata posameznih storitev ostanejo v omrežju Compose. Vrednosti v `.env.example` so namenjene lokalnemu zagonu. Za lastne vrednosti datoteko kopiramo v `.env` in zaženemo `docker compose up --build -d`.

| Spremenljivke v `.env.example` | Namen |
| --- | --- |
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` | Podpisovanje in preverjanje uporabniških žetonov |
| `*_DB_USER`, `*_DB_PASSWORD` | Ločene poverilnice za vseh sedem baz |
| `*_TO_*_TOKEN` | Ločena poverilnica za vsak par klicatelja in prejemnika |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | Uporabnik RabbitMQ za loge |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Lokalni administrator za urejanje kataloga in pregled logov |
| `GATEWAY_PORT`, `FRONTEND_PORT`, `LOGS_PORT`, `RABBITMQ_MANAGEMENT_PORT` | Zunanja lokalna vrata gatewaya, frontenda, storitve Logs in RabbitMQ management |

Po zagonu celoten sistem preverimo z `python tests/e2e_compose.py`. Skripta preizkusi matriko REST za vseh šest storitev, primerja uspešne zahteve z OpenAPI, preveri interne klice, avtentikacijo, izpade in trajno hrambo ter prenese loge vseh šestih storitev v bazo Logs. Preveri tudi skupni correlation ID med Goals in Workout ter klice `POST`, `GET` in `DELETE /logs`. Med testom se storitve ustavijo in ponovno zaženejo, zato uporabimo lokalno testno okolje. Za zagon z lastno konfiguracijo nastavimo še `ENV_FILE` na `.env` ter po potrebi `GATEWAY_URL`, `FRONTEND_URL`, `LOGS_URL`, `ADMIN_EMAIL` in `ADMIN_PASSWORD` za testni proces.

### OpenAPI

Vsaka mikrostoritev izpostavi lasten `/openapi.json` v omrežju Compose. Naslovi so `http://user:8080/openapi.json`, `http://exercise:8080/openapi.json`, `http://workout:8080/openapi.json`, `http://nutrition:8000/openapi.json`, `http://progress:8000/openapi.json` in `http://goals:8000/openapi.json`. Iz korena repozitorija po zagonu s privzetimi nastavitvami izvozimo dokumente v trenutno mapo v PowerShellu.

```powershell
foreach ($service in @('user', 'exercise', 'workout', 'nutrition', 'progress', 'goals')) {
    $port = if ($service -in @('user', 'exercise', 'workout')) { 8080 } else { 8000 }
    docker compose --env-file .env.example exec -T nutrition python -c "import sys, urllib.request; print(urllib.request.urlopen(sys.argv[1]).read().decode())" "http://${service}:${port}/openapi.json" |
        Set-Content -Encoding UTF8 "${service}-openapi.json"
}
```

Navodila za samostojen zagon in teste posamezne storitve so v njenem README v mapi `services/`.

## REST API

Frontend kliče poti `/api/*` prek gatewaya. V tabeli so poti za gateway in mikrostoritev enake. Tabela povzema osnovne operacije posamezne storitve. `{id}` označuje identifikator glavnega vira ustrezne storitve.

| Storitev | GET × 2 | POST × 2 | PUT × 2 | DELETE × 2 |
| --- | --- | --- | --- | --- |
| User | `/api/users/me`<br>`/api/users/me/preferences` | `/api/auth/register`<br>`/api/auth/login` | `/api/users/me`<br>`/api/users/me/preferences` | `/api/users/me`<br>`/api/users/me/preferences` |
| Exercise | `/api/exercises`<br>`/api/exercises/{id}` | `/api/exercises`<br>`/api/muscle-groups` | `/api/exercises/{id}`<br>`/api/muscle-groups/{groupId}` | `/api/exercises/{id}`<br>`/api/muscle-groups/{groupId}` |
| Workout | `/api/workouts`<br>`/api/workouts/{id}` | `/api/workouts`<br>`/api/workouts/{id}/exercises` | `/api/workouts/{id}`<br>`/api/workouts/{id}/exercises/{itemId}` | `/api/workouts/{id}`<br>`/api/workouts/{id}/exercises/{itemId}` |
| Nutrition | `/api/meals?date=…`<br>`/api/meals/{id}` | `/api/meals`<br>`/api/meals/{id}/items` | `/api/meals/{id}`<br>`/api/meals/{id}/items/{itemId}` | `/api/meals/{id}`<br>`/api/meals/{id}/items/{itemId}` |
| Progress | `/api/progress`<br>`/api/progress/latest` | `/api/progress`<br>`/api/progress/body-measurements` | `/api/progress/{id}`<br>`/api/progress/body-measurements/{measurementId}` | `/api/progress/{id}`<br>`/api/progress/body-measurements/{measurementId}` |
| Goals | `/api/goals`<br>`/api/goals/{id}/status` | `/api/goals`<br>`/api/goals/{id}/reminders` | `/api/goals/{id}`<br>`/api/goals/{id}/reminders/{reminderId}` | `/api/goals/{id}`<br>`/api/goals/{id}/reminders/{reminderId}` |

- `PUT` zamenja celoten zapis. `PATCH /api/users/me`, `PATCH /api/workouts/{id}`, `PATCH /api/meals/{id}` in `PATCH /api/goals/{id}` omogočajo delne spremembe. Prek `PATCH /api/workouts/{id}` se trening tudi zaključi.
- Poti `GET /api/muscle-groups` in `GET /api/progress/body-measurements` vrneta dodatne vire. Podrobnosti treninga oziroma obroka vrnejo tudi postavke. Seznam ciljev vsebuje nastavitve opomnikov, ki jih Goals hrani v lastni bazi.
- Izbris uporabniških nastavitev ponastavi profil na privzete nastavitve. Izbris zapisa z lastnimi podrejenimi postavkami odstrani tudi te postavke v isti transakciji. Izbris mišične skupine, ki jo uporablja vaja, vrne `409`.
- Uspešni odgovori so `201` pri ustvarjanju, `200` za branje, prijavo in posodobitve ter `204` ob uspešnem brisanju. Napake uporabljajo `400` za neveljavne podatke, `401` za manjkajočo ali neveljavno prijavo, `403` za nedovoljen dostop, `404` za manjkajoč vir, `409` za konflikt in `503` za nedosegljivo odvisnost.
- Zahteve in odgovori uporabljajo JSON. User uporablja UUID za uporabnike, drugi viri imajo celoštevilske ID-je. Nutrition za datum obroka uporablja `meal_date`, Progress za datum meritve pa `measuredAt`. Napake ASP.NET Core uporabljajo Problem Details, FastAPI vrne `detail`, NestJS pa `message`. Frontend prikaz napake prilagodi obliki odgovora.
- Javna registracija ustvari vlogo `USER`. Za spremembe kataloga je potrebna vloga `ADMIN`. Storitve preverijo podpis HS256, `iss`, `aud`, `exp` in po potrebi `role`. Lastnika podatkov določa `sub` iz JWT.

### Klici med storitvami

Interni klici uporabljajo imena storitev v omrežju Compose in spodnje poti brez predpone `/api`. Klicatelj pošlje poverilnico v `X-Service-Token`. Pri poizvedbah o uporabniku pošlje njegov preverjen ID v `X-User-Id` ali na poti `/users/{userId}`. Gateway usmerja javne poti, interne obravnave pa berejo lastno bazo brez povratnega klica. Goals pri tedenskem cilju pošlje datuma po UTC od ponedeljka (vključno) do naslednjega ponedeljka (izključno).

| Klicatelj → prejemnik | Interna zahteva | Kdaj se izvede |
| --- | --- | --- |
| Workout → Exercise | `GET /exercises/{exerciseId}` | Pri dodajanju ali zamenjavi vaje v treningu |
| Nutrition → User | `GET /users/{userId}` | Pri vnosu obroka |
| Progress → User | `GET /users/{userId}` | Pri vnosu meritve |
| Goals → Progress | `GET /progress/latest` | Pri izračunu napredka proti ciljni teži |
| Goals → Workout | `GET /workouts/completed?from=…&to=…` | Pri izračunu tedenskega števila zaključenih treningov |
| User → Nutrition | `GET /meals/summary?date=…` | `GET /api/users/me/overview` prikaže število današnjih obrokov |
| Exercise → Progress | `GET /progress/latest` | `GET /api/exercises/{id}/energy-estimate?minutes=…` oceni porabo energije glede na MET, trajanje in težo |
| Workout → Progress | `GET /progress/latest` | Ob zaključku treninga se shrani zadnja teža, če obstaja |

HTTP klici imajo časovno omejitev. Če meritev teže še ne obstaja, Workout lahko zaključi trening brez teže, Goals prikaže status brez podatka o teži, Exercise pa za oceno porabe vrne `404`. Ob nedosegljivi nujni odvisnosti storitev vrne `503` in prepreči delni zapis.

## Potek dela

1. Pred spremembo preverimo posodobitve na `main` in ustvarimo vejo iz zadnje različice. Povezano nalogo v Kanbanu premaknemo v **In Progress**.
2. Spremembo lokalno preizkusimo, potisnemo vejo in odpremo pull request. Če PR zaključi issue, ga povežemo z `Closes #<številka>`.
3. Po pregledu in združitvi zaključeno nalogo premaknemo v **Done**.

Messaging in logging sta opisana v [vodniku za Nalogo 4](docs/naloga-4.md), načrt in demonstracija osnovne verzije pa v [vodniku za Nalogo 2](docs/naloga-2.md).
