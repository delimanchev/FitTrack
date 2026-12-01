import { useState } from 'react';
import { ErrorMessage, ResourceState, formatNumber, useAction, useResource } from './ui.jsx';

const labels = {
  weight: 'Ciljna teža',
  weekly_workouts: 'Tedenski treningi',
};

export function Goals({ api }) {
  const [editor, setEditor] = useState(null);
  const goals = useResource(api, '/api/goals');
  const action = useAction();

  function saveGoal(body) {
    action.run(async () => {
      await api(editor.id ? `/api/goals/${editor.id}` : '/api/goals', {
        method: editor.id ? 'PUT' : 'POST',
        body,
      });
      setEditor(null);
      goals.refresh();
    });
  }

  function deleteGoal(goal) {
    if (!window.confirm(`Izbrišem cilj »${labels[goal.goalType]}«?`)) return;
    action.run(async () => {
      await api(`/api/goals/${goal.id}`, { method: 'DELETE' });
      setEditor(null);
      goals.refresh();
    });
  }

  return (
    <>
      <div className="page-heading">
        <h1>Osebni cilji</h1>
        <div className="actions">
          <button type="button" className="button secondary" onClick={goals.refresh} disabled={goals.loading}>Osveži napredek</button>
          <button type="button" className="button primary" onClick={() => setEditor({})} disabled={action.busy}>Nov cilj</button>
        </div>
      </div>
      <ErrorMessage message={action.error} />
      {editor && <GoalForm key={editor.id ?? 'new'} goal={editor} busy={action.busy} onSave={saveGoal} onCancel={() => setEditor(null)} />}
      <ResourceState resource={goals} empty="Nimaš še nobenega cilja." />
      <div className="goal-grid">
        {goals.data?.map((goal) => (
          <GoalCard key={goal.id} goal={goal} api={api} busy={action.busy} onEdit={setEditor} onDelete={deleteGoal} />
        ))}
      </div>
    </>
  );
}

function GoalForm({ goal, busy, onSave, onCancel }) {
  const [type, setType] = useState(goal.goalType ?? 'weight');
  const isWeight = type === 'weight';
  const unit = isWeight ? 'kg' : 'treningi';
  function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = { goalType: type, target: Number(form.get('target')) };
    if (isWeight) body.startWeightKg = Number(form.get('startWeightKg'));
    onSave(body);
  }
  return (
    <form className="panel editor" onSubmit={submit}>
      <h2>{goal.id ? 'Uredi cilj' : 'Nov cilj'}</h2>
      <div className="fields">
        <label>Vrsta cilja
          <select value={type} onChange={(event) => setType(event.target.value)} disabled={busy} autoFocus>
            {Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        {isWeight && <label>Začetna teža (kg)
          <input name="startWeightKg" type="number" defaultValue={goal.startWeightKg ?? ''} min="0.001" max="1000" step="any" required />
        </label>}
        <label>Cilj ({unit})
          <input key={type} name="target" type="number" defaultValue={goal.goalType === type ? goal.target : ''}
            min={isWeight ? '0.001' : '1'} max="1000" step={isWeight ? 'any' : '1'} required />
        </label>
      </div>
      <div className="actions">
        <button type="submit" className="button primary" disabled={busy}>Shrani cilj</button>
        <button type="button" className="button secondary" onClick={onCancel} disabled={busy}>Prekliči</button>
      </div>
    </form>
  );
}

function GoalCard({ goal, api, busy, onEdit, onDelete }) {
  const status = useResource(api, `/api/goals/${goal.id}/status`);
  const isWeight = goal.goalType === 'weight';
  const label = labels[goal.goalType];
  return (
    <article className="panel goal">
      <h2>{label}</h2>
      <p className="goal-target">{formatNumber(goal.target)} <small>{isWeight ? 'kg' : 'na teden'}</small></p>
      <ResourceState resource={status} />
      {status.data && (
        status.data.percent === null
          ? <p className="notice">Za izračun najprej dodaj meritev teže.</p>
          : <div className="goal-status">
              <p>{isWeight
                ? `Zadnja teža ${formatNumber(status.data.weightKg)} kg`
                : `Zaključeni treningi: ${status.data.completed} od ${status.data.target}`}</p>
              <div className="progress-row">
                <progress value={status.data.percent} max="100" aria-label={`Napredek pri cilju ${label}`} />
                <strong>{formatNumber(status.data.percent)} %</strong>
              </div>
            </div>
      )}
      <div className="actions">
        <button type="button" className="button secondary" onClick={() => onEdit(goal)} disabled={busy}>Uredi cilj</button>
        <button type="button" className="button danger" onClick={() => onDelete(goal)} disabled={busy}>Izbriši cilj</button>
      </div>
    </article>
  );
}
