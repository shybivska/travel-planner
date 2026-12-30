// Сповіщення на сайті: лічильник біля «Заявки» та коротке повідомлення внизу.
import { api, session } from './api.js';

export const POLL_MS = 10000;
let count = 0;
let token = null; // чий це лічильник: після зміни акаунта рахуємо заново
let running = false;

/** Малює лічильник; меню перебудовується на кожному екрані. */
export function paintUnread() {
  const badge = document.querySelector('[data-unread]');
  if (!badge) return;
  const shown = token === session.token ? count : 0;
  badge.hidden = shown === 0;
  badge.textContent = shown > 99 ? '99+' : shown;
  badge.setAttribute('aria-label', `непрочитаних: ${shown}`);
}

export async function checkUnread() {
  const current = session.token;
  if (!current || document.hidden || running) return;
  running = true;
  try {
    const fresh = (await api('/bookings/unread')).count;
    if (session.token !== current) return; // за цей час вийшли
    const grew = token === current && fresh > count;
    token = current;
    count = fresh;
    paintUnread();
    if (grew && !location.hash.startsWith('#/bookings')) toast();
  } catch {
    // тимчасова помилка: спробуємо за 10 секунд
  } finally {
    running = false;
  }
}

function toast() {
  document.querySelector('.toast')?.remove();
  const box = document.createElement('div');
  box.className = 'toast no-print';
  box.setAttribute('role', 'status');
  box.innerHTML = 'Є новини у ваших заявках. <a href="#/bookings">Переглянути</a>';
  box.onclick = () => box.remove();
  document.body.append(box);
  setTimeout(() => box.remove(), 8000);
}

setInterval(checkUnread, POLL_MS);
document.addEventListener('visibilitychange', checkUnread);
