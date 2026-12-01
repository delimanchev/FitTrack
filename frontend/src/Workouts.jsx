import { useState } from 'react';
import { ErrorMessage, ResourceState, formatDate, formatNumber, today, useAction, useResource } from './ui.jsx';

const filters = { '': 'Vsi', planned: 'Načrtovani', completed: 'Zaključeni' };

export function Workouts({ api }) {
  const [status, setStatus] = useState('');
  const [selectedId, setSelectedId] = useState(null);
  const [creating, setCreating] = useState(false);
  const workouts = useResource(api, `/api/workouts?limit=50${status ? `&status=${status}` : ''}`);
  const action = useAction();

  function create(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = { name: form.get('name'), plannedFor: form.get('plannedFor') || null, notes: form.get('notes') };
    action.run(async () => {
      const workout = await api('/api/workouts', { method: 'POST', body });
      setCreating(false);
      setSelectedId(workout.id);
      workouts.refresh();
    });
  }

  return (
    <>
      <div className="page-heading">
        <h1>Treningi</h1>
        <button type="button" className="button primary" onClick={() => setCreating(true)} disabled={action.busy}>Nov trening</button>
      </div>
      <ErrorMessage message={action.error} />
      {creating && (
        <form className="panel editor" onSubmit={create}>
          <h2>Nov trening</h2>
          <div className="fields">
            <label>Ime<input name="name" maxLength="100" required autoFocus /></label>
            <label>Načrtovan za<input name="plannedFor" type="date" defaultValue={today()} /></label>
          </div>
          <label>Opombe<input name="notes" maxLength="1000" /></label>
          <div className="actions">
            <button type="submit" className="button primary" disabled={action.busy}>Ustvari trening</button>
            <button type="button" className="button secondary" onClick={() => setCreating(false)} disabled={action.busy}>Prekliči</button>
          </div>
        </form>
      )}
      <div className="split">
        <section className="panel">
          <div className="section-heading">
            <h2>Seznam</h2>
            <select aria-label="Filter treningov" value={status} onChange={(e) => setStatus(e.target.value)} className="compact">
              {Object.entries(filters).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </div>
          <ResourceState resource={workouts} empty="Ni treningov. Ustvari prvega." />
          <ul className="meal-options">
            {workouts.data?.map((workout) => (
              <li key={workout.id}>
                <button type="button" aria-pressed={selectedId === workout.id} onClick={() => setSelectedId(workout.id)}>
                  <strong>{workout.name}</strong>
                  <span className="muted"> · {workout.completedAt ? 'zaključen' : 'načrtovan'} · vaj: {workout.exerciseCount}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
        {selectedId
          ? <WorkoutDetail key={selectedId} api={api} id={selectedId}
              onChange={workouts.refresh} onDeleted={() => { setSelectedId(null); workouts.refresh(); }} />
          : <section className="panel"><p className="notice">Izberi trening ali ustvari novega.</p></section>}
      </div>
    </>
  );
}

function WorkoutDetail({ api, id, onChange, onDeleted }) {
  const workout = useResource(api, `/api/workouts/${id}`);
  const [editingItem, setEditingItem] = useState(null);
  const action = useAction();

  function refresh() {
    workout.refresh();
    onChange();
  }

  function complete() {
    action.run(async () => {
      await api(`/api/workouts/${id}`, { method: 'PATCH', body: { completed: true } });
      refresh();
    });
  }

  function remove() {
    if (!window.confirm(`Izbrišem trening »${workout.data.name}« z vsemi vajami?`)) return;
    action.run(async () => {
      await api(`/api/workouts/${id}`, { method: 'DELETE' });
      onDeleted();
    });
  }

  function saveItem(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      exerciseId: Number(form.get('exerciseId')),
      sets: Number(form.get('sets')),
      reps: Number(form.get('reps')),
      loadKg: form.get('loadKg') ? Number(form.get('loadKg')) : null,
    };
    action.run(async () => {
      await api(editingItem.id ? `/api/workouts/${id}/exercises/${editingItem.id}` : `/api/workouts/${id}/exercises`, {
        method: editingItem.id ? 'PUT' : 'POST', body,
      });
      setEditingItem(null);
      refresh();
    });
  }

  function removeItem(item) {
    action.run(async () => {
      await api(`/api/workouts/${id}/exercises/${item.id}`, { method: 'DELETE' });
      refresh();
    });
  }

  const data = workout.data;
  return (
    <section className="panel">
      <ResourceState resource={workout} />
      {data && (
        <div className="stack">
          <div className="section-heading">
            <div>
              <h2>{data.name}</h2>
              <p className="muted">
                {data.plannedFor && <>Načrtovan za {formatDate(data.plannedFor)}</>}
                {data.completedAt && <> · zaključen {new Date(data.completedAt).toLocaleString('sl-SI')}</>}
                {data.weightKg != null && <> · teža {formatNumber(data.weightKg)} kg</>}
              </p>
              {data.notes && <p className="muted">{data.notes}</p>}
            </div>
            <div className="actions">
              {!data.completedAt && (
                <button type="button" className="button primary" onClick={complete} disabled={action.busy}>Zaključi trening</button>
              )}
              <button type="button" className="button danger" onClick={remove} disabled={action.busy}>Izbriši</button>
            </div>
          </div>
          <ErrorMessage message={action.error} />
          <div className="section-heading">
            <h3>Vaje</h3>
            <button type="button" className="button secondary" onClick={() => setEditingItem({})} disabled={action.busy}>Dodaj vajo</button>
          </div>
          {editingItem && <ItemEditor api={api} item={editingItem} busy={action.busy} onSubmit={saveItem} onCancel={() => setEditingItem(null)} />}
          {data.exercises.length === 0 && !editingItem && <p className="notice">Trening še nima vaj.</p>}
          <ul className="rows">
            {data.exercises.map((item) => (
              <li key={item.id}>
                <div>
                  <strong>{item.exerciseName}</strong>
                  <p className="muted">{item.sets} × {item.reps}{item.loadKg != null && ` · ${formatNumber(item.loadKg)} kg`}</p>
                </div>
                <div className="actions">
                  <button type="button" className="button secondary" onClick={() => setEditingItem(item)} disabled={action.busy}>Uredi</button>
                  <button type="button" className="button danger" onClick={() => removeItem(item)} disabled={action.busy}>Odstrani</button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function ItemEditor({ api, item, busy, onSubmit, onCancel }) {
  const exercises = useResource(api, '/api/exercises?limit=100');
  return (
    <form className="item-editor editor" key={item.id ?? 'new'} onSubmit={onSubmit}>
      <ResourceState resource={exercises} />
      <div className="fields">
        <label>Vaja
          <select name="exerciseId" defaultValue={item.exerciseId ?? ''} required>
            <option value="" disabled>Izberi vajo</option>
            {exercises.data?.map((e) => <option key={e.id} value={e.id}>{e.name} ({e.muscleGroupName})</option>)}
          </select>
        </label>
        <label>Serije<input name="sets" type="number" min="1" max="100" defaultValue={item.sets ?? 3} required /></label>
        <label>Ponovitve<input name="reps" type="number" min="1" max="1000" defaultValue={item.reps ?? 10} required /></label>
        <label>Breme (kg)<input name="loadKg" type="number" min="0" max="10000" step="0.5" defaultValue={item.loadKg ?? ''} /></label>
      </div>
      <div className="actions">
        <button type="submit" className="button primary" disabled={busy}>{item.id ? 'Shrani vajo' : 'Dodaj vajo'}</button>
        <button type="button" className="button secondary" onClick={onCancel} disabled={busy}>Prekliči</button>
      </div>
    </form>
  );
}
