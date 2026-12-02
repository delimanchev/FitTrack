import { useState } from 'react';
import { ErrorMessage, ResourceState, formatNumber, useAction, useResource } from './ui.jsx';

const pageSize = 20;

// Exercise catalog with search, muscle group filter and an energy estimate.
export function Exercises({ api }) {
  const [search, setSearch] = useState('');
  const [groupId, setGroupId] = useState('');
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState(null);
  const groups = useResource(api, '/api/muscle-groups');

  const query = new URLSearchParams({ limit: pageSize, offset });
  if (search.trim()) query.set('search', search.trim());
  if (groupId) query.set('muscleGroupId', groupId);
  const exercises = useResource(api, `/api/exercises?${query}`);

  return (
    <>
      <div className="page-heading"><h1>Katalog vaj</h1></div>
      <div className="split">
        <section className="panel">
          <h2>Iskanje</h2>
          <div className="editor">
            <label>Ime vaje
              <input type="search" value={search} onChange={(e) => { setSearch(e.target.value); setOffset(0); }} />
            </label>
            <label>Mišična skupina
              <select value={groupId} onChange={(e) => { setGroupId(e.target.value); setOffset(0); }}>
                <option value="">Vse skupine</option>
                {groups.data?.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
            </label>
          </div>
        </section>
        <section className="panel">
          <h2>Vaje</h2>
          <ResourceState resource={exercises} empty="Ni vaj, ki bi ustrezale iskanju." />
          <ul className="rows">
            {exercises.data?.map((exercise) => (
              <li key={exercise.id}>
                <div>
                  <strong>{exercise.name}</strong>
                  <p className="muted">{exercise.muscleGroupName} · MET {formatNumber(exercise.met)}</p>
                  {exercise.description && <p className="muted">{exercise.description}</p>}
                </div>
                <button type="button" className="button secondary"
                  onClick={() => setSelected(selected?.id === exercise.id ? null : exercise)}>Ocena porabe</button>
                {selected?.id === exercise.id && <EnergyEstimate api={api} exercise={exercise} />}
              </li>
            ))}
          </ul>
          {(offset > 0 || exercises.data?.length === pageSize) && (
            <div className="actions pager">
              <button className="button secondary" type="button" disabled={offset === 0}
                onClick={() => setOffset(offset - pageSize)}>Prejšnja stran</button>
              <button className="button secondary" type="button" disabled={exercises.data?.length !== pageSize}
                onClick={() => setOffset(offset + pageSize)}>Naslednja stran</button>
            </div>
          )}
        </section>
      </div>
    </>
  );
}

function EnergyEstimate({ api, exercise }) {
  const [result, setResult] = useState(null);
  const action = useAction();

  function estimate(event) {
    event.preventDefault();
    const minutes = new FormData(event.currentTarget).get('minutes');
    action.run(async () => {
      setResult(await api(`/api/exercises/${exercise.id}/energy-estimate?minutes=${minutes}`));
    });
  }

  return (
    <form className="item-editor editor full" onSubmit={estimate}>
      <div className="fields">
        <label>Trajanje (min)<input name="minutes" type="number" min="1" max="600" defaultValue="30" required /></label>
      </div>
      <div className="actions">
        <button type="submit" className="button primary" disabled={action.busy}>Izračunaj</button>
      </div>
      <ErrorMessage message={action.error && `${action.error} Ocena potrebuje vsaj eno tehtanje v zavihku Napredek.`} />
      {result && (
        <p>Približno <strong>{formatNumber(result.kcal)} kcal</strong> pri teži {formatNumber(result.weightKg)} kg.</p>
      )}
    </form>
  );
}
