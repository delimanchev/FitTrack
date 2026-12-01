import { useState } from 'react';
import { ErrorMessage, ResourceState, formatDate, formatNumber, today, useAction, useResource } from './ui.jsx';

const pageSize = 20;

export function Progress({ api }) {
  const [offset, setOffset] = useState(0);
  const [editor, setEditor] = useState(null);
  const history = useResource(api, `/api/progress?limit=${pageSize}&offset=${offset}`);
  const action = useAction();

  function saveWeight(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = { weightKg: Number(form.get('weightKg')), measuredAt: form.get('measuredAt') };
    action.run(async () => {
      await api(editor.id ? `/api/progress/${editor.id}` : '/api/progress', {
        method: editor.id ? 'PUT' : 'POST',
        body,
      });
      setEditor(null);
      setOffset(0);
      history.refresh();
    });
  }

  function deleteWeight(weight) {
    if (!window.confirm(`Izbrišem meritev z dne ${formatDate(weight.measuredAt)}?`)) return;
    action.run(async () => {
      await api(`/api/progress/${weight.id}`, { method: 'DELETE' });
      setEditor(null);
      if (history.data.length === 1 && offset > 0) setOffset(offset - pageSize);
      history.refresh();
    });
  }

  return (
    <>
      <div className="page-heading">
        <h1>Telesna teža</h1>
        <button type="button" className="button primary"
          onClick={() => setEditor({ measuredAt: today() })} disabled={action.busy}>Nova meritev</button>
      </div>
      <ErrorMessage message={action.error} />
      {editor && (
        <form className="panel editor" key={editor.id ?? 'new'} onSubmit={saveWeight}>
          <h2>{editor.id ? 'Uredi meritev' : 'Nova meritev'}</h2>
          <div className="fields">
            <label>Teža (kg)
              <input name="weightKg" type="number" defaultValue={editor.weightKg} min="0.001" max="1000" step="any" required autoFocus />
            </label>
            <label>Datum meritve<input name="measuredAt" type="date" defaultValue={editor.measuredAt} required /></label>
          </div>
          <div className="actions">
            <button type="submit" className="button primary" disabled={action.busy}>Shrani meritev</button>
            <button type="button" className="button secondary" onClick={() => setEditor(null)} disabled={action.busy}>Prekliči</button>
          </div>
        </form>
      )}
      <section className="panel">
        <h2>Zgodovina tehtanja</h2>
        <ResourceState resource={history} empty={offset === 0 ? 'Prve meritve še ni.' : 'Na tej strani ni meritev.'} />
        <ul className="rows">
          {history.data?.map((weight) => (
            <li key={weight.id}>
              <div>
                <strong>{formatNumber(weight.weightKg)} kg</strong>
                <p className="muted"><time dateTime={weight.measuredAt}>{formatDate(weight.measuredAt)}</time></p>
              </div>
              <div className="actions">
                <button type="button" className="button secondary" onClick={() => setEditor(weight)} disabled={action.busy}>Uredi meritev</button>
                <button type="button" className="button danger" onClick={() => deleteWeight(weight)} disabled={action.busy}>Izbriši meritev</button>
              </div>
            </li>
          ))}
        </ul>
        {(offset > 0 || history.data?.length === pageSize) && (
          <div className="actions pager">
            <button className="button secondary" type="button" disabled={offset === 0 || history.loading}
              onClick={() => setOffset(offset - pageSize)}>Novejše meritve</button>
            <button className="button secondary" type="button" disabled={history.data?.length !== pageSize}
              onClick={() => setOffset(offset + pageSize)}>Starejše meritve</button>
          </div>
        )}
      </section>
    </>
  );
}
