import { useState } from 'react';
import { ErrorMessage, ResourceState, formatDate, formatNumber, today, useAction, useResource } from './ui.jsx';

const nutrients = [
  ['calories', 'Energija', 'kcal'],
  ['protein', 'Beljakovine', 'g'],
  ['carbs', 'Ogljikovi hidrati', 'g'],
  ['fat', 'Maščobe', 'g'],
];

export function Nutrition({ api }) {
  const [day, setDay] = useState(today);
  const [selectedId, setSelectedId] = useState(null);
  const [editor, setEditor] = useState(null);
  const meals = useResource(api, `/api/meals?date=${encodeURIComponent(day)}`);
  const selected = meals.data?.find((meal) => meal.id === selectedId) ?? meals.data?.[0];
  const action = useAction();

  function saveMeal(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = { name: form.get('name').trim(), meal_date: form.get('meal_date') };
    action.run(async () => {
      const meal = editor.id
        ? await api(`/api/meals/${editor.id}`, { method: 'PUT', body })
        : await api('/api/meals', { method: 'POST', body });
      setEditor(null);
      setDay(meal.meal_date);
      setSelectedId(meal.id);
      meals.refresh();
    });
  }

  function deleteMeal(meal) {
    if (!window.confirm(`Izbrišem obrok »${meal.name}« in njegove postavke?`)) return;
    action.run(async () => {
      await api(`/api/meals/${meal.id}`, { method: 'DELETE' });
      setSelectedId(null);
      setEditor(null);
      meals.refresh();
    });
  }

  return (
    <>
      <div className="page-heading">
        <h1>Dnevnik obrokov</h1>
        <button type="button" className="button primary" onClick={() => setEditor({ meal_date: day })} disabled={action.busy}>Nov obrok</button>
      </div>
      <ErrorMessage message={action.error} />
      {editor && (
        <form className="panel editor" key={editor.id ?? 'new'} onSubmit={saveMeal}>
          <h2>{editor.id ? 'Uredi obrok' : 'Nov obrok'}</h2>
          <div className="fields">
            <label>Ime obroka<input name="name" defaultValue={editor.name} required maxLength={120} pattern=".*\S.*" autoFocus /></label>
            <label>Datum obroka<input name="meal_date" type="date" defaultValue={editor.meal_date} required /></label>
          </div>
          <div className="actions">
            <button type="submit" className="button primary" disabled={action.busy}>Shrani obrok</button>
            <button type="button" className="button secondary" onClick={() => setEditor(null)} disabled={action.busy}>Prekliči</button>
          </div>
        </form>
      )}
      <div className="split">
        <section className="panel meal-list">
          <h2>Obroki</h2>
          <label>Datum
            <input type="date" value={day} onChange={(event) => {
              setDay(event.target.value || today());
              setSelectedId(null);
            }} />
          </label>
          <ResourceState resource={meals} empty="Za ta dan še ni obrokov." />
          {meals.data?.length > 0 && (
            <ul className="meal-options" aria-label="Obroki na izbrani dan">
              {meals.data.map((meal) => (
                <li key={meal.id}>
                  <button type="button" aria-pressed={meal.id === selected?.id} onClick={() => setSelectedId(meal.id)}>
                    {meal.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
        {selected && (
          <MealDetails key={selected.id} api={api} mealId={selected.id} busy={action.busy}
            onEdit={setEditor} onDelete={deleteMeal} />
        )}
      </div>
    </>
  );
}

function MealDetails({ api, mealId, onEdit, onDelete, busy }) {
  const path = `/api/meals/${mealId}`;
  const detail = useResource(api, path);
  const meal = detail.data;
  const [editor, setEditor] = useState(null);
  const action = useAction();

  function saveItem(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = { name: form.get('name').trim(), quantity: Number(form.get('quantity')) };
    for (const [field] of nutrients) body[field] = Number(form.get(field));
    action.run(async () => {
      if (editor.id) {
        await api(`${path}/items/${editor.id}`, { method: 'PUT', body });
      } else {
        await api(`${path}/items`, { method: 'POST', body });
      }
      setEditor(null);
      detail.refresh();
    });
  }

  function deleteItem(item) {
    if (!window.confirm(`Izbrišem postavko »${item.name}«?`)) return;
    action.run(async () => {
      await api(`${path}/items/${item.id}`, { method: 'DELETE' });
      setEditor(null);
      detail.refresh();
    });
  }

  return (
    <section className="panel meal-detail" aria-label="Podrobnosti obroka">
      <ResourceState resource={detail} />
      {meal && (
        <>
          <div className="section-heading">
            <div><h2>{meal.name}</h2><p className="muted">{formatDate(meal.meal_date)}</p></div>
            <div className="actions">
              <button type="button" className="button secondary" onClick={() => onEdit(meal)} disabled={busy}>Uredi obrok</button>
              <button type="button" className="button danger" onClick={() => onDelete(meal)} disabled={busy}>Izbriši obrok</button>
            </div>
          </div>
          <dl className="totals">
            {nutrients.map(([field, label, unit]) => (
              <div key={field}><dt>{label}</dt><dd>{formatNumber(meal.totals[field])} <small>{unit}</small></dd></div>
            ))}
          </dl>
          <div className="section-heading">
            <h3>Postavke obroka</h3>
            <button type="button" className="button secondary" onClick={() => setEditor({})} disabled={action.busy}>Dodaj postavko</button>
          </div>
          <ErrorMessage message={action.error} />
          {editor && (
            <form className="item-editor editor" onSubmit={saveItem} key={editor.id ?? 'new'}>
              <h3>{editor.id ? 'Uredi postavko' : 'Nova postavka'}</h3>
              <div className="fields">
                <label>Ime postavke<input name="name" defaultValue={editor.name} maxLength={120} pattern=".*\S.*" required autoFocus /></label>
                <label>Količina<input name="quantity" type="number" defaultValue={editor.quantity ?? 1} min="0.001" max="1000000" step="any" required /></label>
                {nutrients.map(([field, label, unit]) => (
                  <label key={field}>{label} na enoto ({unit})
                    <input name={field} type="number" defaultValue={editor[field] ?? 0} min="0" max="1000000" step="any" required />
                  </label>
                ))}
              </div>
              <div className="actions">
                <button type="submit" className="button primary" disabled={action.busy}>Shrani postavko</button>
                <button type="button" className="button secondary" onClick={() => setEditor(null)} disabled={action.busy}>Prekliči</button>
              </div>
            </form>
          )}
          {meal.items.length === 0 && <p className="notice">Obrok še nima postavk.</p>}
          <ul className="rows">
            {meal.items.map((item) => (
              <li key={item.id}>
                <div><strong>{item.name}</strong><p className="muted">Količina {formatNumber(item.quantity)} · {formatNumber(item.quantity * item.calories)} kcal</p></div>
                <div className="actions">
                  <button type="button" className="button secondary" aria-label={`Uredi ${item.name}`} onClick={() => setEditor(item)} disabled={action.busy}>Uredi</button>
                  <button type="button" className="button danger" aria-label={`Izbriši ${item.name}`} onClick={() => deleteItem(item)} disabled={action.busy}>Izbriši</button>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
