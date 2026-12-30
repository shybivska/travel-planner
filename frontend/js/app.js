import { api, session } from './api.js';
import { destroyCharts } from './charts.js';
import { confirmDialog, ErrorBox, PageLoading } from './components.js';
import { checkUnread, paintUnread } from './notices.js';
import { releasePhotos } from './photos.js';
import { login, register } from './screens/auth.js';
import bookings from './screens/bookings.js';
import discover from './screens/discover.js';
import expenses from './screens/expenses.js';
import guide from './screens/guide.js';
import live from './screens/live.js';
import moderation from './screens/moderation.js';
import trip from './screens/trip.js';
import { edit, list } from './screens/trips.js';
import variants from './screens/variants.js';

const PUBLIC = { login, register };
const PRIVATE = { discover, trips: list, new: edit, edit, variants, trip, live, expenses, bookings, guide, moderation };
const NEEDS_ID = ['edit', 'variants', 'trip', 'live'];
const ROLE_SCREENS = { guide: ['guide', 'Екскурсії'], moderator: ['moderation', 'Модерація'] };

const root = document.getElementById('app');
const nav = document.getElementById('nav');
let version = 0; // відповіді для вже закритого екрана ігноруються

function renderNav(name, id, role) {
  if (name in PUBLIC) { nav.innerHTML = ''; return; }
  const link = (href, text, active) => `<a href="${href}" ${active ? 'aria-current="page"' : ''}>${text}</a>`;
  nav.innerHTML = '<span class="logo">Мандри · Зі Львова</span>'
    + link('#/trips', 'Подорожі', ['trips', 'trip', 'live'].includes(name))
    + link('#/discover', 'Куди поїхати?', name === 'discover')
    + link('#/new', 'Нова', ['new', 'edit', 'variants'].includes(name))
    + link(id && name !== 'new' ? `#/expenses/${id}` : '#/expenses', 'Витрати', name === 'expenses')
    + link('#/bookings', 'Заявки <b class="count" data-unread hidden></b>', name === 'bookings')
    + (ROLE_SCREENS[role] ? link(`#/${ROLE_SCREENS[role][0]}`, ROLE_SCREENS[role][1], name === ROLE_SCREENS[role][0]) : '')
    + '<a href="#/login" data-logout>Вийти</a>';
  paintUnread();
  nav.querySelector('[data-logout]').onclick = async (event) => {
    event.preventDefault(); // перехід лише після підтвердження
    if (!(await confirmDialog('Ви точно хочете вийти?'))) return;
    session.end();
    location.hash = '#/login';
  };
}

let me = null; // { token, role }: лише для меню, права перевіряє сервер

async function currentRole() {
  if (me?.token === session.token) return me.role;
  try {
    me = { token: session.token, role: (await api('/auth/me')).role };
    return me.role;
  } catch {
    return undefined; // меню без додаткового пункту, помилку покаже сам екран
  }
}

async function render() {
  const current = ++version;
  let [name = '', id] = location.hash.slice(2).split('/');
  if (!(name in PUBLIC) && !(name in PRIVATE)) name = session.token ? 'trips' : 'login';
  if (name in PRIVATE && !session.token) return location.replace('#/login');
  if (NEEDS_ID.includes(name) && !/^\d+$/.test(id ?? '')) return location.replace('#/trips');
  if (name === 'bookings' && id && !/^\d+$/.test(id)) return location.replace('#/bookings');

  document.querySelectorAll('dialog').forEach((dialog) => dialog.close());
  destroyCharts();
  releasePhotos();
  renderNav(name, id, me?.token === session.token ? me.role : undefined);
  const ctx = { root, id: name === 'new' ? null : id, alive: () => current === version, reload: render };
  if (name in PRIVATE) {
    root.innerHTML = PageLoading();
    const role = await currentRole();
    if (!ctx.alive() || !session.token) return;
    renderNav(name, id, role);
    checkUnread();
  }
  try {
    await (PUBLIC[name] ?? PRIVATE[name])(ctx);
  } catch (error) {
    if (!ctx.alive() || error.status === 401) return;
    root.innerHTML = `<div class="page narrow stack lg"><div class="card">${ErrorBox(error)}<a class="btn secondary" href="#/trips">Мої подорожі</a></div></div>`;
    root.querySelector('[data-retry]').onclick = render;
  }
}

addEventListener('hashchange', () => { scrollTo(0, 0); render(); });
render();
