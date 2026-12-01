import { useEffect, useState } from 'react';

export function today() {
  const date = new Date();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

export function formatDate(date) {
  return new Date(`${date}T12:00:00`).toLocaleDateString('sl-SI');
}

export function formatNumber(value) {
  return value.toLocaleString('sl-SI', { maximumFractionDigits: 2 });
}

export function useResource(api, path) {
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api(path, { signal: controller.signal }).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ path, version, data });
      },
      (error) => {
        if (!controller.signal.aborted) setResult({ path, version, error: error.message });
      },
    );
    return () => controller.abort();
  }, [api, path, version]);

  const current = result?.path === path && result.version === version ? result : null;
  return {
    data: current?.data,
    error: current?.error,
    loading: Boolean(path && !current),
    refresh: () => setVersion((value) => value + 1),
  };
}

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function run(action) {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return { busy, error, run };
}

export function ErrorMessage({ message }) {
  if (!message) return null;
  return <p className="notice error" role="alert">{message}</p>;
}

export function ResourceState({ resource, empty }) {
  if (resource.loading) return <p className="notice" role="status">Nalaganje …</p>;
  if (resource.error) {
    return (
      <div className="notice error" role="alert">
        <p>{resource.error}</p>
        <button type="button" className="button secondary" onClick={resource.refresh}>Poskusi znova</button>
      </div>
    );
  }
  if (empty && resource.data?.length === 0) return <p className="notice">{empty}</p>;
  return null;
}
