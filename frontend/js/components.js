import { seasonNote } from './season.js';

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

const EYE = '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>';
const eyeIcon = (crossed) => `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">${EYE}${crossed ? '<path d="M4 4l16 16"/>' : ''}</svg>`;
const eyeButton = '<button type="button" class="eye" data-eye aria-label="Показати пароль" aria-pressed="false">' + eyeIcon(false) + '</button>';

// один обробник на всю сторінку: працює й після перемальовування форм
document.addEventListener('click', (event) => {
  const button = event.target.closest('[data-eye]');
  if (!button) return;
  const input = button.parentElement.querySelector('input');
  const show = input.type === 'password';
  input.type = show ? 'text' : 'password';
  button.setAttribute('aria-pressed', show);
  button.setAttribute('aria-label', show ? 'Сховати пароль' : 'Показати пароль');
  button.innerHTML = eyeIcon(show);
});

export const Field = ({ label, name, type = 'text', value = '', error = '', attrs = '' }) => `
  <label class="field ${error ? 'invalid' : ''}">${label}
    <span class="control ${type === 'password' ? 'has-eye' : ''}"><input name="${name}" type="${type}" value="${esc(value)}" ${attrs}>${type === 'password' ? eyeButton : ''}</span>
    ${error ? `<span class="error">${esc(error)}</span>` : ''}
  </label>`;

export const Select = ({ label, name, options, value = '', error = '' }) => `
  <label class="field ${error ? 'invalid' : ''}">${label}
    <select name="${name}">${options.map(([v, text]) => `<option value="${esc(v)}" ${String(v) === String(value) ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select>
    ${error ? `<span class="error">${esc(error)}</span>` : ''}
  </label>`;

export const TextArea = ({ label, name, value = '', error = '', attrs = '' }) => `
  <label class="field ${error ? 'invalid' : ''}">${label}
    <textarea name="${name}" rows="4" ${attrs}>${esc(value)}</textarea>
    ${error ? `<span class="error">${esc(error)}</span>` : ''}
  </label>`;

const STATUSES = { pending: 'на перевірці', approved: 'схвалено', rejected: 'відхилено' };
export const Status = (status) => `<span class="badge status-${status}">${STATUSES[status]}</span>`;

export const KV = (key, value, total = false) => `<div class="kv ${total ? 'total' : ''}"><span>${key}</span><b>${value}</b></div>`;
export const Badge = (live) => `<span class="badge ${live ? 'live' : ''}">${live ? 'реальна' : 'тестова'}</span>`;
/** Джерело суми; змішану розкладає на реальну й тестову частини. */
export const Source = (total, live = 0) => {
  const [all, real] = [Number(total), Number(live)];
  if (real <= 0 || real >= all) return Badge(real > 0);
  return `<span class="badge live">реальна ${money(real)}</span> <span class="badge">тестова ${money(all - real)}</span>`;
};
/** Сума з джерелом під нею. */
export const Sourced = (total, live = 0) => `${money(total)}<br>${Source(total, live)}`;
export const SAFETY = { unchecked: 'не перевірено', safe: 'безпечно', caution: 'підвищена обережність', dangerous: 'небезпечно' };
/** Безпека напрямку з джерелом і попередження про сезон для дат подорожі. */
export function PlaceNotes(place, start, end) {
  const proof = place.safety_source
    ? ` <a href="${esc(place.safety_source)}" target="_blank" rel="noopener noreferrer">Джерело</a>, перевірено ${shortDate(place.safety_checked_on)}` : '';
  const safety = {
    dangerous: `<div class="alert" role="alert">Небезпечний напрямок: їхати туди не радимо.${proof}</div>`,
    caution: `<p class="note">Безпека: ${SAFETY.caution}.${proof}</p>`,
  }[place.safety_level] ?? `<p class="small muted">Безпека: ${SAFETY[place.safety_level]}.${proof}</p>`;
  const season = seasonNote(place.season_months, start, end);
  return `<div class="stack" style="gap:8px">${safety}${season ? `<p class="note">${season}</p>` : ''}</div>`;
}
export const Alert = (message) => (message ? `<div class="alert" role="alert">${esc(message)}</div>` : '');
export const Loading = (text = 'Завантаження…') => `<div class="loading" role="status"><span class="spinner"></span>${text}</div>`;
export const PageLoading = () => `<div class="page stack lg" aria-busy="true">${Loading()}<div class="grid cols-3">${'<div class="card"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>'.repeat(3)}</div></div>`;
export const Empty = (title, text, action = '') => `<div class="card center"><h2>${title}</h2><p class="muted">${text}</p>${action}</div>`;
export const ErrorBox = (error) => `<div class="stack" style="align-items:flex-start">${Alert(error.message)}<button class="btn secondary no-print" data-retry>Спробувати ще раз</button></div>`;

/** Завантажує один блок сторінки: помилка в ньому не ламає решту. */
export async function section(element, load, render, text) {
  element.innerHTML = Loading(text);
  try {
    const data = await load();
    if (element.isConnected) await render(element, data);
  } catch (error) {
    if (!element.isConnected) return;
    element.innerHTML = ErrorBox(error);
    element.querySelector('[data-retry]').onclick = () => section(element, load, render, text);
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

/** Вікно з кнопками «Так» і «Скасувати». Повертає true, якщо натиснуто «Так». */
export function confirmDialog(question) {
  const dialog = document.createElement('dialog');
  dialog.className = 'confirm';
  dialog.innerHTML = `<form method="dialog" class="stack"><h2>${esc(question)}</h2>
    <div class="row"><button class="btn grow" value="yes">Так</button><button class="btn secondary grow" value="no" autofocus>Скасувати</button></div></form>`;
  document.body.append(dialog);
  dialog.showModal();
  // клавіша Esc закриває вікно без значення, тобто як «Скасувати»
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => {
      dialog.remove();
      resolve(dialog.returnValue === 'yes');
    });
  });
}
