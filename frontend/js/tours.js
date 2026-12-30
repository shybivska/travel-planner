// Блок «Екскурсії в цьому напрямку» та вікно однієї екскурсії.
import { api } from './api.js';
import { Alert, busy, esc, Field, KV, Sourced, TextArea, todayIso } from './components.js';
import { tourList } from './lists.js';
import { bindList, ListTools } from './listtools.js';
import { monthsText } from './season.js';
import { loadPhotos, Photos } from './photos.js';

/** Екскурсії напрямку разом із назвами категорій для фільтра. */
export async function loadTours(tripId) {
  const [data, interests] = await Promise.all([api(`/trips/${tripId}/tours`), api('/interests')]);
  return { ...data, labels: Object.fromEntries(interests.map((i) => [i.code, i.label])) };
}
const published = (data) => data.tours.filter((t) => t.available);

/** Назва, яку можна натиснути, щоб відкрити вікно екскурсії. */
export const TourLink = (id, name) => `<button type="button" class="tour-link" data-tour="${id}">${esc(name)}</button>`;

export const ToursBlock = (data) => `
  <section class="card no-print"><h2>Екскурсії в цьому напрямку</h2>
    ${published(data).length ? `${ListTools('tours')}<div data-rows="tours">${published(data).map((t) => `<div class="kv" data-row="${t.id}"><span>${TourLink(t.id, t.name)}${t.in_plan ? ' <span class="badge status-approved">у плані</span>' : ''}${t.in_season ? '' : ' <span class="badge">не сезон</span>'}</span><b>${Sourced(t.price)}</b></div>`).join('')}</div>` : '<p class="muted">Схвалених екскурсій немає.</p>'}
    <p class="small muted">Ціна за особу. Натисніть на назву, щоб побачити опис і фото.</p></section>`;

/** Підключає всі назви на екрані; після зміни плану екран перемальовується. */
export function bindTours(ctx, tripId, data) {
  bindList(ctx.root, 'tours', published(data), tourList(published(data), data.labels));
  ctx.root.querySelectorAll('[data-tour]').forEach((button) => {
    const tour = data.tours.find((t) => t.id === Number(button.dataset.tour));
    if (tour) button.onclick = () => openTour(ctx, tripId, data, tour);
  });
}

function openTour(ctx, tripId, trip, tour) {
  const hasPlan = trip.has_plan;
  const canToggle = hasPlan && (tour.in_plan || tour.in_season);
  const dialog = document.createElement('dialog');
  dialog.className = 'tour';
  dialog.innerHTML = `<div class="stack"><h2>${esc(tour.name)}</h2>
    ${tour.available ? '' : '<p class="note">Екскурсію змінено або прибрано з каталогу. У вашому плані вона лишається зі старою ціною.</p>'}
    ${tour.description ? `<p class="multiline">${esc(tour.description)}</p>` : ''}
    ${Photos(tour.photo_ids)}
    <div>${KV('Ціна за особу', Sourced(tour.price))}${KV('Тривалість', `${tour.duration_hours} год`)}${KV('Сезон', monthsText(tour.season_months))}${KV('Гід', tour.guide_name ? esc(tour.guide_name) : 'без гіда (тестові дані)')}</div>
    <div data-booking></div>
    <div data-error></div>
    ${hasPlan ? '' : '<p class="small muted">Щоб додати екскурсію, спочатку оберіть варіант плану.</p>'}
    ${canToggle || !hasPlan ? '' : '<p class="note">У дати подорожі ця екскурсія не проводиться, тому додати її не можна.</p>'}
    <div class="row">${canToggle ? `<button type="button" class="btn grow" data-toggle>${tour.in_plan ? 'Прибрати з плану' : 'Додати в план'}</button>` : ''}
      ${tour.bookable ? '<button type="button" class="btn grow" data-book>Забронювати</button>' : ''}
      <button type="button" class="btn secondary grow" data-close>Закрити</button></div></div>`;
  document.body.append(dialog);
  dialog.addEventListener('close', () => dialog.remove());
  dialog.querySelector('[data-close]').onclick = () => dialog.close();
  dialog.showModal();
  loadPhotos(dialog);

  const book = dialog.querySelector('[data-book]');
  if (book) {
    book.onclick = () => {
      book.remove();
      bookingForm(dialog.querySelector('[data-booking]'), trip, tour);
    };
  }
  const toggle = dialog.querySelector('[data-toggle]');
  if (!toggle) return;
  toggle.onclick = () => busy(toggle, async () => {
    try {
      await api(`/trips/${tripId}/tours/${tour.id}`, { method: tour.in_plan ? 'DELETE' : 'POST' });
    } catch (error) {
      dialog.querySelector('[data-error]').innerHTML = Alert(error.message);
      return;
    }
    dialog.close();
    if (!ctx.alive()) return;
    const position = scrollY; // перерахунок не повинен відкидати на початок
    await ctx.reload();
    scrollTo(0, position);
  });
}

/** Заявка гіду: дата в межах подорожі, кількість людей, повідомлення. */
function bookingForm(box, trip, tour) {
  const today = todayIso();
  const from = trip.start_date > today ? trip.start_date : today;
  const draw = (v, errors = {}) => {
    box.innerHTML = `<form class="stack" novalidate><h2>Заявка гіду</h2>${Alert(errors.form)}
      ${Field({ label: 'Дата', name: 'visit_date', type: 'date', value: v.visit_date, error: errors.visit_date, attrs: `min="${from}" max="${trip.end_date}"` })}
      ${Field({ label: 'Кількість людей', name: 'people', type: 'number', value: v.people, error: errors.people, attrs: 'min="1" max="20"' })}
      ${TextArea({ label: 'Повідомлення (необов’язково)', name: 'message', value: v.message, error: errors.message, attrs: 'maxlength="1000"' })}
      <p class="small muted">Гід підтвердить або відхилить заявку. Оплати на сайті немає.</p><button class="btn">Надіслати заявку</button></form>`;
    const form = box.querySelector('form');
    form.onsubmit = (event) => {
      event.preventDefault();
      const entered = Object.fromEntries(new FormData(form));
      if (entered.visit_date && (entered.visit_date < from || entered.visit_date > trip.end_date)) {
        draw(entered, { visit_date: 'Оберіть день у межах подорожі' });
        return;
      }
      const body = { ...entered, activity_id: tour.id };
      Object.keys(body).forEach((key) => body[key] === '' && delete body[key]);
      busy(form.querySelector('.btn'), async () => {
        try {
          const booking = await api('/bookings', { method: 'POST', body });
          box.innerHTML = `<p class="note" role="status">Заявку надіслано. <a href="#/bookings/${booking.id}">Відкрити заявку</a></p>`;
        } catch (error) {
          draw(entered, Object.keys(error.fields).length ? error.fields : { form: error.message });
        }
      });
    };
  };
  draw({ visit_date: from, people: trip.people, message: '' });
  box.scrollIntoView({ behavior: 'smooth', block: 'center' });
}
