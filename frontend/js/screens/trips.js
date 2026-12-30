import { api } from '../api.js';
import { Alert, busy, Empty, esc, Field, KV, money, PlaceNotes, Select, shortDate, Sourced, todayIso } from '../components.js';
import { tripList } from '../lists.js';
import { bindList, ListTools } from '../listtools.js';

export async function list(ctx) {
  const trips = await api('/trips');
  if (!ctx.alive()) return;
  ctx.root.innerHTML = `
    <div class="page stack lg">
      <div class="row"><div class="grow"><h1>Мої подорожі</h1><p class="muted">Усі поїздки починаються у Львові</p></div><a class="btn secondary" href="#/discover">Куди поїхати?</a><a class="btn" href="#/new">Нова подорож</a></div>
      ${trips.length ? `${ListTools('trips')}<div class="grid cols-3" data-rows="trips">${trips.map((t) => `
        <article class="card" data-row="${t.id}"><div class="stripe"></div><h2>${esc(t.destination_name)}</h2><b class="muted">${esc(t.title)}</b>
          <p>${shortDate(t.start_date)} – ${shortDate(t.end_date)} · людей: ${t.people}</p>
          ${KV('Бюджет', money(t.budget))}${KV('Стан', t.planned_total ? `План: ${Sourced(t.planned_total, t.planned_live)}` : 'Очікує вибору')}
          <div class="row"><a class="btn secondary grow" href="#/${t.planned_total ? 'trip' : 'variants'}/${t.id}">Відкрити</a>
          <a class="btn link" href="#/edit/${t.id}">Змінити</a><button class="btn link danger" data-delete="${t.id}">Видалити</button></div></article>`).join('')}</div>`
      : Empty('Тут ще немає подорожей', 'Задайте напрямок, дати й бюджет, а ми запропонуємо три варіанти.', '<a class="btn" href="#/new">Нова подорож</a>')}
      <div data-error></div>
    </div>`;
  bindList(ctx.root, 'trips', trips, tripList(todayIso()));

  ctx.root.querySelectorAll('[data-delete]').forEach((button) => {
    button.onclick = () => {
      if (!confirm('Видалити подорож разом із витратами?')) return;
      busy(button, async () => {
        try {
          await api(`/trips/${button.dataset.delete}`, { method: 'DELETE' });
          ctx.reload();
        } catch (error) {
          ctx.root.querySelector('[data-error]').innerHTML = Alert(error.message);
        }
      });
    };
  });
}

/** Форма нової подорожі або редагування наявної (ctx.id). */
export async function edit(ctx) {
  const [destinations, interests, trip] = await Promise.all([
    api('/destinations'),
    api('/interests'),
    ctx.id ? api(`/trips/${ctx.id}`) : null,
  ]);
  if (!ctx.alive()) return;
  if (!destinations.length) {
    ctx.root.innerHTML = `<div class="page narrow">${Empty('Напрямків ще немає', 'Наповніть базу: python -m app.seed', '<a class="btn secondary" href="#/trips">Назад</a>')}</div>`;
    return;
  }

  const initial = trip ? { ...trip, budget: Number(trip.budget) } : { destination_id: '', title: '', start_date: '', end_date: '', people: 2, budget: '', interests: [] };
  const chosen = new Set(initial.interests);

  const draw = (v, errors = {}) => {
    ctx.root.innerHTML = `
    <div class="page narrow stack lg"><div><h1>${trip ? 'Змінити подорож' : 'Нова подорож'}</h1><p class="muted">Виїзд зі Львова. Переліт через Краків, Жешув або Варшаву.</p></div>
      <form class="card" novalidate>
        ${Alert(errors.form)}
        <div class="grid cols-2">
        ${Select({ label: 'Напрямок', name: 'destination_id', value: v.destination_id, error: errors.destination_id, options: [['', 'Оберіть напрямок'], ...destinations.map((d) => [d.id, `${d.name}, ${d.country}`])] })}
        ${Field({ label: 'Назва подорожі', name: 'title', value: v.title, error: errors.title, attrs: 'maxlength="150"' })}
        ${Field({ label: 'Дата виїзду', name: 'start_date', type: 'date', value: v.start_date, error: errors.start_date, attrs: trip ? '' : `min="${todayIso()}"` })}
        ${Field({ label: 'Дата повернення', name: 'end_date', type: 'date', value: v.end_date, error: errors.end_date })}
        ${Field({ label: 'Кількість людей', name: 'people', type: 'number', value: v.people, error: errors.people, attrs: 'min="1" max="20"' })}
        ${Field({ label: 'Бюджет, грн', name: 'budget', type: 'number', value: v.budget, error: errors.budget, attrs: 'min="1"' })}</div>
        <div data-place aria-live="polite"></div>
        <b class="small">Інтереси</b>
        <div class="chips">${interests.map((i) => `<button type="button" class="chip" data-interest="${i.code}" aria-pressed="${chosen.has(i.code)}">${esc(i.label)}</button>`).join('')}</div>
        ${errors.interests ? `<span class="error">${esc(errors.interests)}</span>` : ''}
        ${trip?.planned_total ? '<p class="note">Зміна напрямку, дат або кількості людей скасує збережений план.</p>' : ''}
        <div class="row"><button class="btn">${trip ? 'Зберегти' : 'Підібрати варіанти'}</button><a class="btn secondary" href="#/trips">Скасувати</a></div>
      </form></div>`;

    ctx.root.querySelectorAll('[data-interest]').forEach((chip) => {
      chip.onclick = () => {
        const code = chip.dataset.interest;
        if (!chosen.delete(code)) chosen.add(code);
        chip.setAttribute('aria-pressed', chosen.has(code));
      };
    });

    const form = ctx.root.querySelector('form');
    // безпека й сезон видно одразу, ще до створення подорожі
    const showPlace = () => {
      const place = destinations.find((d) => d.id === Number(form.elements.destination_id.value));
      form.querySelector('[data-place]').innerHTML = place
        ? PlaceNotes(place, form.elements.start_date.value, form.elements.end_date.value) : '';
    };
    form.onchange = showPlace;
    showPlace();
    form.onsubmit = (event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(form));
      const body = { ...values, interests: [...chosen] };
      // порожні поля не надсилаємо: сервер відповість «Обов'язкове поле»
      Object.keys(body).forEach((key) => body[key] === '' && delete body[key]);

      busy(form.querySelector('.btn:not(.secondary)'), async () => {
        try {
          const saved = trip
            ? await api(`/trips/${trip.id}`, { method: 'PATCH', body: changes(initial, values, [...chosen]) })
            : await api('/trips', { method: 'POST', body });
          location.hash = `#/${saved.planned_total ? 'trip' : 'variants'}/${saved.id}`;
        } catch (error) {
          if (!ctx.alive()) return;
          const fields = { ...error.fields };
          if (!Object.keys(fields).length) fields.form = error.message;
          draw(values, fields);
        }
      });
    };
  };
  draw(initial);
}

// PATCH лише зі зміненими полями: сервер перевіряє дату виїзду, тільки коли її міняють
function changes(initial, values, interests) {
  const result = {};
  for (const [key, value] of Object.entries(values)) {
    if (String(initial[key]) !== value) result[key] = value === '' ? null : value;
  }
  if (interests.join() !== initial.interests.join()) result.interests = interests;
  return result;
}
