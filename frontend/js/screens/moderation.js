import { api } from '../api.js';
import { Alert, busy, Empty, esc, Field, KV, money, SAFETY, Select, shortDate, Status, todayIso } from '../components.js';
import { monthsText } from '../season.js';
import { loadPhotos, Photos } from '../photos.js';

const FILTERS = [['pending', 'На перевірці'], ['approved', 'Схвалені'], ['rejected', 'Відхилені']];
let filter = 'pending';

export default async function moderation(ctx) {
  const me = await api('/auth/me');
  if (!ctx.alive()) return;
  if (me.role !== 'moderator') { location.replace('#/trips'); return; }

  const [guides, tours, places] = await Promise.all([
    api(`/moderation/guides?status=${filter}`),
    api(`/moderation/tours?status=${filter}`),
    api('/destinations'),
  ]);
  if (!ctx.alive()) return;

  const actions = (kind, row) => `
    <form class="stack" data-kind="${kind}" data-id="${row.id}" novalidate>
      ${filter === 'rejected' ? '' : Field({ label: 'Причина відхилення', name: 'reason', attrs: 'maxlength="500"' })}
      <div data-error></div>
      <div class="row">${filter === 'approved' ? '' : '<button class="btn" name="approve" value="1">Схвалити</button>'}
        ${filter === 'rejected' ? '' : '<button class="btn secondary" name="approve" value="">Відхилити</button>'}</div>
    </form>`;

  ctx.root.innerHTML = `<div class="page stack lg">
    <div><h1>Модерація</h1><p class="muted">Гіди, їхні екскурсії та безпека напрямків.</p></div>
    <div style="max-width:320px">${Select({ label: 'Показати', name: 'filter', value: filter, options: FILTERS })}</div>
    <h2>Гіди</h2>
    ${guides.length ? `<div class="grid cols-3">${guides.map((g) => `
      <article class="card"><div class="row"><h2 class="grow">${esc(g.full_name || g.email)}</h2>${Status(g.guide_status)}</div>
        <p class="muted">${esc(g.email)}</p>${g.reject_reason ? KV('Причина', esc(g.reject_reason)) : ''}${actions('guides', g)}</article>`).join('')}</div>`
    : Empty('Порожньо', 'Гідів із таким статусом немає.')}
    <h2>Екскурсії</h2>
    ${tours.length ? `<div class="grid cols-2">${tours.map((t) => `
      <article class="card"><div class="row"><h2 class="grow">${esc(t.name)}</h2>${Status(t.status)}</div>
        <p class="multiline">${esc(t.description)}</p>
        ${Photos(t.photo_ids)}
        ${KV('Гід', esc(t.guide_name))}${KV('Напрямок', esc(t.destination_name))}${KV('Ціна за особу', money(t.price))}${KV('Тривалість', `${t.duration_hours} год`)}${KV('Сезон', monthsText(t.season_months))}
        ${t.reject_reason ? KV('Причина', esc(t.reject_reason)) : ''}${actions('tours', t)}</article>`).join('')}</div>`
    : Empty('Порожньо', 'Екскурсій із таким статусом немає.')}
    <h2>Безпека напрямків</h2>
    <div class="grid cols-2"><form class="card" data-safety novalidate></form>
      <section class="card"><p class="small muted">Рівень вказуйте лише за офіційним джерелом, наприклад порадами міністерства закордонних справ. Без джерела напрямок лишається «не перевірено». Небезпечні не пропонуються в «Куди поїхати?».</p>
        <div data-places></div></section></div>
  </div>`;

  loadPhotos(ctx.root);
  bindSafety(ctx.root, places);

  ctx.root.querySelector('select[name=filter]').onchange = (event) => {
    filter = event.target.value;
    ctx.reload();
  };

  ctx.root.querySelectorAll('form[data-kind]').forEach((form) => {
    form.onsubmit = (event) => {
      event.preventDefault();
      const { kind, id } = form.dataset;
      const approve = event.submitter?.value === '1';
      const body = { approve, reason: approve ? null : form.elements.reason.value };
      if (kind === 'tours') body.revision = tours.find((t) => t.id === Number(id)).revision;
      busy(event.submitter, async () => {
        try {
          await api(`/moderation/${kind}/${id}`, { method: 'POST', body });
          ctx.reload();
        } catch (error) {
          form.querySelector('[data-error]').innerHTML = Alert(error.fields.form ?? error.message);
        }
      });
    };
  });
}

/** Форма рівня безпеки та список усіх напрямків поруч. */
function bindSafety(root, places) {
  const form = root.querySelector('[data-safety]');
  const list = root.querySelector('[data-places]');
  let saved = '';

  const drawList = () => {
    list.innerHTML = places.map((p) => `<div class="kv"><span><button type="button" class="tour-link" data-place="${p.id}">${esc(p.name)}</button>
      ${p.safety_source ? `<br><small><a href="${esc(p.safety_source)}" target="_blank" rel="noopener noreferrer">Джерело</a>, ${shortDate(p.safety_checked_on)}</small>` : ''}</span><b>${SAFETY[p.safety_level]}</b></div>`).join('');
    list.querySelectorAll('[data-place]').forEach((button) => {
      button.onclick = () => {
        saved = '';
        drawForm(valuesOf(button.dataset.place));
        form.scrollIntoView({ behavior: 'smooth', block: 'center' });
      };
    });
  };
  const valuesOf = (id) => {
    const place = places.find((p) => p.id === Number(id));
    return { id: place.id, level: place.safety_level, source: place.safety_source ?? '', checked_on: place.safety_checked_on ?? '' };
  };
  const drawForm = (v, errors = {}) => {
    const proof = v.level !== 'unchecked';
    form.innerHTML = `${Alert(errors.form)}
      ${Select({ label: 'Напрямок', name: 'id', value: v.id, options: places.map((p) => [p.id, `${p.name}, ${p.country}`]) })}
      ${Select({ label: 'Рівень', name: 'level', value: v.level, error: errors.level, options: Object.entries(SAFETY) })}
      ${proof ? Field({ label: 'Посилання на джерело', name: 'source', type: 'url', value: v.source, error: errors.source, attrs: 'maxlength="500" placeholder="https://"' })
        + Field({ label: 'Дата перевірки', name: 'checked_on', type: 'date', value: v.checked_on, error: errors.checked_on, attrs: `max="${todayIso()}"` }) : ''}
      <button class="btn">Зберегти</button><p class="small muted" role="status">${saved}</p>`;
    form.elements.id.onchange = (event) => { saved = ''; drawForm(valuesOf(event.target.value)); };
    form.elements.level.onchange = () => { saved = ''; drawForm({ ...v, ...Object.fromEntries(new FormData(form)) }); };
  };
  form.onsubmit = (event) => {
    event.preventDefault();
    const { id, ...entered } = Object.fromEntries(new FormData(form));
    const body = { level: entered.level, source: entered.source || null, checked_on: entered.checked_on || null };
    busy(form.querySelector('.btn'), async () => {
      try {
        const place = await api(`/moderation/destinations/${id}/safety`, { method: 'PUT', body });
        places.splice(places.findIndex((p) => p.id === place.id), 1, place);
        saved = 'Збережено.';
        drawList();
        drawForm(valuesOf(id));
      } catch (error) {
        saved = '';
        drawForm({ source: '', checked_on: '', ...entered, id }, Object.keys(error.fields).length ? error.fields : { form: error.message });
      }
    });
  };
  if (!places.length) return; // база ще порожня
  drawList();
  drawForm(valuesOf(places[0].id));
}
