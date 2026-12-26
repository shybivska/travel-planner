export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const money = (n) => Math.round(Number(n)).toLocaleString('uk-UA') + ' грн';
// для витрат копійки важливі
export const exactMoney = (n) => Number(n).toLocaleString('uk-UA', { maximumFractionDigits: 2 }) + ' грн';
const asDate = (iso) => new Date(iso + 'T00:00');
export const shortDate = (iso) => asDate(iso).toLocaleDateString('uk-UA', { day: 'numeric', month: 'long', year: 'numeric' });
export const dayName = (iso) => asDate(iso).toLocaleDateString('uk-UA', { weekday: 'short', day: 'numeric', month: 'short' });
export const todayIso = () => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

export const Field = ({ label, name, type = 'text', value = '', error = '', attrs = '' }) => `
  <label class="field ${error ? 'invalid' : ''}">${label}
    <input name="${name}" type="${type}" value="${esc(value)}" ${attrs}>
    ${error ? `<span class="error">${esc(error)}</span>` : ''}
  </label>`;

export const Select = ({ label, name, options, value = '', error = '' }) => `
  <label class="field ${error ? 'invalid' : ''}">${label}
    <select name="${name}">${options.map(([v, text]) => `<option value="${esc(v)}" ${String(v) === String(value) ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select>
    ${error ? `<span class="error">${esc(error)}</span>` : ''}
  </label>`;

export const KV = (key, value, total = false) => `<div class="kv ${total ? 'total' : ''}"><span>${key}</span><b>${value}</b></div>`;
export const Badge = (live) => `<span class="badge ${live ? 'live' : ''}">${live ? 'жива ціна' : 'тестові дані'}</span>`;
export const Alert = (message) => (message ? `<div class="alert" role="alert">${esc(message)}</div>` : '');
export const Loading = (text = 'Завантаження…') => `<div class="loading" role="status"><span class="spinner"></span>${text}</div>`;
export const PageLoading = () => `<div class="page stack lg" aria-busy="true">${Loading()}<div class="grid cols-3">${'<div class="card"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>'.repeat(3)}</div></div>`;
export const Empty = (title, text, action = '') => `<div class="card center"><h2>${title}</h2><p class="muted">${text}</p>${action}</div>`;
export const ErrorBox = (error) => `<div class="stack" style="align-items:flex-start">${Alert(error.message)}<button class="btn secondary no-print" data-retry>Спробувати ще раз</button></div>`;

/** Завантажує один блок сторінки: помилка в ньому не ламає решту. */
export async function section(element, load, render) {
  element.innerHTML = Loading();
  try {
    const data = await load();
    if (element.isConnected) await render(element, data);
  } catch (error) {
    if (!element.isConnected) return;
    element.innerHTML = ErrorBox(error);
    element.querySelector('[data-retry]').onclick = () => section(element, load, render);
  }
}

/** Не дає натиснути кнопку двічі, доки триває запит. */
export async function busy(button, action) {
  if (button.disabled) return;
  button.disabled = true;
  try { await action(); } finally { button.disabled = false; }
}

export const WeatherIcon = (code) => {
  let kind = 'cloud';
  if (code <= 1) kind = 'sun';
  else if ((code >= 71 && code <= 77) || code === 85 || code === 86) kind = 'snow';
  else if (code >= 51) kind = 'rain';
  const cloud = 'M9 19h14a5 5 0 0 0 0-10 7 7 0 0 0-13-1 5.5 5.5 0 0 0-1 11z';
  const paths = {
    sun: '<circle cx="16" cy="16" r="6"/><path d="M16 3v4M16 25v4M3 16h4M25 16h4M7 7l3 3M22 22l3 3M25 7l-3 3M10 22l-3 3"/>',
    cloud: '<path d="M9 23h14a5 5 0 0 0 0-10 7 7 0 0 0-13-1 5.5 5.5 0 0 0-1 11z"/>',
    rain: `<path d="${cloud}M11 23l-2 5M18 23l-2 5M25 23l-2 5"/>`,
    snow: `<path d="${cloud}M10 25h.1M17 27h.1M23 24h.1"/>`,
  };
  return `<svg width="32" height="32" viewBox="0 0 32 32" fill="none" stroke="#0B7A84" stroke-width="2" stroke-linecap="round" aria-hidden="true">${paths[kind]}</svg>`;
};
