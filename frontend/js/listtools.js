// Поля пошуку, фільтра й сортування над списком.
// Картки не перемальовуються, а ховаються й переставляються: кнопки та фото лишаються робочими.
import { session } from './api.js';
import { Field, Select } from './components.js';
import { arrange } from './lists.js';

const saved = new Map(); // вибір користувача переживає перемальовування екрана
const options = (list) => list.map(([code, label]) => [code, label]);

/** Поля для списку key. Самі рядки мають лежати в [data-rows="key"] з атрибутом data-row="id". */
export const ListTools = (key) => `<div class="tools no-print" data-tools="${key}"></div>
  <p class="small muted no-print" data-shown="${key}" aria-live="polite"></p>`;

export function bindList(root, key, rows, spec, summary = () => '') {
  const tools = root.querySelector(`[data-tools="${key}"]`);
  const box = root.querySelector(`[data-rows="${key}"]`);
  const shown = root.querySelector(`[data-shown="${key}"]`);
  if (!tools || !box) return;

  const memory = `${session.token} ${key}`; // інший користувач починає з чистих полів
  const state = saved.get(memory) ?? {};
  tools.innerHTML = Field({ label: 'Пошук', name: 'query', type: 'search', value: state.query, attrs: 'maxlength="100"' })
    + Select({ label: 'Показати', name: 'filter', value: state.filter, options: options(spec.filters) })
    + Select({ label: 'Сортувати', name: 'sort', value: state.sort, options: options(spec.sorts) });

  const elements = new Map([...box.children].map((element) => [element.dataset.row, element]));
  const apply = () => {
    const found = arrange(rows, spec, state);
    const visible = found.map((row) => elements.get(String(row.id)));
    const order = [...visible, ...[...elements.values()].filter((element) => !visible.includes(element))];
    // переставляємо лише за потреби, щоб анімація не починалася з кожною літерою
    if (order.some((element, i) => box.children[i] !== element)) box.append(...order);
    elements.forEach((element) => { element.hidden = !visible.includes(element); });
    shown.textContent = found.length ? `Показано ${found.length} з ${rows.length}${summary(found)}` : 'Нічого не знайдено. Змініть пошук або фільтр.';
  };
  tools.oninput = (event) => {
    state[event.target.name] = event.target.value;
    saved.set(memory, state);
    apply();
  };
  apply();
}
