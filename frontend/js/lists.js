// Пошук, фільтри й сортування списків. Без DOM, тому перевіряється тестами.
import { EXPENSE_CATEGORIES } from './labels.js';

const normal = (text) => String(text ?? '').toLocaleLowerCase('uk').replace(/[’ʼ`]/g, "'");
const byText = (field) => (a, b) => String(a[field] ?? '').localeCompare(String(b[field] ?? ''), 'uk');
const byNumber = (field) => (a, b) => Number(a[field]) - Number(b[field]);
const reversed = (compare) => (a, b) => compare(b, a);

/**
 * Рядки, що відповідають вибору користувача, у потрібному порядку.
 * spec: { text(row), filters: [[код, назва, умова]], sorts: [[код, назва, порівняння]] }.
 * Перший фільтр і перше сортування діють, поки нічого не обрано.
 */
export function arrange(rows, spec, { query = '', filter = '', sort = '' } = {}) {
  const words = normal(query).split(/\s+/).filter(Boolean);
  const pick = (options, code) => (options.find(([key]) => key === code) ?? options[0])[2];
  const matches = pick(spec.filters, filter);
  return rows
    .filter((row) => {
      const text = normal(spec.text(row));
      return matches(row) && words.every((word) => text.includes(word));
    })
    .sort(pick(spec.sorts, sort));
}

const ALL = ['all', 'Усі', () => true];

export const tripList = (today) => ({
  text: (t) => `${t.title} ${t.destination_name}`,
  filters: [
    ALL,
    ['future', 'Поточні й майбутні', (t) => t.end_date >= today],
    ['past', 'Минулі', (t) => t.end_date < today],
    ['planned', 'План обрано', (t) => t.planned_total !== null],
    ['waiting', 'Очікує вибору', (t) => t.planned_total === null],
  ],
  sorts: [
    ['date', 'Дата: спочатку ранні', byText('start_date')],
    ['date-desc', 'Дата: спочатку пізні', reversed(byText('start_date'))],
    ['budget', 'Бюджет: від меншого', byNumber('budget')],
    ['budget-desc', 'Бюджет: від більшого', reversed(byNumber('budget'))],
    ['name', 'Напрямок: А–Я', byText('destination_name')],
  ],
});

const expenseCategory = Object.fromEntries(EXPENSE_CATEGORIES.map((c) => [c.key, c.name]));
export const expenseList = () => ({
  text: (e) => `${e.note ?? ''} ${expenseCategory[e.category]}`,
  filters: [ALL, ...EXPENSE_CATEGORIES.map((c) => [c.key, c.name, (e) => e.category === c.key])],
  sorts: [
    ['date', 'Дата: спочатку ранні', byText('spent_on')],
    ['date-desc', 'Дата: спочатку пізні', reversed(byText('spent_on'))],
    ['amount-desc', 'Сума: від більшої', reversed(byNumber('amount'))],
    ['amount', 'Сума: від меншої', byNumber('amount')],
  ],
});

const tourSorts = [
  ['name', 'Назва: А–Я', byText('name')],
  ['price', 'Ціна: від меншої', byNumber('price')],
  ['price-desc', 'Ціна: від більшої', reversed(byNumber('price'))],
  ['duration', 'Тривалість: від коротшої', byNumber('duration_hours')],
];

/** Екскурсії напрямку; у фільтрі лише ті категорії, які тут є. */
export const tourList = (tours, labels) => ({
  text: (t) => `${t.name} ${t.description} ${labels[t.category] ?? ''}`,
  filters: [
    ALL,
    ['in-plan', 'У плані', (t) => t.in_plan],
    ...Object.keys(labels)
      .filter((code) => tours.some((t) => t.category === code))
      .map((code) => [code, labels[code], (t) => t.category === code]),
  ],
  sorts: tourSorts,
});

/** Власні екскурсії гіда; спочатку нові, як їх повертає сервер. */
export const guideTourList = (labels) => ({
  text: (t) => `${t.name} ${t.description} ${t.destination_name} ${labels[t.category] ?? ''}`,
  filters: [
    ALL,
    ['pending', 'На перевірці', (t) => t.status === 'pending'],
    ['approved', 'Схвалені', (t) => t.status === 'approved'],
    ['rejected', 'Відхилені', (t) => t.status === 'rejected'],
  ],
  sorts: [['new', 'Спочатку нові', reversed(byNumber('id'))], ...tourSorts],
});
