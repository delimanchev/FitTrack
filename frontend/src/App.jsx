import { useEffect, useMemo, useState } from 'react';
import { createApi } from './api.js';
import { Auth } from './Auth.jsx';
import { Workouts } from './Workouts.jsx';
import { Exercises } from './Exercises.jsx';
import { Nutrition } from './Nutrition.jsx';
import { Progress } from './Progress.jsx';
import { Goals } from './Goals.jsx';
import { Profile } from './Profile.jsx';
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
  }

  function logout() {
    sessionStorage.removeItem(tokenKey);
    setToken(null);
  }

  // One API client for every screen. It sends the token and logs out when the token stops working.
  const api = useMemo(() => createApi(() => sessionStorage.getItem(tokenKey), logout), []);

  if (!token) return <Auth api={api} onLogin={login} />;

  const { Component } = screens[screen];
  return (
    <>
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
