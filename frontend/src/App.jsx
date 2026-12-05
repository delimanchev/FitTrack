import { useEffect, useMemo, useState } from 'react';
import { createApi } from './api.js';
import { Auth } from './Auth.jsx';
import { Workouts } from './Workouts.jsx';
import { Exercises } from './Exercises.jsx';
import { Nutrition } from './Nutrition.jsx';
import { Progress } from './Progress.jsx';
import { Goals } from './Goals.jsx';
import { Profile } from './Profile.jsx';
import { Toaster, toast, tokenPayload } from './toast.jsx';
import './styles.css';

const tokenKey = 'fittrack.accessToken';

const screens = {
  treningi: { label: 'Treningi', Component: Workouts },
  vaje: { label: 'Vaje', Component: Exercises },
  prehrana: { label: 'Prehrana', Component: Nutrition },
  napredek: { label: 'Napredek', Component: Progress },
  cilji: { label: 'Cilji', Component: Goals },
  profil: { label: 'Profil', Component: Profile },
};

function isExpired(token) {
  const exp = tokenPayload(token)?.exp;
  return typeof exp === 'number' && exp * 1000 <= Date.now();
}

function currentScreen() {
  const name = window.location.hash.slice(1);
  return Object.hasOwn(screens, name) ? name : 'treningi';
}

export function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem(tokenKey));
  const [screen, setScreen] = useState(currentScreen);

  useEffect(() => {
    const updateScreen = () => setScreen(currentScreen());
    window.addEventListener('hashchange', updateScreen);
    return () => window.removeEventListener('hashchange', updateScreen);
  }, []);

  function login(accessToken) {
    sessionStorage.setItem(tokenKey, accessToken);
    setToken(accessToken);
    const name = tokenPayload(accessToken)?.name;
    toast(name ? `Pozdravljen, ${name}!` : 'Prijava je uspela.', 'success');
  }

  function logout() {
    sessionStorage.removeItem(tokenKey);
    setToken(null);
  }

  // A service answered 401 or the token ran out: tell the user why and go back to login.
  function endSession() {
    const current = sessionStorage.getItem(tokenKey);
    if (!current) return;
    toast(isExpired(current)
      ? 'Prijava je potekla. Prijavi se znova.'
      : 'Žeton ni veljaven. Prijavi se znova.', 'error');
    logout();
  }

  // Log out at the moment the token expires, not only on the next request.
  useEffect(() => {
    const exp = tokenPayload(token)?.exp;
    if (typeof exp !== 'number') return;
    const timer = setTimeout(endSession, Math.max(0, exp * 1000 - Date.now()));
    return () => clearTimeout(timer);
  }, [token]);

  // One API client for every screen. It sends the token and ends the session when the token stops working.
  const api = useMemo(() => createApi(() => sessionStorage.getItem(tokenKey), endSession), []);

  if (!token) return <><Toaster /><Auth api={api} onLogin={login} /></>;

  const { Component } = screens[screen];
  return (
    <>
      <Toaster />
      <header className="app-header">
        <div className="frame header-content">
          <a className="brand" href="#treningi">Fit<span>Track</span></a>
          <nav aria-label="Glavna navigacija">
            {Object.entries(screens).map(([id, { label }]) => (
              <a key={id} href={`#${id}`} aria-current={screen === id ? 'page' : undefined}>{label}</a>
            ))}
          </nav>
        </div>
      </header>
      <main className="frame content">
        <Component api={api} onLogout={logout} />
      </main>
    </>
  );
}
