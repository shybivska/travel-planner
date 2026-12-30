import { api, session } from '../api.js';
import { Alert, busy, Empty, esc, Field, KV, Loading, PlaceNotes, Select, Sourced, todayIso } from '../components.js';

const KINDS = [['any', 'Будь-що'], ['sea', 'Море'], ['mountains', 'Гори'], ['city', 'Місто']];
let last = null; // останній пошук, щоб повернення назад не очищало форму

export default async function discover(ctx) {
  const interests = await api('/interests');
  if (!ctx.alive()) return;
  if (last?.token !== session.token) last = null;

  const values = last?.values ?? { start_date: '', end_date: '', people: 2, budget: '', kind: 'any' };
  const chosen = new Set(last?.interests ?? []);

  ctx.root.innerHTML = `
    <div class="page stack lg"><div><h1>Куди поїхати?</h1><p class="muted">Вкажіть дати й бюджет, а ми підберемо напрямки з виїздом зі Львова.</p></div>
      <form class="card" novalidate></form>
      <div class="stack lg" data-results aria-live="polite"></div></div>`;
  const form = ctx.root.querySelector('form');
  const results = ctx.root.querySelector('[data-results]');

  const drawForm = (v, errors = {}) => {
    form.innerHTML = `${Alert(errors.form)}
      <div class="grid cols-3">
        ${Field({ label: 'Дата виїзду', name: 'start_date', type: 'date', value: v.start_date, error: errors.start_date, attrs: `min="${todayIso()}"` })}
        ${Field({ label: 'Дата повернення', name: 'end_date', type: 'date', value: v.end_date, error: errors.end_date })}
        ${Field({ label: 'Кількість людей', name: 'people', type: 'number', value: v.people, error: errors.people, attrs: 'min="1" max="20"' })}
        ${Field({ label: 'Бюджет, грн', name: 'budget', type: 'number', value: v.budget, error: errors.budget, attrs: 'min="1"' })}
        ${Select({ label: 'Тип відпочинку', name: 'kind', value: v.kind, error: errors.kind, options: KINDS })}
      </div>
      <b class="small">Інтереси</b>
      <div class="chips">${interests.map((i) => `<button type="button" class="chip" data-interest="${i.code}" aria-pressed="${chosen.has(i.code)}">${esc(i.label)}</button>`).join('')}</div>
      <div class="row"><button class="btn">Знайти напрямки</button><a class="btn secondary" href="#/new">Обрати напрямок самостійно</a></div>`;
    form.querySelectorAll('[data-interest]').forEach((chip) => {
      chip.onclick = () => {
        const code = chip.dataset.interest;
        if (!chosen.delete(code)) chosen.add(code);
        chip.setAttribute('aria-pressed', chosen.has(code));
      };
    });
  };

  const drawResults = (data, query) => {
    if (!data.results.length) {
      results.innerHTML = Empty('Нічого не знайдено', esc(data.message));
      return;
    }
    results.innerHTML = `${data.message ? `<p class="note">${esc(data.message)}</p>` : ''}<div data-error></div>
      <div class="grid cols-3">${data.results.map((r, i) => `
        <article class="card ${i === 0 ? 'best' : ''}"><div class="stripe"></div><h2>${esc(r.name)}</h2><b class="muted">${esc(r.country)}</b>
          <p class="grow">${esc(r.description)}</p>
          ${PlaceNotes(r, query.start_date, query.end_date)}
          ${KV('Збалансований варіант', Sourced(r.total, r.live_total), true)}${KV('Оцінка корисності', Math.round(r.utility * 10) / 10)}
          <button class="btn ${i === 0 ? '' : 'secondary'}" data-choose="${i}">Обрати</button></article>`).join('')}</div>
      <p class="small muted">«Реальна»: ціна з Google, збережена за останню добу. «Тестова»: вигадані дані. Нових запитів цей пошук не робить: реальні ціни запитує сторінка варіантів.</p>`;

    results.querySelectorAll('[data-choose]').forEach((button) => {
      button.onclick = () => busy(button, async () => {
        const place = data.results[Number(button.dataset.choose)];
        const { kind: _kind, ...params } = query; // подорож створюється з тими самими параметрами
        try {
          const trip = await api('/trips', { method: 'POST', body: { ...params, destination_id: place.destination_id, title: `Подорож: ${place.name}` } });
          location.hash = `#/variants/${trip.id}`;
        } catch (error) {
          results.querySelector('[data-error]').innerHTML = Alert(error.message);
        }
      });
    });
  };

  form.onsubmit = (event) => {
    event.preventDefault();
    const entered = Object.fromEntries(new FormData(form));
    const query = { ...entered, interests: [...chosen] };
    Object.keys(query).forEach((key) => query[key] === '' && delete query[key]);

    busy(form.querySelector('.btn'), async () => {
      drawForm(entered);
      form.querySelector('.btn').disabled = true;
      results.innerHTML = Loading('Перевіряємо напрямки та прогнозуємо ціни…');
      try {
        const data = await api('/suggestions', { method: 'POST', body: query, timeout: 90000 });
        if (!ctx.alive()) return;
        last = { token: session.token, values: entered, interests: [...chosen], data, query };
        drawForm(entered);
        drawResults(data, query);
      } catch (error) {
        if (!ctx.alive()) return;
        const fields = Object.keys(error.fields).length ? error.fields : { form: error.message };
        results.innerHTML = '';
        drawForm(entered, fields);
      }
    });
  };

  drawForm(values);
  if (last) drawResults(last.data, last.query);
}
