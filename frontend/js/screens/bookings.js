// Заявки на екскурсії: список і одна заявка з листуванням.
import { api } from '../api.js';
import { Alert, busy, confirmDialog, Empty, esc, exactMoney, KV, shortDate, TextArea } from '../components.js';
import { checkUnread, POLL_MS } from '../notices.js';

const STATUSES = { pending: ['очікує відповіді', 'pending'], confirmed: ['підтверджено', 'approved'], rejected: ['відхилено', 'rejected'] };
const BookingStatus = (status) => `<span class="badge status-${STATUSES[status][1]}">${STATUSES[status][0]}</span>`;
const NEWS = {
  request: () => 'нова заявка',
  confirmed: () => 'гід підтвердив',
  rejected: () => 'гід відхилив',
  message: (n) => `нових повідомлень: ${n}`,
};
const moment = (iso) => new Date(iso).toLocaleString('uk-UA', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
const who = (b) => KV(b.my_role === 'guide' ? 'Мандрівник' : 'Гід', esc(b.other_name));
const NO_PAYMENT = 'Оплати на сайті немає: про неї домовляйтеся напряму.';

export default async function bookings(ctx) {
  if (ctx.id) return thread(ctx);
  const rows = await api('/bookings');
  if (!ctx.alive()) return;
  const card = (b) => `<article class="card"><div class="row"><h2 class="grow">${esc(b.tour_name)}</h2>${BookingStatus(b.status)}</div>
    ${Object.keys(b.unread).length ? `<p class="note">${Object.entries(b.unread).map(([kind, n]) => NEWS[kind](n)).join(', ')}</p>` : ''}
    <div>${KV('Напрямок', esc(b.destination_name))}${KV('Дата', shortDate(b.visit_date))}${KV('Людей', b.people)}${who(b)}</div>
    <a class="btn secondary" href="#/bookings/${b.id}">Відкрити</a></article>`;
  const group = (title, role) => {
    const list = rows.filter((b) => b.my_role === role);
    return list.length ? `<h2>${title}</h2><div class="grid cols-3">${list.map(card).join('')}</div>` : '';
  };
  ctx.root.innerHTML = `<div class="page stack lg"><div><h1>Заявки</h1><p class="muted">Бронювання екскурсій у гідів. ${NO_PAYMENT}</p></div>
    ${rows.length ? group('До мене як гіда', 'guide') + group('Мої заявки', 'traveler')
    : Empty('Заявок ще немає', 'Відкрийте екскурсію гіда у своїй подорожі та натисніть «Забронювати».', '<a class="btn" href="#/trips">Мої подорожі</a>')}</div>`;
}

async function thread(ctx) {
  const path = `/bookings/${ctx.id}`;
  const first = await api(path);
  if (!ctx.alive()) return;

  ctx.root.innerHTML = `<div class="page stack lg"><a href="#/bookings">← До заявок</a>
    <div class="grid cols-2"><section class="card"><div class="row"><h1 class="grow">${esc(first.tour_name)}</h1><span data-status></span></div>
        <div>${KV('Напрямок', esc(first.destination_name))}${KV('Дата', shortDate(first.visit_date))}${KV('Людей', first.people)}${who(first)}
          ${KV('Ціна за особу', exactMoney(first.price))}${KV('Разом', exactMoney(first.total), true)}</div>
        <p class="small muted">Ціну вказав гід. ${NO_PAYMENT}</p><div data-error></div><div class="row" data-decision></div></section>
      <section class="card"><h2>Листування</h2><div class="thread" data-messages aria-live="polite"></div>
        <p class="small muted" data-connection></p>
        <form class="stack" novalidate>${TextArea({ label: 'Повідомлення', name: 'text', attrs: 'maxlength="1000"' })}<div data-form-error></div><button class="btn">Надіслати</button></form></section></div></div>`;
  const at = (name) => ctx.root.querySelector(`[data-${name}]`);
  const box = at('messages');
  let last = 0; // id останнього показаного повідомлення

  const draw = (data) => {
    at('status').innerHTML = BookingStatus(data.status);
    // кнопки прибираються, а не перемальовуються: інакше опитування збило б фокус
    if (data.status !== 'pending') at('decision').replaceChildren();
    const news = data.messages.filter((m) => m.id > last);
    if (news.length) {
      const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
      if (!last) box.replaceChildren();
      box.insertAdjacentHTML('beforeend', news.map((m) => `<div class="msg ${m.mine ? 'mine' : ''}">${esc(m.text)}<small>${m.mine ? 'Ви' : esc(data.other_name)}, ${moment(m.created_at)}</small></div>`).join(''));
      last = news.at(-1).id;
      if (atBottom || news.at(-1).mine) box.scrollTop = box.scrollHeight;
    } else if (!last) {
      box.innerHTML = '<p class="muted">Повідомлень ще немає.</p>';
    }
  };

  // запити йдуть по черзі, щоб опитування й надсилання не показали одне двічі
  let queue = Promise.resolve();
  const refresh = () => {
    queue = queue.then(async () => {
      if (!ctx.alive()) return;
      try {
        const data = await api(`${path}?after=${last}`);
        if (!ctx.alive()) return;
        draw(data);
        at('connection').textContent = '';
      } catch {
        if (ctx.alive()) at('connection').textContent = 'Немає зв’язку із сервером, пробуємо ще раз…';
      }
    });
    return queue;
  };

  if (first.my_role === 'guide' && first.status === 'pending') {
    at('decision').innerHTML = '<button class="btn grow" data-approve="1">Підтвердити</button><button class="btn secondary grow" data-approve="">Відхилити</button>';
    at('decision').querySelectorAll('button').forEach((button) => {
      button.onclick = async () => {
        const approve = button.dataset.approve === '1';
        if (!(await confirmDialog(approve ? 'Підтвердити заявку? Змінити рішення не можна.' : 'Відхилити заявку? Змінити рішення не можна.'))) return;
        busy(button, async () => {
          at('error').innerHTML = '';
          try {
            await api(`${path}/decision`, { method: 'POST', body: { approve } });
          } catch (error) {
            if (ctx.alive()) at('error').innerHTML = Alert(error.message);
          }
          await refresh();
        });
      };
    });
  }

  const form = ctx.root.querySelector('form');
  form.onsubmit = (event) => {
    event.preventDefault();
    const field = form.elements.text;
    busy(form.querySelector('.btn'), async () => {
      at('form-error').innerHTML = '';
      const text = field.value;
      try {
        await api(`${path}/messages`, { method: 'POST', body: { text } });
        if (field.value === text) field.value = ''; // нове, набране під час надсилання, не стираємо
      } catch (error) {
        if (ctx.alive()) at('form-error').innerHTML = Alert(error.fields?.text ?? error.message);
        return;
      }
      await refresh();
    });
  };

  draw(first);
  checkUnread();
  const timer = setInterval(() => {
    if (!ctx.alive()) clearInterval(timer);
    else if (!document.hidden) refresh(); // у прихованій вкладці нічого не «прочитано»
  }, POLL_MS);
}
