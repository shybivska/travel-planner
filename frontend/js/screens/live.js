import { api } from '../api.js';
import { Alert, Badge, busy, Empty, esc, Loading, money, section, shortDate } from '../components.js';
import { kindName, translateKinds } from '../labels.js';

export default async function live(ctx) {
  const [trip, plan] = await Promise.all([api(`/trips/${ctx.id}`), api(`/trips/${ctx.id}/items`)]);
  if (!ctx.alive()) return;
  ctx.root.innerHTML = `<div class="page stack lg"><a href="#/trip/${trip.id}">← До подорожі</a>
    <div class="row"><div class="grow"><h1>Живі ціни</h1><p class="muted">${esc(trip.destination_name)} · ${shortDate(trip.start_date)} – ${shortDate(trip.end_date)}</p></div>
      <button class="btn" data-check>Перевірити живі ціни</button></div>
    <p class="note">Живі ціни лише для порівняння. Додати їх у план не можна. Кнопка може витратити до 2 запитів зі спільного місячного ліміту.</p>
    <div data-error></div><div class="stack lg" data-prices></div></div>`;

  const container = ctx.root.querySelector('[data-prices]');
  const draw = (element, data) => { element.innerHTML = view(data, plan); };
  // GET читає лише кеш і базу: платних запитів не робить
  section(container, () => api(`/trips/${trip.id}/prices`, { timeout: 60000 }), draw);

  const button = ctx.root.querySelector('[data-check]');
  button.onclick = () => busy(button, async () => {
    const error = ctx.root.querySelector('[data-error]');
    error.innerHTML = Loading('Запитуємо живі ціни, це може тривати до хвилини…');
    try {
      const data = await api(`/trips/${trip.id}/prices/live`, { method: 'POST', timeout: 90000 });
      if (!ctx.alive()) return;
      error.innerHTML = '';
      draw(container, data);
    } catch (e) {
      error.innerHTML = Alert(e.message);
    }
  });
}

function view(data, plan) {
  const planned = (category) => plan.items.filter((i) => i.category === category).reduce((s, i) => s + Number(i.total), 0);
  const groups = [
    ['transport', 'Транспорт', data.transport],
    ['accommodation', 'Житло', data.hotels],
  ];

  const summary = groups.map(([category, name, group]) => {
    const best = group.offers[0]; // бекенд сортує від найдешевшої
    const mine = planned(category);
    const difference = best && mine ? best.total - mine : null;
    return `<tr><td>${name}</td><td>${mine ? money(mine) : '—'}</td><td><b>${best ? money(best.total) : '—'}</b></td>
      <td>${difference === null ? '—' : (difference > 0 ? '+' : difference < 0 ? '−' : '') + money(Math.abs(difference))}</td><td>${Badge(best?.source === 'live')}</td></tr>`;
  }).join('');

  const details = (offer) => {
    if (offer.flight_price != null) return `переліт ${money(offer.flight_price)} (жива ціна) + ${kindName(offer.ground_kind)} зі Львова ${money(offer.ground_price)} (тестові дані)`;
    if (offer.price_per_night != null) return `${money(offer.price_per_night)} за ніч × номерів: ${offer.rooms}${offer.rating ? ` · рейтинг ${offer.rating}` : ''}`;
    return `${money(offer.price_per_person)} на особу`;
  };

  const offers = ([, name, group]) => `<section class="card"><div class="row"><h2 class="grow">${name}</h2>${Badge(group.source === 'live')}</div>
    ${group.note ? `<p class="small muted">${esc(group.note)}</p>` : ''}
    ${group.fetched_at ? `<p class="small muted">Отримано ${new Date(group.fetched_at).toLocaleString('uk-UA')}</p>` : ''}
    ${group.offers.length ? `<div>${group.offers.map((o) => `<div class="expense"><div><strong>${esc(translateKinds(o.name))}</strong><br><span class="small muted">${details(o)}</span><br>${Badge(o.source === 'live')}</div><b>${money(o.total)}</b></div>`).join('')}</div>`
    : Empty('Пропозицій немає', 'Для цих параметрів нічого порівнювати.')}</section>`;

  return `<section class="card"><h2>План і найдешевша пропозиція</h2><div class="table-wrap"><table><thead><tr><th>Стаття</th><th>У плані</th><th>Найдешевше зараз</th><th>Різниця</th><th>Джерело</th></tr></thead><tbody>${summary}</tbody></table></div></section>
    <div class="grid cols-2">${groups.map(offers).join('')}</div>
    <p class="small muted">Використано запитів цього місяця: ${data.searches_used} з ${data.searches_limit}. ${esc(data.rate_attribution.text)}.</p>`;
}
