# Naloga 2 – Razvoj osnovne verzije mikrostoritev

[FitTrack](../README.md) · [Kanban](https://github.com/users/delimanchev/projects/6/views/2) · [Uskladitev pogodb](https://github.com/delimanchev/FitTrack/issues/1)

## Načrt dela

Načrt za Nalogo 1 je za vse zaledne storitve predvidel ASP.NET Core. Za Nalogo 2 uporabljamo tri ogrodja. Andrejeve storitve uporabljajo ASP.NET Core Web API, Nutrition in Goals uporabljata FastAPI, Progress pa NestJS.

- **Andrej** poleg svojih storitev pripravi [Docker Compose](https://github.com/delimanchev/FitTrack/issues/2), [API Gateway](https://github.com/delimanchev/FitTrack/issues/9) in [frontend za prijavo in treninge](https://github.com/delimanchev/FitTrack/issues/10).
- **Anastasija** poleg svojih storitev pripravi [frontend za prehrano, napredek in cilje](https://github.com/delimanchev/FitTrack/issues/12) in vodi [integracijsko testiranje](https://github.com/delimanchev/FitTrack/issues/11).
- Skupaj uskladiva API pogodbe, avtentikacijo in časovne intervale ter pripraviva [demonstracijo in oddajo](https://github.com/delimanchev/FitTrack/issues/13).

[Matrika REST API](../README.md#rest-api) določa dve operaciji vsake zahtevane metode na storitev. Klici User → Nutrition, Exercise → Progress in Workout → Progress dopolnjujejo pet klicev iz Naloge 1. Vsaka storitev tako sama kliče vsaj eno storitev drugega člana.

## Preverjanje pred oddajo

V svežem klonu iz korena projekta zaženeva spodnje ukaze. Nato odpreva [FitTrack](http://localhost:5173).

```powershell
git clone https://github.com/delimanchev/FitTrack.git
cd FitTrack
docker compose --env-file .env.example up --build -d
docker compose --env-file .env.example ps
python tests/e2e_compose.py
```

Pri `ps` preveriva šest mikrostoritev in šest ločenih vsebnikov PostgreSQL. Gateway in frontend sta dodatna vsebnika. Vsaka mikrostoritev ima svoj Dockerfile, migracije in [dokument OpenAPI](../README.md#openapi).

Integracijski preizkus pokrije najmanj dve operaciji GET, POST, PUT in DELETE pri vsaki storitvi. Uspešne zahteve primerja z metodami, potmi in statusi v šestih dokumentih OpenAPI. Preveri tudi vseh osem internih klicev, nedovoljen dostop do tujih podatkov, nedovoljen interni klic, izpad odvisnosti in ohranitev podatkov po ponovnem zagonu. Potekle žetone preverjajo testi posameznih storitev.

## Demonstracija

1. **Andrej** ustvari nov račun in pokaže profil. V katalogu poišče počep, ustvari trening in vanj doda izbrano vajo. Workout vajo preveri pri Exercise.
2. **Anastasija** v zavihku **Napredek** vnese današnjo težo 85 kg. **Andrej** zaključi trening. Workout ob zaključku prebere zadnjo težo iz Progress.
3. **Anastasija** v **Prehrani** doda današnji obrok in postavko z energijsko vrednostjo. V **Profilu** pokažeta en današnji obrok, ki ga User pridobi iz Nutrition.
4. **Anastasija** v **Ciljih** ustvari cilj 4 treningov na teden in cilj teže 80 kg z začetno težo 90 kg. Pri svežem računu sta rezultata 1 od 4 oziroma 25 % in 50 %. Goals podatke pridobi iz Workout in Progress.

## Oddaja

Rok je dva tedna po predstavitvi. Točen datum in način oddaje preveriva pri Nalogi 2 v eŠtudiju. Pred oddajo Andrej ponovi integracijski preizkus, skupaj pa ponoviva demonstracijo.
