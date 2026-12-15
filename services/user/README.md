# User

ASP.NET Core storitev za račune, prijavo z JWT, profil in uporabniške nastavitve. Uporabniki so v tabeli `users`, nastavitve pa v `user_preferences`. Manjkajoča vrstica nastavitev pomeni privzete nastavitve.

## API

| Metoda | Pot |
| --- | --- |
| POST | `/api/auth/register` · `/api/auth/login` |
| GET, PUT, PATCH, DELETE | `/api/users/me` |
| GET, PUT, DELETE | `/api/users/me/preferences` |
| GET | `/api/users/me/overview` |
| GET | `/users/{userId}` (interno) |

`POST /api/auth/register` sprejme `{"email": "ana@primer.si", "password": "geslo1234", "displayName": "Ana"}` in vrne `201`. Registracija in prijava vrneta `accessToken`, `tokenType`, `expiresIn` in `user`. Javna registracija vedno dodeli vlogo `USER`. Gesla se zgoščujejo s `PasswordHasher` iz ASP.NET Core Identity (PBKDF2). E-pošta je unikatna in shranjena z malimi črkami. Ponovljena registracija vrne `409`, napačna prijava pa `401`.

`PUT /api/users/me` zamenja `displayName`, `heightCm` in `birthDate`. `PATCH` spremeni le podana polja. Nastavitve imajo `units` (`metric`, `imperial`), `language` (`sl`, `en`) in `reminderEmails`. `DELETE /api/users/me/preferences` ponastavi privzete nastavitve.

`DELETE /api/users/me` izbriše račun in nastavitve. Nova prijava potem ni mogoča. Že izdan žeton pri User takoj vrne `401`. Drugje velja do izteka, vendar Nutrition in Progress za izbrisanega uporabnika dobita `404` in ne zapišeta podatkov.

### JWT

HS256 s ključem najmanj 32 bajtov. Žeton vsebuje `sub` (ID uporabnika kot niz), `role`, `email`, `iss`, `aud` in `exp`. Privzeta veljavnost je 60 minut.

### Klici med storitvami

- Nutrition in Progress kličeta `GET /users/{userId}` z glavo `X-Service-Token`. User sprejme ločeni poverilnici za vsako storitev in vrne `200 {"id": ...}` ali `404`. Napačna poverilnica vrne `403`.
- `GET /api/users/me/overview` pokliče Nutrition na `/meals/summary?date=YYYY-MM-DD` z glavama `X-Service-Token` in `X-User-Id` ter vrne `mealsToday` iz `meal_count`. Odjemalec lahko pošlje svoj lokalni datum v `?date=YYYY-MM-DD`, ker Nutrition shranjuje obroke po koledarskem datumu uporabnika. Brez parametra se uporabi današnji datum po UTC. Klic ima časovno omejitev 2 s. Če Nutrition ni dosegljiv, User vrne `503`.

## Zagon

| Spremenljivka | Vrednost |
| --- | --- |
| `DATABASE_URL` | Povezava do lastne baze `user_db`, npr. `postgresql://user:geslo@user-db:5432/user_db` |
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` | Nastavitve skupnega JWT |
| `JWT_LIFETIME_MINUTES` | Veljavnost žetona. Privzeto `60`. |
| `NUTRITION_SERVICE_URL` | Osnovni naslov storitve Nutrition |
| `USER_TO_NUTRITION_TOKEN` | Poverilnica za klic User → Nutrition |
| `NUTRITION_TO_USER_TOKEN`, `PROGRESS_TO_USER_TOKEN` | Poverilnici, ki ju User sprejme na interni poti |
| `RABBITMQ_URL` | Povezava do RabbitMQ za loge. Če ni nastavljena, gredo logi samo v konzolo. |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Neobvezno. Ob zagonu ustvari lokalnega administratorja. |

Iz mape `services/user` z .NET 10 SDK in nastavljenimi spremenljivkami

```powershell
dotnet run
```

Ob zagonu se izvedejo migracije iz mape `migrations`. Dokument OpenAPI je na `/openapi.json`, Swagger UI pa na `/docs`. Sliko zgradimo z `docker build -t fittrack-user .`. Vsebnik posluša na vratih `8080`.

## Preizkusi

Preizkusi zaženejo User in nadomestno storitev Nutrition. Uporabijo ločeno PostgreSQL bazo. Potrebujejo le Python 3 brez dodatnih paketov.

```powershell
docker run --rm -d --name fittrack-user-test -p 127.0.0.1:5441:5432 `
  -e POSTGRES_PASSWORD=test -e POSTGRES_DB=user_test postgres:16-alpine
$env:USER_TEST_DATABASE_URL = "postgresql://postgres:test@127.0.0.1:5441/user_test"
try {
    python -m unittest discover -s tests -v
} finally {
    docker stop fittrack-user-test
    Remove-Item Env:USER_TEST_DATABASE_URL
}
```
