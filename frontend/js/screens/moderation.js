import { api } from '../api.js';
import { Alert, busy, Empty, esc, Field, KV, money, Select, Status } from '../components.js';
import { loadPhotos, Photos } from '../photos.js';

const FILTERS = [['pending', 'На перевірці'], ['approved', 'Схвалені'], ['rejected', 'Відхилені']];
let filter = 'pending';

export default async function moderation(ctx) {
  const me = await api('/auth/me');
  if (!ctx.alive()) return;
  if (me.role !== 'moderator') { location.replace('#/trips'); return; }

  const [guides, tours] = await Promise.all([
    api(`/moderation/guides?status=${filter}`),
    api(`/moderation/tours?status=${filter}`),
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
    <div><h1>Модерація</h1><p class="muted">Гіди та їхні екскурсії.</p></div>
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
        ${KV('Гід', esc(t.guide_name))}${KV('Напрямок', esc(t.destination_name))}${KV('Ціна за особу', money(t.price))}${KV('Тривалість', `${t.duration_hours} год`)}
        ${t.reject_reason ? KV('Причина', esc(t.reject_reason)) : ''}${actions('tours', t)}</article>`).join('')}</div>`
    : Empty('Порожньо', 'Екскурсій із таким статусом немає.')}
  </div>`;

  loadPhotos(ctx.root);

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
