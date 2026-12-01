const statusMessages = {
  401: 'Za dostop se prijavi.',
  403: 'Za to dejanje nimaš dovoljenja.',
  404: 'Zapisa ni mogoče najti.',
  503: 'Odvisna storitev trenutno ni dosegljiva.',
};

// onUnauthorized runs when a request that carried a token gets 401 (expired token or deleted account).
export function createApi(getToken, onUnauthorized) {
  return async function request(path, { method = 'GET', body, signal } = {}) {
    const headers = { Accept: 'application/json' };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (body !== undefined) headers['Content-Type'] = 'application/json';

    let response;
    try {
      response = await fetch(path, {
        method, headers, signal,
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch (error) {
      if (signal?.aborted) throw error;
      throw new Error('Povezava z API Gatewayem ni uspela.');
    }

    if (response.status === 401 && token && onUnauthorized) onUnauthorized();
    if (response.status === 204) return null;
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const validationMessage = data?.errors?.[0]?.message;
      const serverMessage = Array.isArray(data?.message) ? data.message[0] : data?.detail ?? data?.message;
      const message = statusMessages[response.status] || validationMessage || serverMessage;
      throw new Error(typeof message === 'string' ? message : `Zahteva ni uspela (${response.status}).`);
    }
    if (data === null) throw new Error('API ni vrnil podatkov.');
    return data;
  };
}
