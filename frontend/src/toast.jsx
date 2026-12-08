import { useEffect, useState } from 'react';

// Small toast notifications: toast('…', 'error') shows a message in the corner for a few seconds.
let listener = () => {};
let nextId = 1;

export function toast(message, type = 'info') {
  listener({ id: nextId++, message, type });
}

export function Toaster() {
  const [toasts, setToasts] = useState([]);

  useEffect(() => {
    listener = (item) => {
      // The same message is not shown twice at once (several requests can fail together).
      setToasts((current) => current.some((t) => t.message === item.message) ? current : [...current, item]);
      setTimeout(() => setToasts((current) => current.filter((t) => t.id !== item.id)), 5000);
    };
    return () => { listener = () => {}; };
  }, []);

  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.type}`} role={t.type === 'error' ? 'alert' : 'status'}>
          <span>{t.message}</span>
          <button type="button" aria-label="Zapri"
            onClick={() => setToasts((current) => current.filter((x) => x.id !== t.id))}>×</button>
        </div>
      ))}
    </div>
  );
}

// Reads the JWT payload (sub, name, iat, exp) without verifying it. The services verify the token.
export function tokenPayload(token) {
  try {
    const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return null;
  }
}
