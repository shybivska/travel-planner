import { api } from '../api.js';
import { Alert, busy, ErrorBox, esc, KV, Loading, money, shortDate } from '../components.js';
import { CATEGORIES, itemName, VARIANTS } from '../labels.js';

export default async function variants(ctx) {
  const trip = await api(`/trips/${ctx.id}`);
  if (!ctx.alive()) return;
  const head = `<div><h1>${esc(trip.destination_name)}: варіанти</h1><p class="muted">${shortDate(trip.start_date)} – ${shortDate(trip.end_date)} · людей: ${trip.people} · бюджет ${money(trip.budget)}</p></div>`;
  ctx.root.innerHTML = `<div class="page stack lg">${head}<div class="card">${Loading('Прогнозуємо ціни та підбираємо варіанти…')}</div></div>`;

  let plan;
  try {
    plan = await api(`/trips/${trip.id}/optimize`, { method: 'POST', timeout: 60000 });
  } catch (error) {
    if (!ctx.alive()) return;
    ctx.root.innerHTML = `<div class="page narrow stack lg">${head}<div class="card">${ErrorBox(error)}<a class="btn secondary" href="#/edit/${trip.id}">Змінити подорож</a></div></div>`;
    ctx.root.querySelector('[data-retry]').onclick = ctx.reload;
    return;
  }
  if (!ctx.alive()) return;

  if (!plan.feasible) {
    ctx.root.innerHTML = `<div class="page narrow stack lg">${head}<div class="card"><h1 style="color:var(--red)">Бюджету не вистачає</h1>
      ${KV('Ваш бюджет', money(plan.budget))}${KV('Мінімальна сума', money(plan.min_required), true)}${KV('Не вистачає', money(plan.shortfall))}
      <div class="row"><a class="btn" href="#/edit/${trip.id}">Змінити бюджет</a><a class="btn secondary" href="#/trips">Мої подорожі</a></div></div></div>`;
    return;
  }

  const block = (variant, category) => {
    const items = variant.items.filter((i) => i.category === category.key);
    if (!items.length) return '';
    const sum = items.reduce((total, i) => total + i.total, 0);
    return `<div>${KV(`<strong>${category.name}</strong>`, money(sum))}${items.map((i) => `<p class="small muted">${esc(itemName(i))} · ${money(i.unit_price)} × ${i.quantity}</p>`).join('')}</div>`;
  };

  ctx.root.innerHTML = `<div class="page stack lg">${head}<div data-error></div><div class="grid cols-3">${plan.variants.map((v) => `
    <article class="card ${v.name === 'balanced' ? 'best' : ''}"><h2>${VARIANTS[v.name]}</h2>
      ${CATEGORIES.map((c) => block(v, c)).join('')}
      ${KV('Сума', money(v.total), true)}${KV('Залишок', money(v.remaining))}${KV('Оцінка корисності', Math.round(v.utility * 10) / 10)}
      <button class="btn ${v.name === 'balanced' ? '' : 'secondary'}" data-variant="${v.name}">Обрати</button></article>`).join('')}</div>
    <p class="small muted">Ціни житла й транспорту спрогнозовано за історією з тестових даних; харчування та розваги з тестового довідника.</p></div>`;

  ctx.root.querySelectorAll('[data-variant]').forEach((button) => {
    button.onclick = () => busy(button, async () => {
      try {
        await api(`/trips/${trip.id}/items`, { method: 'PUT', body: { variant: button.dataset.variant }, timeout: 60000 });
        location.hash = `#/trip/${trip.id}`;
      } catch (error) {
        ctx.root.querySelector('[data-error]').innerHTML = Alert(error.message);
      }
    });
  });
}
