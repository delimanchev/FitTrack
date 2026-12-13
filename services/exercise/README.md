# Exercise

ASP.NET Core storitev za katalog vaj in mišičnih skupin. Vaje so v tabeli `exercises`, mišične skupine pa v `muscle_groups`. Vsaka vaja pripada eni mišični skupini in ima vrednost MET. Migracija `002_starter_catalog.sql` doda začetni katalog, da ima sveža namestitev že nekaj vaj.

## API

| Metoda | Pot | Vloga |
| --- | --- | --- |
| GET | `/api/exercises` · `/api/exercises/{id}` | prijavljen uporabnik |
| POST, PUT, DELETE | `/api/exercises` · `/api/exercises/{id}` | `ADMIN` |
| GET | `/api/muscle-groups` | prijavljen uporabnik |
| POST, PUT, DELETE | `/api/muscle-groups` · `/api/muscle-groups/{groupId}` | `ADMIN` |
| GET | `/api/exercises/{id}/energy-estimate?minutes=…` | prijavljen uporabnik |
| GET | `/exercises/{exerciseId}` (interno) | `X-Service-Token` |

Seznam vaj sprejme `search` (del imena), `muscleGroupId`, `limit` (1–100, privzeto 50) in `offset`. Filtriranje in strani se izvedejo v bazi. `POST` in `PUT` vaje sprejmeta `{"name": "Počep", "description": "…", "muscleGroupId": 3, "met": 5.0}`. MET je med 0 in 25.

Uporabnik brez vloge `ADMIN` pri spremembah kataloga dobi `403`. Podvojeno ime vrne `409`. Izbris mišične skupine, ki jo vaja še uporablja, vrne `409`, ker tuji ključ uporablja `ON DELETE RESTRICT`.

### Klici med storitvami

- Workout kliče `GET /exercises/{exerciseId}` z glavo `X-Service-Token`. Odgovor vsebuje `id`, `name`, `met` in `muscleGroupId` ali `404`.
- Ocena porabe energije pokliče Progress na `GET /progress/latest` z `X-Service-Token` in `X-User-Id` iz `sub`. Izračun je `kcal = MET × teža (kg) × minute / 60`. Če tehtanja še ni, pot vrne `404`. Če Progress ni dosegljiv ali vrne nepričakovan odgovor, pot vrne `503`. Klic ima časovno omejitev 2 s.

## Zagon

| Spremenljivka | Vrednost |
| --- | --- |
| `DATABASE_URL` | Povezava do lastne baze `exercise_db` |
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` | Nastavitve skupnega JWT |
| `PROGRESS_SERVICE_URL` | Osnovni naslov storitve Progress |
| `EXERCISE_TO_PROGRESS_TOKEN` | Poverilnica za klic Exercise → Progress |
| `WORKOUT_TO_EXERCISE_TOKEN` | Poverilnica, ki jo Exercise sprejme od Workout |
| `RABBITMQ_URL` | Povezava do RabbitMQ za loge. Če ni nastavljena, gredo logi samo v konzolo. |

Iz mape `services/exercise` z .NET 10 SDK in nastavljenimi spremenljivkami poženemo `dotnet run`. Ob zagonu se izvedejo migracije. Dokument OpenAPI je na `/openapi.json`, Swagger UI pa na `/docs`. Sliko zgradimo z `docker build -t fittrack-exercise .`. Vsebnik posluša na vratih `8080`.

## Preizkusi

Preizkusi zaženejo Exercise in nadomestno storitev Progress. Žetone JWT podpišejo sami. Potrebujejo le Python 3 in ločeno PostgreSQL bazo.

```powershell
docker run --rm -d --name fittrack-exercise-test -p 127.0.0.1:5442:5432 `
  -e POSTGRES_PASSWORD=test -e POSTGRES_DB=exercise_test postgres:16-alpine
$env:EXERCISE_TEST_DATABASE_URL = "postgresql://postgres:test@127.0.0.1:5442/exercise_test"
try {
    python -m unittest discover -s tests -v
} finally {
    docker stop fittrack-exercise-test
    Remove-Item Env:EXERCISE_TEST_DATABASE_URL
}
```
