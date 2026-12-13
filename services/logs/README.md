# Logs

ASP.NET Core storitev, ki na klic prenese loge iz RabbitMQ v svojo bazo. Format logov in imena v RabbitMQ so v [vodniku za Nalogo 4](../../docs/naloga-4.md).

## API

Storitev ni za gatewayem. V Compose je dostopna na `http://localhost:8081`. Vsi klici potrebujejo JWT z vlogo `ADMIN`.

| Metoda | Pot | Kaj naredi | Odgovor |
| --- | --- | --- | --- |
| POST | `/logs` | Prenese loge, ki čakajo v vrsti, v bazo | `200` in `{"transferred": 18, "skipped": 0}` |
| GET | `/logs/{datumOd}/{datumDo}` | Vrne loge med datumoma | `200` in seznam logov |
| DELETE | `/logs` | Izbriše vse loge iz baze, vrste ne spremeni | `204` |

- Datuma imata obliko `YYYY-MM-DD` in se nanašata na čas nastanka loga (`timestamp`) po UTC. Oba dneva sta vključena. Napačen datum ali obrnjen vrstni red vrne `400`.
- Sporočilo se potrdi (ack) šele, ko je log shranjen. Če shranjevanje ne uspe, se sporočilo vrne v vrsto.
- Sporočila, ki niso v dogovorjenem formatu, se odstranijo iz vrste in štejejo v `skipped`.
- Če RabbitMQ ni dosegljiv, `POST /logs` vrne `503`. Branje in brisanje delujeta naprej.

## Primer

```bash
TOKEN=$(curl -s -X POST http://localhost:8080/api/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"admin@fittrack.local","password":"change-me-admin"}' \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["accessToken"])')

curl -X POST http://localhost:8081/logs -H "Authorization: Bearer $TOKEN"
curl http://localhost:8081/logs/2026-12-01/2026-12-31 -H "Authorization: Bearer $TOKEN"
curl -X DELETE http://localhost:8081/logs -H "Authorization: Bearer $TOKEN"
```

## Zagon

| Spremenljivka | Vrednost |
| --- | --- |
| `DATABASE_URL` | Povezava do lastne baze `logs_db` |
| `RABBITMQ_URL` | Povezava do RabbitMQ |
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` | Nastavitve skupnega JWT |

Iz mape `services/logs` z .NET 10 SDK in nastavljenimi spremenljivkami poženemo `dotnet run`. Ob zagonu se izvedejo migracije. Dokument OpenAPI je na `/openapi.json`, Swagger UI pa na `/docs`.

## Preizkusi

Preizkusi potrebujejo Python 3 ter ločena PostgreSQL in RabbitMQ, ker ju izpraznijo.

```powershell
docker run --rm -d --name fittrack-logs-test -p 127.0.0.1:5447:5432 `
  -e POSTGRES_PASSWORD=test -e POSTGRES_DB=logs_test postgres:16-alpine
docker run --rm -d --name fittrack-logs-rabbitmq-test -p 127.0.0.1:5673:5672 -p 127.0.0.1:15673:15672 `
  -e RABBITMQ_DEFAULT_USER=test -e RABBITMQ_DEFAULT_PASS=test rabbitmq:4-management-alpine
$env:LOGS_TEST_DATABASE_URL = "postgresql://postgres:test@127.0.0.1:5447/logs_test"
$env:LOGS_TEST_RABBITMQ_URL = "amqp://test:test@127.0.0.1:5673/%2F"
$env:LOGS_TEST_RABBITMQ_API = "http://127.0.0.1:15673"
# Počakamo približno 20 s, da se RabbitMQ zažene.
try {
    python -m unittest discover -s tests -v
} finally {
    docker stop fittrack-logs-test fittrack-logs-rabbitmq-test
    Remove-Item Env:LOGS_TEST_*
}
```
