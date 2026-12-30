// Блок «Екскурсії в цьому напрямку» та вікно однієї екскурсії.
import { api } from './api.js';
import { Alert, busy, esc, KV, Sourced } from './components.js';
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
    if (tour) button.onclick = () => openTour(ctx, tripId, data.has_plan, tour);
  });
}

function openTour(ctx, tripId, hasPlan, tour) {
  const canToggle = hasPlan && (tour.in_plan || tour.in_season);
  const dialog = document.createElement('dialog');
  dialog.className = 'tour';
  dialog.innerHTML = `<div class="stack"><h2>${esc(tour.name)}</h2>
    ${tour.available ? '' : '<p class="note">Екскурсію змінено або прибрано з каталогу. У вашому плані вона лишається зі старою ціною.</p>'}
    ${tour.description ? `<p class="multiline">${esc(tour.description)}</p>` : ''}
    ${Photos(tour.photo_ids)}
    <div>${KV('Ціна за особу', Sourced(tour.price))}${KV('Тривалість', `${tour.duration_hours} год`)}${KV('Сезон', monthsText(tour.season_months))}${KV('Гід', tour.guide_name ? esc(tour.guide_name) : 'без гіда (тестові дані)')}</div>
    <div data-error></div>
    ${hasPlan ? '' : '<p class="small muted">Щоб додати екскурсію, спочатку оберіть варіант плану.</p>'}
    ${canToggle || !hasPlan ? '' : '<p class="note">У дати подорожі ця екскурсія не проводиться, тому додати її не можна.</p>'}
    <div class="row">${canToggle ? `<button type="button" class="btn grow" data-toggle>${tour.in_plan ? 'Прибрати з плану' : 'Додати в план'}</button>` : ''}
      <button type="button" class="btn secondary grow" data-close>Закрити</button></div></div>`;
  document.body.append(dialog);
  dialog.addEventListener('close', () => dialog.remove());
  dialog.querySelector('[data-close]').onclick = () => dialog.close();
  dialog.showModal();
  loadPhotos(dialog);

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
