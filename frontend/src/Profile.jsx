import { useState } from 'react';
import { ErrorMessage, ResourceState, formatDate, today, useAction, useResource } from './ui.jsx';

export function Profile({ api, onLogout }) {
  const profile = useResource(api, '/api/users/me');
  const preferences = useResource(api, '/api/users/me/preferences');
  const overview = useResource(api, `/api/users/me/overview?date=${today()}`);
  const [editing, setEditing] = useState(false);
  const action = useAction();

  function saveProfile(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      displayName: form.get('displayName'),
      heightCm: form.get('heightCm') ? Number(form.get('heightCm')) : null,
      birthDate: form.get('birthDate') || null,
    };
    action.run(async () => {
      await api('/api/users/me', { method: 'PUT', body });
      setEditing(false);
      profile.refresh();
      overview.refresh();
    });
  }

  function savePreferences(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      units: form.get('units'),
      language: form.get('language'),
      reminderEmails: form.get('reminderEmails') === 'on',
    };
    action.run(async () => {
      await api('/api/users/me/preferences', { method: 'PUT', body });
      preferences.refresh();
    });
  }

  function resetPreferences() {
    action.run(async () => {
      await api('/api/users/me/preferences', { method: 'DELETE' });
      preferences.refresh();
    });
  }

  function deleteAccount() {
    if (!window.confirm('Res izbrišem račun? Prijava s tem računom potem ne bo več mogoča.')) return;
    action.run(async () => {
      await api('/api/users/me', { method: 'DELETE' });
      onLogout();
    });
  }

  const me = profile.data;
  return (
    <>
      <div className="page-heading">
        <h1>Profil</h1>
        <button type="button" className="button secondary" onClick={onLogout}>Odjava</button>
      </div>
      <ErrorMessage message={action.error} />

      <section className="panel stack">
        <h2>Danes</h2>
        <ResourceState resource={overview} />
        {overview.data && (
          <p>Število današnjih obrokov: <strong>{overview.data.mealsToday}</strong></p>
        )}
      </section>

      <section className="panel stack">
        <div className="section-heading">
          <h2>Osnovni podatki</h2>
          {me && !editing && (
            <button type="button" className="button secondary" onClick={() => setEditing(true)}>Uredi profil</button>
          )}
        </div>
        <ResourceState resource={profile} />
        {me && !editing && (
          <dl className="details">
            <div><dt>Ime</dt><dd>{me.displayName}</dd></div>
            <div><dt>E-pošta</dt><dd>{me.email}</dd></div>
            <div><dt>Višina</dt><dd>{me.heightCm ? `${me.heightCm} cm` : '–'}</dd></div>
            <div><dt>Rojstni datum</dt><dd>{me.birthDate ? formatDate(me.birthDate) : '–'}</dd></div>
            <div><dt>Vloga</dt><dd>{me.role}</dd></div>
          </dl>
        )}
        {me && editing && (
          <form className="editor" onSubmit={saveProfile}>
            <div className="fields">
              <label>Ime<input name="displayName" defaultValue={me.displayName} maxLength="100" required autoFocus /></label>
              <label>Višina (cm)<input name="heightCm" type="number" min="50" max="260" defaultValue={me.heightCm ?? ''} /></label>
              <label>Rojstni datum<input name="birthDate" type="date" defaultValue={me.birthDate ?? ''} /></label>
            </div>
            <div className="actions">
              <button type="submit" className="button primary" disabled={action.busy}>Shrani profil</button>
              <button type="button" className="button secondary" onClick={() => setEditing(false)} disabled={action.busy}>Prekliči</button>
            </div>
          </form>
        )}
      </section>

      <section className="panel stack">
        <h2>Nastavitve</h2>
        <ResourceState resource={preferences} />
        {preferences.data && (
          <form className="editor" key={JSON.stringify(preferences.data)} onSubmit={savePreferences}>
            <div className="fields">
              <label>Enote
                <select name="units" defaultValue={preferences.data.units}>
                  <option value="metric">Metrične (kg, cm)</option>
                  <option value="imperial">Imperialne (lb, in)</option>
                </select>
              </label>
              <label>Jezik
                <select name="language" defaultValue={preferences.data.language}>
                  <option value="sl">Slovenščina</option>
                  <option value="en">English</option>
                </select>
              </label>
            </div>
            <label className="checkbox">
              <input name="reminderEmails" type="checkbox" defaultChecked={preferences.data.reminderEmails} />
              Opomniki po e-pošti
            </label>
            <div className="actions">
              <button type="submit" className="button primary" disabled={action.busy}>Shrani nastavitve</button>
              <button type="button" className="button secondary" onClick={resetPreferences} disabled={action.busy}>Ponastavi</button>
            </div>
          </form>
        )}
      </section>

      <section className="panel stack">
        <h2>Račun</h2>
        <div className="actions">
          <button type="button" className="button danger" onClick={deleteAccount} disabled={action.busy}>Izbriši račun</button>
        </div>
      </section>
    </>
  );
}
