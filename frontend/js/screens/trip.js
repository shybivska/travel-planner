import { api, download } from '../api.js';
import { donut, priceCurve } from '../charts.js';
import { Alert, busy, dayName, esc, KV, money, PlaceNotes, section, shortDate, Source, Sourced, WeatherIcon } from '../components.js';
import { CATEGORIES, itemName, translateKinds, VARIANTS } from '../labels.js';
import { loadPhotos, Photos } from '../photos.js';
import { bindTours, loadTours, TourLink, ToursBlock } from '../tours.js';

export default async function tripScreen(ctx) {
  const [trip, plan, tours] = await Promise.all([api(`/trips/${ctx.id}`), api(`/trips/${ctx.id}/items`), loadTours(ctx.id)]);
  if (!ctx.alive()) return;
  if (!plan.items.length) { location.replace(`#/variants/${trip.id}`); return; }
  const place = await api(`/destinations/${trip.destination_id}`);
  if (!ctx.alive()) return;

  const sumOf = (key, field) => plan.items.filter((i) => i.category === key).reduce((s, i) => s + Number(i[field]), 0);
  const sums = CATEGORIES.map((c) => ({
    ...c,
    value: sumOf(c.key, 'total'),
    live: sumOf(c.key, 'live_total'),
  })).filter((c) => c.value > 0);
  const total = Number(plan.total);
  const rest = Number(trip.budget) - total;

  ctx.root.innerHTML = `<div class="page stack lg">
    <div class="row"><div class="grow"><h1>${esc(trip.title)}</h1><p class="muted">${esc(trip.destination_name)} · ${shortDate(trip.start_date)} – ${shortDate(trip.end_date)} · людей: ${trip.people}</p></div>
      <a class="btn secondary no-print" href="#/variants/${trip.id}">Інший варіант</a><a class="btn secondary no-print" href="#/live/${trip.id}">Живі ціни</a>
      <a class="btn secondary no-print" href="#/expenses/${trip.id}">Витрати</a><button class="btn no-print" data-pdf>Завантажити PDF</button></div><div data-error></div>
    ${PlaceNotes(place, trip.start_date, trip.end_date)}
    <div class="grid cols-2">
      <section class="card"><h2>Обраний план${trip.plan_variant ? `: ${VARIANTS[trip.plan_variant]}` : ''}</h2>
        ${plan.items.map((i) => KV(`${i.category === 'activity' ? TourLink(i.item_id, i.name) : esc(itemName(i))}<br><small>${money(i.unit_price)} × ${i.quantity}${i.price_note ? `<br>${esc(i.price_note)}` : ''}</small>`, Sourced(i.total, i.live_total)) + Photos(i.photo_ids)).join('')}
        ${KV('Разом', Sourced(total, plan.live_total), true)}${KV('Бюджет', money(trip.budget))}${KV(rest < 0 ? 'Не вистачає' : 'Залишок', money(Math.abs(rest)))}</section>
      <section class="card"><h2>Бюджет за категоріями</h2><div class="row"><div class="donut"><canvas aria-label="Бюджет за категоріями" role="img"></canvas><b>${money(total)}</b></div><div class="legend stack">
        ${sums.map((c) => `<div class="row"><span class="dot" style="background:${c.color}"></span><span class="grow">${c.name}</span><b>${money(c.value)} · ${total ? Math.round((c.value / total) * 100) : 0}%</b>${Source(c.value, c.live)}</div>`).join('')}</div></div></section>
      <section class="card"><h2>Прогноз цін</h2><div class="stack" data-curve></div></section>
      <section class="card"><h2>Сума в інших валютах</h2><div class="stack" data-currency></div></section>
    </div>
    ${ToursBlock(tours)}
    <section class="card"><h2>Погода по днях</h2><div class="stack" data-weather></div></section></div>`;

  donut(ctx.root.querySelector('.donut canvas'), sums);
  loadPhotos(ctx.root);
  bindTours(ctx, trip.id, tours);

  const at = (name) => ctx.root.querySelector(`[data-${name}]`);
  section(at('curve'), () => api(`/trips/${trip.id}/price-curve`, { timeout: 60000 }), drawCurve);
  section(at('currency'), () => Promise.all(['EUR', 'PLN'].map((code) => api(`/currency/convert?amount=${total.toFixed(2)}&currency=${code}`))), (element, answers) => drawCurrency(element, answers, Source(total, plan.live_total)));
  section(at('weather'), () => api(`/trips/${trip.id}/weather`, { timeout: 30000 }), drawWeather);

  const button = at('pdf');
  button.onclick = () => busy(button, async () => {
    at('error').innerHTML = '';
    try {
      await download(`/trips/${trip.id}/report.pdf`, `Подорож ${trip.destination_name} ${trip.start_date}.pdf`);
    } catch (error) {
      at('error').innerHTML = Alert(error.message);
    }
  });
}

