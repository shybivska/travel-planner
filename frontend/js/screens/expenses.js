import { api, download } from '../api.js';
import { Alert, busy, Empty, esc, exactMoney, Field, Select, shortDate, Source, todayIso } from '../components.js';
import { EXPENSE_CATEGORIES } from '../labels.js';
import { expenseList } from '../lists.js';
import { bindList, ListTools } from '../listtools.js';

export default async function expenses(ctx) {
  if (!ctx.id) return pickTrip(ctx);
  const base = `/trips/${ctx.id}/expenses`;
  const [trip, plan, rows] = await Promise.all([api(`/trips/${ctx.id}`), api(`/trips/${ctx.id}/items`), api(base)]);
  if (!ctx.alive()) return;
  draw(ctx, { base, trip, plan, rows });
}

async function pickTrip(ctx) {
  const trips = await api('/trips');
  if (!ctx.alive()) return;
  const trip = trips.find((t) => t.planned_total) ?? trips[0];
  if (trip) location.replace(`#/expenses/${trip.id}`);
  else ctx.root.innerHTML = `<div class="page narrow">${Empty('Немає подорожей', 'Спочатку створіть подорож, потім записуйте витрати.', '<a class="btn" href="#/new">Нова подорож</a>')}</div>`;
}

function draw(ctx, { base, trip, plan, rows }, editing = null, errors = {}, values = null) {
  const sumBy = (list, key, field) => list.filter((i) => i.category === key).reduce((s, i) => s + Number(i[field]), 0);
  const fact = Object.fromEntries(EXPENSE_CATEGORIES.map((c) => [c.key, sumBy(rows, c.key, 'amount')]));
  const planned = Object.fromEntries(EXPENSE_CATEGORIES.map((c) => [c.key, sumBy(plan.items, c.key, 'total')]));
  const spent = Object.values(fact).reduce((a, b) => a + b, 0);
  const hasPlan = plan.items.length > 0;
  const max = Math.max(1, ...Object.values(fact), ...Object.values(planned));
  const bar = (label, value, color) => `<div class="row" style="flex-wrap:nowrap"><span class="small muted" style="width:36px">${label}</span><span class="bar"><i style="width:${(value / max) * 100}%;background:${color}"></i></span><b class="small">${exactMoney(value)}</b></div>`;
  const nameOf = (key) => EXPENSE_CATEGORIES.find((c) => c.key === key)?.name ?? key;
  const current = values ?? (editing ? { ...editing, amount: Number(editing.amount) } : { category: 'transport', amount: '', spent_on: todayIso(), note: '' });

  const listKey = `expenses-${trip.id}`;

  ctx.root.innerHTML = `<div class="page stack lg"><div class="row"><div class="grow"><h1>Витрати</h1><p class="muted">${esc(trip.title)} · ${esc(trip.destination_name)}</p></div>
      <a class="btn secondary" href="#/${hasPlan ? 'trip' : 'variants'}/${trip.id}">До подорожі</a>${rows.length ? '<button class="btn secondary" data-csv>Завантажити CSV</button>' : ''}</div><div data-error></div>
    <div class="grid cols-3">${[['План', hasPlan ? exactMoney(plan.total) : '—', hasPlan ? Source(plan.total, plan.live_total) : ''], ['Факт', exactMoney(spent)], ['Залишок плану', hasPlan ? exactMoney(Number(plan.total) - spent) : '—']].map(([k, v, source = '']) => `<div class="card"><span class="muted">${k}</span><h1>${v}</h1><div>${source}</div></div>`).join('')}</div>
    <div class="grid cols-3">
      <form class="card" novalidate><h2>${editing ? 'Змінити витрату' : 'Додати витрату'}</h2>${Alert(errors.form)}
        ${Select({ label: 'Категорія', name: 'category', value: current.category, error: errors.category, options: EXPENSE_CATEGORIES.map((c) => [c.key, c.name]) })}
        ${Field({ label: 'Сума, грн', name: 'amount', type: 'number', value: current.amount, error: errors.amount, attrs: 'min="0.01" step="0.01"' })}
        ${Field({ label: 'Дата', name: 'spent_on', type: 'date', value: current.spent_on, error: errors.spent_on, attrs: `max="${todayIso()}"` })}
        ${Field({ label: 'Опис', name: 'note', value: current.note, error: errors.note, attrs: 'maxlength="255"' })}
        <button class="btn">${editing ? 'Зберегти' : 'Додати'}</button>${editing ? '<button type="button" class="btn secondary" data-cancel>Скасувати</button>' : ''}</form>
      <section class="card"><h2>Список витрат</h2>${rows.length ? `${ListTools(listKey)}<div data-rows="${listKey}">${rows.map((e) => `<div class="expense" data-row="${e.id}"><div>${esc(e.note || nameOf(e.category))}<br><small class="muted">${shortDate(e.spent_on)} · ${nameOf(e.category)}</small><br>
          <button class="btn link" data-edit="${e.id}">Змінити</button><button class="btn link danger" data-delete="${e.id}">Видалити</button></div><b>${exactMoney(e.amount)}</b></div>`).join('')}</div>` : '<p class="muted">Ще немає витрат.</p>'}</section>
      <section class="card"><h2>План / факт</h2>${hasPlan ? '' : '<p class="small muted">План ще не обрано.</p>'}${EXPENSE_CATEGORIES.map((c) => {
        const over = hasPlan && fact[c.key] > planned[c.key];
        return `<div class="stack" style="gap:6px"><div class="row between"><b>${c.name}</b>${over ? `<span class="error">понад план на ${exactMoney(fact[c.key] - planned[c.key])}</span>` : ''}</div>${bar('План', planned[c.key], '#A9DADC')}${planned[c.key] ? `<div>${Source(planned[c.key], sumBy(plan.items, c.key, 'live_total'))}</div>` : ''}${bar('Факт', fact[c.key], over ? '#B3261E' : '#0B7A84')}</div>`;
      }).join('')}</section></div></div>`;

  bindList(ctx.root, listKey, rows, expenseList(), (found) => ` · ${exactMoney(found.reduce((sum, e) => sum + Number(e.amount), 0))}`);

  const csv = ctx.root.querySelector('[data-csv]');
  if (csv) csv.onclick = () => busy(csv, async () => {
    const error = ctx.root.querySelector('[data-error]');
    error.innerHTML = '';
    try {
      await download(`${base}.csv`, `Витрати ${trip.destination_name} ${trip.start_date}.csv`);
    } catch (e) {
      error.innerHTML = Alert(e.message);
    }
  });

  const state = { base, trip, plan, rows };
  const refresh = async () => {
    state.rows = await api(base);
    if (ctx.alive()) draw(ctx, state);
  };
  const form = ctx.root.querySelector('form');
  form.onsubmit = (event) => {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(form));
    busy(form.querySelector('.btn'), async () => {
      try {
        await api(editing ? `${base}/${editing.id}` : base, { method: editing ? 'PATCH' : 'POST', body: clean(body, editing) });
        await refresh();
      } catch (error) {
        if (!ctx.alive()) return;
        const fields = Object.keys(error.fields).length ? error.fields : { form: error.message };
        draw(ctx, state, editing, fields, body);
      }
    });
  };
  ctx.root.querySelector('[data-cancel]')?.addEventListener('click', () => draw(ctx, state));
  ctx.root.querySelectorAll('[data-edit]').forEach((button) => {
    button.onclick = () => draw(ctx, state, rows.find((e) => e.id === Number(button.dataset.edit)));
  });
  ctx.root.querySelectorAll('[data-delete]').forEach((button) => {
    button.onclick = () => {
      if (!confirm('Видалити витрату?')) return;
      busy(button, async () => {
        try {
          await api(`${base}/${button.dataset.delete}`, { method: 'DELETE' });
          await refresh();
        } catch (error) {
          if (ctx.alive()) draw(ctx, state, null, { form: error.message });
        }
      });
    };
  });
}

// порожні поля: під час створення не надсилаємо (сервер відповість «Обов'язкове поле»),
// під час зміни надсилаємо null, щоб сервер не залишив мовчки старе значення
function clean(body, editing) {
  return Object.fromEntries(
    Object.entries(body)
      .map(([key, value]) => [key, value === '' ? null : value])
      .filter(([, value]) => editing || value !== null),
  );
}
