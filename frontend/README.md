# FitTrack frontend

React + Vite frontend za FitTrack: prijava in registracija, profil z nastavitvami, katalog vaj, sestava in zaključek treningov, dnevnik obrokov, zgodovina tehtanja in osebni cilji.

## Lokalni zagon

Z Node.js 24 iz mape `frontend`

```powershell
npm ci
$env:FITTRACK_GATEWAY_URL = 'http://localhost:8080'
npm run dev
```

Vite preusmeri zahteve `/api/*` na naslov gatewaya. `npm run build` ustvari `dist`. Pri objavi mora isti spletni naslov usmerjati tudi `/api/*` na gateway.

## Prijava in skupni API odjemalec

`App.jsx` prikaže prijavo, dokler uporabnik nima žetona. Registracija in prijava vrneta `accessToken`, ki ga aplikacija shrani v `sessionStorage` pod ključem `fittrack.accessToken`. Vsi zasloni (`Workouts`, `Exercises`, `Profile`, `Nutrition`, `Progress`, `Goals`) dobijo isti odjemalec prek lastnosti `api`. `createApi` doda glavo `Authorization: Bearer …`. Če zahteva z žetonom vrne `401` (potekel žeton ali izbrisan račun), aplikacija uporabnika odjavi.

Po vnosu tehtanja ponovno odpremo **Cilji**, kjer zaslon prebere svež status. **Osveži napredek** ponovno pridobi tudi tedensko število zaključenih treningov. Ocena porabe energije v katalogu vaj potrebuje vsaj eno tehtanje.

V Compose se frontend zgradi v Docker sliki in ga streže nginx na `http://localhost:5173`. nginx pošilja `/api/*` na gateway.
