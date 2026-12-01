# FitTrack frontend

React zasloni za dnevnik obrokov, zgodovino tehtanja in osebne cilje.

## Lokalni zagon

Z Node.js 24 iz mape `frontend`

```powershell
npm ci
$env:FITTRACK_GATEWAY_URL = 'http://localhost:8080'
npm run dev
```

Vite preusmeri zahteve `/api/*` na naslov gatewaya. `npm run build` ustvari `dist`. Pri objavi mora isti spletni naslov usmerjati tudi `/api/*` na gateway.

## Priklop na skupni frontend

`Nutrition`, `Progress` in `Goals` iz `src/` dobijo skupni API odjemalec prek lastnosti `api`. `createApi` nastavi glavo Bearer in vrne JSON. Obstoječi vstopni `main.jsx` prebere žeton iz `sessionStorage` pod ključem `fittrack.accessToken`. Pri povezavi s skupno prijavo se isti odjemalec poveže z njenim virom žetona.

Pri lokalnem preizkusu lahko brskalnik pod tem ključem dobi veljaven testni žeton iz User Service in stran ponovno naloži.

Po vnosu tehtanja ponovno odpremo **Cilji**, kjer zaslon prebere svež status. **Osveži napredek** ponovno pridobi tudi tedensko število zaključenih treningov.
