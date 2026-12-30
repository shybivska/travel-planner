import { api } from '../api.js';
import { Alert, busy, confirmDialog, Empty, esc, Field, KV, money, Select, Status, TextArea } from '../components.js';
import { guideTourList } from '../lists.js';
import { bindList, ListTools } from '../listtools.js';
import { ALL_YEAR, MONTHS, monthsText } from '../season.js';
import { loadPhotos, Photos } from '../photos.js';

const MAX_PHOTOS = 5;
const MAX_BYTES = 5 * 1024 * 1024;
let failure = null; // { id, message }: помилка фото переживає перемальовування
const BLANK = { destination_id: '', name: '', category: 'culture', price: '', duration_hours: 2, description: '' };

export default async function guide(ctx) {
  const me = await api('/auth/me');
  if (!ctx.alive()) return;
  if (me.role !== 'guide') { location.replace('#/trips'); return; }

  if (me.guide_status !== 'approved') {
    const rejected = me.guide_status === 'rejected';
    ctx.root.innerHTML = `<div class="page narrow stack lg"><h1>Мої екскурсії</h1>${Empty(
      rejected ? 'Заявку гіда відхилено' : 'Заявка на перевірці',
      rejected ? `Причина: ${esc(me.reject_reason)}` : 'Додавати екскурсії можна після підтвердження модератором.',
    )}</div>`;
    return;
  }

  const [tours, places, interests] = await Promise.all([api('/guide/tours'), api('/destinations'), api('/interests')]);
  if (!ctx.alive()) return;
  const category = Object.fromEntries(interests.map((i) => [i.code, i.label]));

  ctx.root.innerHTML = `<div class="page stack lg">
    <div><h1>Мої екскурсії</h1><p class="muted">Нова або змінена екскурсія потрапляє в плани лише після схвалення модератором. Фото додаються до вже збереженої екскурсії.</p></div>
    <div class="grid cols-2"><form class="card" novalidate></form><div class="stack">${tours.length ? ListTools('guide') : ''}<div class="stack" data-list data-rows="guide"></div></div></div></div>`;
  const form = ctx.root.querySelector('form');
  const listBox = ctx.root.querySelector('[data-list]');
  let editing = null; // id екскурсії, яку зараз змінюють
  let months = new Set(ALL_YEAR);

  const drawForm = (v, errors = {}) => {
    form.innerHTML = `<h2>${editing ? 'Зміна екскурсії' : 'Нова екскурсія'}</h2>${Alert(errors.form)}
      ${Select({ label: 'Напрямок', name: 'destination_id', value: v.destination_id, error: errors.destination_id, options: [['', 'Оберіть напрямок'], ...places.map((p) => [p.id, p.name])] })}
      ${Field({ label: 'Назва', name: 'name', value: v.name, error: errors.name, attrs: 'maxlength="150"' })}
      ${Select({ label: 'Категорія', name: 'category', value: v.category, error: errors.category, options: interests.map((i) => [i.code, i.label]) })}
      ${Field({ label: 'Ціна за особу, грн', name: 'price', type: 'number', value: v.price, error: errors.price, attrs: 'min="0" step="0.01"' })}
      ${Field({ label: 'Тривалість, годин', name: 'duration_hours', type: 'number', value: v.duration_hours, error: errors.duration_hours, attrs: 'min="1" max="72"' })}
      ${TextArea({ label: 'Опис', name: 'description', value: v.description, error: errors.description, attrs: 'maxlength="2000"' })}
      <div class="stack" style="gap:8px"><b class="small">Місяці, коли екскурсія проводиться</b>
        <div class="chips">${ALL_YEAR.map((m) => `<button type="button" class="chip" data-month="${m}" aria-pressed="${months.has(m)}">${MONTHS[m - 1]}</button>`).join('')}</div>
        <button type="button" class="btn link" data-months></button>
        ${errors.season_months ? `<span class="error">${esc(errors.season_months)}</span>` : ''}</div>
      <div class="row"><button class="btn">${editing ? 'Зберегти' : 'Додати'}</button>${editing ? '<button type="button" class="btn secondary" data-cancel>Скасувати</button>' : ''}</div>`;
    const cancel = form.querySelector('[data-cancel]');
    if (cancel) cancel.onclick = () => { editing = null; months = new Set(ALL_YEAR); drawForm(BLANK); };
    const all = form.querySelector('[data-months]');
    const mark = () => {
      form.querySelectorAll('[data-month]').forEach((chip) => chip.setAttribute('aria-pressed', months.has(Number(chip.dataset.month))));
      all.textContent = months.size === 12 ? 'Зняти всі' : 'Цілий рік';
    };
    all.onclick = () => { months = new Set(months.size === 12 ? [] : ALL_YEAR); mark(); };
    form.querySelectorAll('[data-month]').forEach((chip) => {
      chip.onclick = () => {
        const month = Number(chip.dataset.month);
        if (!months.delete(month)) months.add(month);
        mark();
      };
    });
    mark();
  };

  listBox.innerHTML = tours.length ? tours.map((t) => `
    <article class="card" data-row="${t.id}"><div class="row"><h2 class="grow">${esc(t.name)}</h2>${Status(t.status)}</div>
      ${t.status === 'rejected' ? Alert(`Причина відхилення: ${t.reject_reason}`) : ''}
      <p class="multiline">${esc(t.description)}</p>
      ${Photos(t.photo_ids, true)}
      ${failure?.id === t.id ? Alert(failure.message) : ''}
      ${t.photo_ids.length < MAX_PHOTOS
        ? `<label class="field">Додати фото (JPG, PNG, WebP, до 5 МБ; ще ${MAX_PHOTOS - t.photo_ids.length})<input type="file" accept="image/jpeg,image/png,image/webp" multiple data-upload="${t.id}"></label>`
        : '<p class="small muted">Додано максимум: 5 фото.</p>'}
      ${KV('Напрямок', esc(t.destination_name))}${KV('Категорія', esc(category[t.category]))}${KV('Ціна', money(t.price))}${KV('Тривалість', `${t.duration_hours} год`)}${KV('Сезон', monthsText(t.season_months))}
      <div class="row"><button class="btn secondary" data-edit="${t.id}">Змінити</button><button class="btn link danger" data-delete="${t.id}">Видалити</button></div></article>`).join('')
    : Empty('Екскурсій ще немає', 'Заповніть форму, щоб додати першу.');

  if (tours.length) bindList(ctx.root, 'guide', tours, guideTourList(category));

  const find = (id) => tours.find((t) => t.id === Number(id));
  failure = null;
  loadPhotos(listBox);

  listBox.querySelectorAll('[data-upload]').forEach((input) => {
    input.onchange = async () => {
      const id = Number(input.dataset.upload);
      input.disabled = true;
      input.insertAdjacentHTML('afterend', '<span class="small muted">Завантажуємо…</span>');
      try {
        for (const file of input.files) {
          if (file.size > MAX_BYTES) throw new Error(`«${file.name}» більше 5 МБ.`);
          await api(`/guide/tours/${id}/photos`, { method: 'POST', file, timeout: 120000 });
        }
      } catch (error) {
        failure = { id, message: error.message };
      }
      if (ctx.alive()) ctx.reload();
    };
  });
  listBox.querySelectorAll('[data-remove-photo]').forEach((button) => {
    button.onclick = async () => {
      const tour = tours.find((t) => t.photo_ids.includes(Number(button.dataset.removePhoto)));
      if (!(await confirmDialog('Видалити це фото?'))) return;
      busy(button, async () => {
        try {
          await api(`/guide/tours/${tour.id}/photos/${button.dataset.removePhoto}`, { method: 'DELETE' });
        } catch (error) {
          failure = { id: tour.id, message: error.message };
        }
        ctx.reload();
      });
    };
  });
  listBox.querySelectorAll('[data-edit]').forEach((button) => {
    button.onclick = () => {
      const tour = find(button.dataset.edit);
      editing = tour.id;
      months = new Set(tour.season_months);
      drawForm({ ...tour, price: Number(tour.price) });
      form.scrollIntoView({ behavior: 'smooth' });
    };
  });
  listBox.querySelectorAll('[data-delete]').forEach((button) => {
    button.onclick = async () => {
      const tour = find(button.dataset.delete);
      if (!(await confirmDialog(`Видалити екскурсію «${tour.name}»?`))) return;
      busy(button, async () => {
        try {
          await api(`/guide/tours/${tour.id}`, { method: 'DELETE' });
          ctx.reload();
        } catch (error) {
          button.closest('article').insertAdjacentHTML('beforeend', Alert(error.message));
        }
      });
    };
  });

  form.onsubmit = (event) => {
    event.preventDefault();
    const entered = Object.fromEntries(new FormData(form));
    const body = { ...entered };
    Object.keys(body).forEach((key) => body[key] === '' && delete body[key]);
    body.season_months = [...months];
    busy(form.querySelector('.btn'), async () => {
      try {
        await api(editing ? `/guide/tours/${editing}` : '/guide/tours', { method: editing ? 'PUT' : 'POST', body });
        ctx.reload();
      } catch (error) {
        if (!ctx.alive()) return;
        drawForm(entered, Object.keys(error.fields).length ? error.fields : { form: error.message });
      }
    });
  };

  drawForm(BLANK);
}
