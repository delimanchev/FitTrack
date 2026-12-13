# Workout

ASP.NET Core storitev za načrtovanje, izvedbo in zgodovino treningov. Treningi so v tabeli `workouts`, vaje v treningu pa v `workout_exercises`. Trening pripada uporabniku z ID-jem `sub` iz JWT. Izbris treninga odstrani tudi njegove postavke (`ON DELETE CASCADE`).

## API

| Metoda | Pot |
| --- | --- |
| GET, POST | `/api/workouts` |
| GET, PUT, PATCH, DELETE | `/api/workouts/{id}` |
| POST | `/api/workouts/{id}/exercises` |
| PUT, DELETE | `/api/workouts/{id}/exercises/{itemId}` |
| GET | `/workouts/completed?from=…&to=…` (interno) |

Seznam sprejme `status` (`planned` ali `completed`), `limit` (1–100, privzeto 50) in `offset`. Podrobnosti treninga vrnejo tudi postavke. `POST` in `PUT` sprejmeta `{"name": "Noge", "plannedFor": "2026-12-02", "notes": "…"}`. `PUT` zamenja vsa tri polja, `PATCH` pa spremeni le podana.

Trening zaključimo s `PATCH /api/workouts/{id}` in telesom `{"completed": true}`. Ponovni zaključek vrne `409`.

Postavka sprejme `{"exerciseId": 5, "sets": 3, "reps": 10, "loadKg": 60}`. `loadKg` ni obvezen. Ob shranjevanju se ime vaje kopira iz Exercise, da seznam treningov ne potrebuje dodatnih klicev.

Tuj trening vrne `403`, neobstoječ pa `404`.

### Klici med storitvami

- **Workout → Exercise.** Pri dodajanju ali zamenjavi vaje Workout pokliče `GET /exercises/{exerciseId}` z `X-Service-Token`. Neznana vaja vrne `404`. Če Exercise ni dosegljiv, Workout vrne `503` in postavke ne zapiše.
- **Workout → Progress.** Ob zaključku Workout pokliče `GET /progress/latest` z `X-Service-Token` in `X-User-Id`. Najprej preveri odvisnost in šele nato piše. Če teža obstaja, se shrani v `weightKg`. Če tehtanja ni (`404`), se trening zaključi brez teže. Če Progress ni dosegljiv, Workout vrne `503` in treninga ne spremeni.
- **Goals → Workout.** `GET /workouts/completed?from=YYYY-MM-DD&to=YYYY-MM-DD` z `X-Service-Token` in `X-User-Id` vrne JSON seznam `[{"id", "name", "completedAt"}]` zaključenih treningov uporabnika. Datuma sta po UTC, `from` je vključen, `to` izključen. Goals za teden pošlje ponedeljek in naslednji ponedeljek.

Vsi klici imajo časovno omejitev 2 s.

## Zagon

| Spremenljivka | Vrednost |
| --- | --- |
| `DATABASE_URL` | Povezava do lastne baze `workout_db` |
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` | Nastavitve skupnega JWT |
| `EXERCISE_SERVICE_URL`, `PROGRESS_SERVICE_URL` | Osnovna naslova odvisnih storitev |
| `WORKOUT_TO_EXERCISE_TOKEN`, `WORKOUT_TO_PROGRESS_TOKEN` | Poverilnici za klica Workout → Exercise in Workout → Progress |
| `GOALS_TO_WORKOUT_TOKEN` | Poverilnica, ki jo Workout sprejme od Goals |
| `RABBITMQ_URL` | Povezava do RabbitMQ za loge. Če ni nastavljena, gredo logi samo v konzolo. |

Iz mape `services/workout` z .NET 10 SDK in nastavljenimi spremenljivkami poženemo `dotnet run`. Ob zagonu se izvedejo migracije. Dokument OpenAPI je na `/openapi.json`, Swagger UI pa na `/docs`. Sliko zgradimo z `docker build -t fittrack-workout .`. Vsebnik posluša na vratih `8080`.

## Preizkusi

Preizkusi zaženejo Workout ter nadomestni storitvi Exercise in Progress. Potrebujejo le Python 3 in ločeno PostgreSQL bazo.

```powershell
docker run --rm -d --name fittrack-workout-test -p 127.0.0.1:5443:5432 `
  -e POSTGRES_PASSWORD=test -e POSTGRES_DB=workout_test postgres:16-alpine
$env:WORKOUT_TEST_DATABASE_URL = "postgresql://postgres:test@127.0.0.1:5443/workout_test"
try {
    python -m unittest discover -s tests -v
} finally {
    docker stop fittrack-workout-test
    Remove-Item Env:WORKOUT_TEST_DATABASE_URL
}
```
