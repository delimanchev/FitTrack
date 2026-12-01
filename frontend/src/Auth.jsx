import { useState } from 'react';
import { ErrorMessage, useAction } from './ui.jsx';

// Login and registration. Both return an access token that the shared API client uses.
export function Auth({ api, onLogin }) {
  const [mode, setMode] = useState('login');
  const action = useAction();
  const registering = mode === 'register';

  function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = { email: form.get('email'), password: form.get('password') };
    if (registering) body.displayName = form.get('displayName');
    action.run(async () => {
      const result = await api(registering ? '/api/auth/register' : '/api/auth/login', { method: 'POST', body });
      onLogin(result.accessToken);
    });
  }

  return (
    <main className="frame content auth">
      <a className="brand" href="#">Fit<span>Track</span></a>
      <form className="panel editor" key={mode} onSubmit={submit}>
        <h1>{registering ? 'Registracija' : 'Prijava'}</h1>
        <ErrorMessage message={action.error} />
        {registering && (
          <label>Ime<input name="displayName" maxLength="100" required autoFocus /></label>
        )}
        <label>E-pošta<input name="email" type="email" autoComplete="email" required autoFocus={!registering} /></label>
        <label>Geslo
          <input name="password" type="password" minLength={registering ? 8 : undefined} maxLength="128"
            autoComplete={registering ? 'new-password' : 'current-password'} required />
        </label>
        {registering && <p className="muted">Geslo naj ima vsaj 8 znakov.</p>}
        <div className="actions">
          <button type="submit" className="button primary" disabled={action.busy}>
            {registering ? 'Ustvari račun' : 'Prijava'}
          </button>
          <button type="button" className="button secondary" disabled={action.busy}
            onClick={() => setMode(registering ? 'login' : 'register')}>
            {registering ? 'Že imam račun' : 'Nov račun'}
          </button>
        </div>
      </form>
    </main>
  );
}
