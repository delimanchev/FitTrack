import { useEffect, useState } from 'react';
import { Nutrition } from './Nutrition.jsx';
import { Progress } from './Progress.jsx';
import { Goals } from './Goals.jsx';
import './styles.css';

const screens = {
  prehrana: { label: 'Prehrana', Component: Nutrition },
  napredek: { label: 'Napredek', Component: Progress },
  cilji: { label: 'Cilji', Component: Goals },
};

function currentScreen() {
  const name = window.location.hash.slice(1);
  return Object.hasOwn(screens, name) ? name : 'prehrana';
}

export function WellnessApp({ api }) {
  const [screen, setScreen] = useState(currentScreen);
  useEffect(() => {
    const updateScreen = () => setScreen(currentScreen());
    window.addEventListener('hashchange', updateScreen);
    return () => window.removeEventListener('hashchange', updateScreen);
  }, []);

  const { Component } = screens[screen];
  return (
    <>
      <header className="app-header">
        <div className="frame header-content">
          <a className="brand" href="#prehrana">Fit<span>Track</span></a>
          <nav aria-label="Glavna navigacija">
            {Object.entries(screens).map(([id, { label }]) => (
              <a key={id} href={`#${id}`} aria-current={screen === id ? 'page' : undefined}>
                {label}
              </a>
            ))}
          </nav>
        </div>
      </header>
      <main className="frame content">
        <Component api={api} />
      </main>
    </>
  );
}
