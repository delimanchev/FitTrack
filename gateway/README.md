# API Gateway

YARP (ASP.NET Core) posreduje javne poti `/api/*` ustreznim mikrostoritvam v omrežju Compose. Poti in naslovi storitev so v [`appsettings.json`](appsettings.json).

| Pot | Storitev |
| --- | --- |
| `/api/auth/*`, `/api/users/*` | `user:8080` |
| `/api/exercises/*`, `/api/muscle-groups/*` | `exercise:8080` |
| `/api/workouts/*` | `workout:8080` |
| `/api/meals/*` | `nutrition:8000` |
| `/api/progress/*` | `progress:8000` |
| `/api/goals/*` | `goals:8000` |

Gateway glave `Authorization` ne spreminja. Vsaka storitev sama preveri JWT. Interne poti (`/users/{id}`, `/exercises/{id}`, `/meals/summary`, `/progress/latest`, `/workouts/completed`) v gatewayu nimajo poti in vrnejo `404`, zato so dosegljive le v omrežju Compose. Tam jih ščitijo storitvene poverilnice `X-Service-Token`.

Zahtevi brez veljavne glave `X-Correlation-Id` gateway dodeli nov UUID, ga pošlje storitvi in vrne v odgovoru. Storitve ga zapišejo v svoje [loge](../docs/naloga-4.md).

Naslov storitve lahko zamenjamo z okoljsko spremenljivko, npr. `ReverseProxy__Clusters__user__Destinations__main__Address=http://localhost:5297`. Vsebnik posluša na vratih `8080`, `GET /health` pa vrne stanje gatewaya.
