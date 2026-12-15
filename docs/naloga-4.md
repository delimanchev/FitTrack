# Naloga 4 – Messaging in logging

[FitTrack](../README.md) · [Kanban](https://github.com/users/delimanchev/projects/6/views/2) · [Naloga 2](naloga-2.md)

Vsaka mikrostoritev svoje loge izpiše v konzolo in jih pošlje v RabbitMQ. Storitev Logs jih na klic prenese iz vrste v svojo bazo.

## Razdelitev dela

- **Andrej:** [RabbitMQ in format logov](https://github.com/delimanchev/FitTrack/issues/29), [logging v gatewayu, User, Exercise in Workout](https://github.com/delimanchev/FitTrack/issues/30), [storitev Logs](https://github.com/delimanchev/FitTrack/issues/31)
- **Anastasija:** [logging v Nutrition in Goals](https://github.com/delimanchev/FitTrack/issues/32), [logging v Progress](https://github.com/delimanchev/FitTrack/issues/33), [končni preizkus in demonstracija](https://github.com/delimanchev/FitTrack/issues/34)

## RabbitMQ

| Kaj | Vrednost |
| --- | --- |
| Povezava | spremenljivka `RABBITMQ_URL`, v `compose.yaml` jo že dobi vseh šest storitev |
| Exchange | `fittrack.logs` (direct, durable) |
| Routing key | `log` |
| Vrsta | `fittrack.logging` (durable) |
| Management vmesnik | `http://localhost:15672`, uporabnik in geslo sta `RABBITMQ_USER` in `RABBITMQ_PASSWORD` |

Uporabnika, exchange, vrsto in povezavo med njima ustvari RabbitMQ ob zagonu iz `compose.yaml`. Storitvam jih ni treba ustvarjati, samo objavijo sporočilo. Sporočila so trajna (`delivery_mode` 2) in imajo `content_type` `application/json`.

Storitve ne čakajo na RabbitMQ. Če ni dosegljiv, log ostane v konzoli, zahteva uporabnika pa se izvede normalno. Storitve hranijo največ 1000 čakajočih logov v pomnilniku in jih po ponovni povezavi pošljejo naprej. Ob daljšem izpadu se najstarejši logi zavržejo; pomnilniška vrsta se ob ponovnem zagonu storitve izgubi.

## Format loga

Sporočilo v vrsti je JSON. Vsa polja so obvezna.

```json
{
  "timestamp": "2026-12-13T16:26:04.797Z",
  "type": "INFO",
  "url": "http://workout:8080/api/workouts/3/exercises",
  "correlationId": "0b8f5c1e-6f0e-4a53-9d0c-3f6f1c1f7a52",
  "application": "workout",
  "message": "POST 201 (35 ms)"
}
```

| Polje | Opis |
| --- | --- |
| `timestamp` | čas v UTC z milisekundami, ISO 8601 |
| `type` | `INFO`, `WARN` za odgovore 4xx, `ERROR` za odgovore 5xx |
| `url` | celoten URL zahteve, kot ga vidi storitev |
| `correlationId` | vrednost iz glave `X-Correlation-Id` |
| `application` | `user`, `exercise`, `workout`, `nutrition`, `progress` ali `goals` |
| `message` | metoda, status in trajanje, pri napaki tudi kratek opis |

V konzoli je isti log v eni vrstici:

```text
<timestamp> <LogType> <URL> Correlation: <correlationId> [<imeAplikacije>] - <sporočilo>
2026-12-13 16:26:04,797 INFO http://workout:8080/api/workouts/3/exercises Correlation: 0b8f5c1e-6f0e-4a53-9d0c-3f6f1c1f7a52 [workout] - POST 201 (35 ms)
```

Če klic druge storitve ne uspe (nedosegljiva storitev ali potek časa), klicatelj svoj odgovor `503` zapiše kot `ERROR`. User, Exercise in Workout zapišejo še dodaten log `ERROR` z URL-jem klicane storitve, npr. `GET failed: HttpRequestException`.

V loge ne zapisujemo gesel, žetonov JWT, vrednosti `X-Service-Token` in vsebine zahtev.

## Correlation ID

1. Gateway vsaki zahtevi brez glave `X-Correlation-Id` dodeli nov UUID in ga pošlje naprej.
2. Storitev glavo prebere, jo uporabi v logih in vrne v odgovoru. Če glave ni ali ni veljavna, ustvari nov UUID. Veljavna vrednost ima največ 64 znakov: črke, številke in `-`.
3. Ob klicu druge storitve pošlje isto vrednost naprej. Tako imajo vsi logi ene uporabnikove zahteve isti correlation ID.

## Storitev Logs

Storitev teče na `http://localhost:8081`. Klici potrebujejo JWT z vlogo `ADMIN`, primeri so v [README storitve](../services/logs/README.md).

| Klic | Kaj naredi |
| --- | --- |
| `POST /logs` | prenese vse čakajoče loge iz vrste v bazo `logs_db` |
| `GET /logs/{datumOd}/{datumDo}` | vrne loge med datumoma, oba dneva sta vključena |
| `DELETE /logs` | izbriše vse loge iz baze |

Svojih zahtev storitev Logs ne pošilja v vrsto, sicer ta po prenosu ne bi bila nikoli prazna.

## Demonstracija

1. Zaženemo sistem z `docker compose --env-file .env.example up --build -d`.
2. Prijavimo se kot uporabnik in pripravimo zaključen trening ter tedenski cilj. Vmesnik RabbitMQ je na `http://localhost:15672`.
3. Zahtevamo tedenski cilj z glavo `X-Correlation-Id: demo-123`. V odgovorih Goals in v logu Workout mora biti isti ID.
4. Prijavimo se kot administrator in pokličemo `POST /logs`, da se sporočila prenesejo v `logs_db`.
5. Z `GET /logs/{datumOd}/{datumDo}` preverimo loge za današnji datum, nato z `DELETE /logs` počistimo shranjene loge.
6. Celoten ponovljiv preizkus zaženemo z `python tests/e2e_compose.py`. Skripta preveri loge vseh šestih storitev in vse tri klice storitve Logs.
