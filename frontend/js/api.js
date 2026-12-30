// Усі запити до бекенду: токен, помилки, 401.
// Шлях відносний: /api на бекенд передає proxy з vite.config.js.
const TOKEN_KEY = 'travel-planner-token';
const UNAVAILABLE = 'Сервер недоступний. Перевірте, чи запущений бекенд, і спробуйте ще раз.';
let memoryToken = null; // якщо сховище браузера недоступне
let sessionMessage = '';

export const session = {
  get token() {
    try { return localStorage.getItem(TOKEN_KEY) ?? memoryToken; } catch { return memoryToken; }
  },
  start(token) {
    memoryToken = token;
    try { localStorage.setItem(TOKEN_KEY, token); } catch { /* лишаємось у пам'яті */ }
  },
  end(message = '') {
    memoryToken = null;
    sessionMessage = message;
    try { localStorage.removeItem(TOKEN_KEY); } catch { /* ігноруємо */ }
  },
  takeMessage() {
    const message = sessionMessage;
    sessionMessage = '';
    return message;
  },
};

export class ApiError extends Error {
  constructor(status, message, fields = {}) {
    super(message);
    this.status = status;
    this.fields = fields; // { поле: повідомлення }
  }
}

export async function api(path, { method = 'GET', body, form, file, blob = false, timeout = 20000 } = {}) {
  const headers = {};
  const token = session.token;
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers['Content-Type'] = 'application/json';
  if (file) headers['Content-Type'] = file.type || 'application/octet-stream';

  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: file ?? (form ? new URLSearchParams(form) : body && JSON.stringify(body)),
      signal: AbortSignal.timeout(timeout),
    });
  } catch {
    throw new ApiError(0, UNAVAILABLE);
  }
  if (response.status === 204) return null;
  if (blob && response.ok) return response.blob();

  const data = await response.json().catch(() => null);
  if (response.ok) return data;

  // так proxy або тунель повідомляє, що бекенд не відповідає
  if (!data && [502, 503, 504].includes(response.status)) throw new ApiError(0, UNAVAILABLE);

  // 401 під час входу означає неправильний пароль, а не завершений сеанс
  if (response.status === 401 && path !== '/auth/login') {
    session.end('Сеанс завершився. Увійдіть ще раз.');
    location.hash = '#/login';
  }
  const fields = Object.fromEntries((data?.errors ?? []).map((e) => [e.field || 'form', e.message]));
  const message = typeof data?.detail === 'string' ? data.detail : `Помилка сервера (${response.status})`;
  throw new ApiError(response.status, message, fields);
}

/** Зберігає файл із сервера: звичайне посилання не передало б токен. */
export async function download(path, filename) {
  const url = URL.createObjectURL(await api(path, { blob: true, timeout: 60000 }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000); // браузер має встигнути зчитати файл
}