function drawCurve(element, data) {
  if (!data.series.length) {
    element.innerHTML = '<p class="muted">Для обраних варіантів замало історії цін.</p>';
    return;
  }
  // за 3 дні до поїздки й менше точка одна: без реальної історії малювати нічого
  const hasChart = (s) => s.points.length > 1 || s.history.length > 1;
  const charts = data.series.filter(hasChart);
  element.innerHTML = data.series.map((s) => `
    <div class="stack" style="gap:8px"><b>${esc(translateKinds(s.name))} · ${s.unit}</b>
      ${s.points.length > 1 ? '' : '<p>До поїздки замало днів, щоб порівняти дні бронювання.</p>'}
      ${hasChart(s) ? `<div class="chart-box"><canvas role="img" aria-label="Прогноз: ${money(s.points[0].price)} зараз"></canvas></div>` : ''}
      <p>Забронювати зараз: ≈ ${money(s.points[0].price)} ${Source(s.points[0].price, s.points[0].price * s.live_share)}</p>
      <p class="small muted">Середня похибка моделі на тестових даних ${s.mape}%.${s.calibrated ? ' Рівень прогнозу за реальною ціною, форма кривої з тестової історії.' : ''}${s.history.length > 1 ? ' Помаранчева лінія: реальна історія найдешевшого перельоту з Google Flights разом із дорогою зі Львова за тестовою ціною.' : ''}</p></div>`).join('')
    + `<p class="small muted">${charts.length ? 'Вісь: день бронювання. Смуга показує можливий розкид. ' : ''}Прогноз навчено на тестовій історії цін, не реальній.</p>`;
  element.querySelectorAll('canvas').forEach((canvas, i) => priceCurve(canvas, charts[i].points, charts[i].history));
}

function drawCurrency(element, answers, source) {
  const symbols = { EUR: '€', PLN: 'zł' };
  element.innerHTML = answers.map((a) => (a.available
    ? KV(a.currency, `≈ ${Number(a.converted).toLocaleString('uk-UA')} ${symbols[a.currency]}`, true)
    : KV(a.currency, 'недоступно'))).join('')
    + `<p>Сума плану: ${source}</p><p class="small muted">${esc(answers[0].message)} Національний банк України.</p>`;
}

function drawWeather(element, weather) {
  const attribution = `<p class="small muted"><a href="${esc(weather.attribution.url)}" target="_blank" rel="noopener">${esc(weather.attribution.text)}</a> (${esc(weather.attribution.license)})</p>`;
  element.innerHTML = `<p class="small muted">${esc(weather.message)}</p>`
    + (weather.days.length ? `<div class="weather days">${weather.days.map((d) => `
      <div class="day ${d.source === 'last_year' ? 'past-year' : ''}"><b class="small">${dayName(d.date)}</b>${WeatherIcon(d.code)}<b>${Math.round(d.temp_max)}°</b><span class="muted small">${Math.round(d.temp_min)}°</span><span class="small">${esc(d.description)}</span><span class="small muted">${esc(d.label)}</span></div>`).join('')}</div>` : '')
    + attribution;
}
