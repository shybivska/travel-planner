import { api } from '../api.js';
import { Alert, busy, confirmDialog, ErrorBox, esc, KV, Loading, money, PlaceNotes, shortDate, Source, Sourced } from '../components.js';
import { CATEGORIES, itemName, VARIANTS } from '../labels.js';
import { bindTours, loadTours, TourLink, ToursBlock } from '../tours.js';

export default async function variants(ctx) {
  const trip = await api(`/trips/${ctx.id}`);
  const place = await api(`/destinations/${trip.destination_id}`);
  if (!ctx.alive()) return;
  const head = `<div><h1>${esc(trip.destination_name)}: варіанти</h1><p class="muted">${shortDate(trip.start_date)} – ${shortDate(trip.end_date)} · людей: ${trip.people} · бюджет ${money(trip.budget)}</p></div>${PlaceNotes(place, trip.start_date, trip.end_date)}`;
  ctx.root.innerHTML = `<div class="page stack lg">${head}<div class="card">${Loading('Запитуємо реальні ціни та підбираємо варіанти, це може тривати до хвилини…')}</div></div>`;

  let plan;
  try {
    plan = await api(`/trips/${trip.id}/optimize`, { method: 'POST', timeout: 90000 });
  } catch (error) {
    if (!ctx.alive()) return;
    ctx.root.innerHTML = `<div class="page narrow stack lg">${head}<div class="card">${ErrorBox(error)}<a class="btn secondary" href="#/edit/${trip.id}">Змінити подорож</a></div></div>`;
    ctx.root.querySelector('[data-retry]').onclick = ctx.reload;
    return;
  }
  const [tours, saved] = await Promise.all([loadTours(trip.id), api(`/trips/${trip.id}/items`)]);
  if (!ctx.alive()) return;
  const manual = saved.items.filter((i) => i.manual).map((i) => i.name);

  const legend = `<p class="small muted">«Реальна»: ціна з Google Flights або Google Hotels за останню добу. «Тестова»: вигадані дані та прогноз за ними.${plan.price_notes.length ? ` ${esc(plan.price_notes.join('. '))}.` : ''}</p>`;

  if (!plan.feasible) {
    ctx.root.innerHTML = `<div class="page narrow stack lg">${head}<div class="card"><h1 style="color:var(--red)">Бюджету не вистачає</h1>
      ${KV('Ваш бюджет', money(plan.budget))}${KV('Мінімальна сума', Sourced(plan.min_required, plan.min_live), true)}${KV('Не вистачає', money(plan.shortfall))}
      <div class="row"><a class="btn" href="#/edit/${trip.id}">Змінити бюджет</a><a class="btn secondary" href="#/trips">Мої подорожі</a></div>${legend}</div>${ToursBlock(tours)}</div>`;
    bindTours(ctx, trip.id, tours);
    return;
  }

  const block = (variant, category) => {
    const items = variant.items.filter((i) => i.category === category.key);
    if (!items.length) return '';
    const sum = (field) => items.reduce((total, i) => total + i[field], 0);
    return `<div>${KV(`<strong>${category.name}</strong>`, Sourced(sum('total'), sum('live_total')))}${items.map((i) => `<p class="small muted">${i.category === 'activity' ? TourLink(i.item_id, i.name) : esc(itemName(i))} · ${money(i.unit_price)} × ${i.quantity} ${Source(i.total, i.live_total)}${i.price_note ? `<br>${esc(i.price_note)}` : ''}</p>`).join('')}</div>`;
  };

  ctx.root.innerHTML = `<div class="page stack lg">${head}<div data-error></div><div class="grid cols-3">${plan.variants.map((v) => `
    <article class="card ${v.name === 'balanced' ? 'best' : ''}"><h2>${VARIANTS[v.name]}</h2>
      ${CATEGORIES.map((c) => block(v, c)).join('')}
      ${KV('Сума', Sourced(v.total, v.live_total), true)}${KV('Залишок', money(v.remaining))}${KV('Оцінка корисності', Math.round(v.utility * 10) / 10)}
      <button class="btn ${v.name === 'balanced' ? '' : 'secondary'}" data-variant="${v.name}">Обрати</button></article>`).join('')}</div>
    ${legend}${ToursBlock(tours)}</div>`;
  bindTours(ctx, trip.id, tours);

  ctx.root.querySelectorAll('[data-variant]').forEach((button) => {
    button.onclick = () => busy(button, async () => {
      if (manual.length && !(await confirmDialog(`Додані вручну екскурсії зникнуть з плану: ${manual.join(', ')}. Обрати цей варіант?`))) return;
      try {
        await api(`/trips/${trip.id}/items`, { method: 'PUT', body: { variant: button.dataset.variant }, timeout: 60000 });
        location.hash = `#/trip/${trip.id}`;
      } catch (error) {
        ctx.root.querySelector('[data-error]').innerHTML = Alert(error.message);
      }
    });
  });
}
