import assert from 'node:assert/strict';
import { test } from 'node:test';
import { arrange, expenseList, guideTourList, tourList, tripList } from '../js/lists.js';

const ids = (rows) => rows.map((r) => r.id);
const trips = [
  { id: 1, title: 'Відпустка', destination_name: 'Рим', start_date: '2027-05-01', end_date: '2027-05-05', budget: '9000.00', planned_total: '8000' },
  { id: 2, title: 'Вихідні', destination_name: 'Івано-Франківськ', start_date: '2026-01-10', end_date: '2026-01-12', budget: '10000.00', planned_total: null },
  { id: 3, title: 'Сім’я на морі', destination_name: 'Одеса', start_date: '2027-01-01', end_date: '2027-01-04', budget: '500.00', planned_total: null },
];
const find = (choice) => ids(arrange(trips, tripList('2027-01-04'), choice));

test('без вибору: усі, за датою; вхідний масив не змінюється', () => {
  assert.deepEqual(find(), [2, 3, 1]);
  assert.deepEqual(ids(trips), [1, 2, 3]);
});

test('пошук: регістр, кілька слів у будь-якому порядку, різні апострофи', () => {
  assert.deepEqual(find({ query: ' РИМ ' }), [1]);
  assert.deepEqual(find({ query: 'рим відп' }), [1]);
  assert.deepEqual(find({ query: "сім'я" }), [3]);
  assert.deepEqual(find({ query: '.*' }), []);
});

test('фільтри подорожей', () => {
  assert.deepEqual(find({ filter: 'future' }), [3, 1]); // остання доба ще не минула
  assert.deepEqual(find({ filter: 'past' }), [2]);
  assert.deepEqual(find({ filter: 'planned' }), [1]);
  assert.deepEqual(find({ filter: 'waiting', query: 'одеса' }), [3]);
});

test('бюджет сортується як число, назви за українською абеткою', () => {
  assert.deepEqual(find({ sort: 'budget' }), [3, 1, 2]);
  assert.deepEqual(find({ sort: 'budget-desc' }), [2, 1, 3]);
  assert.deepEqual(find({ sort: 'date-desc' }), [1, 3, 2]);
  assert.deepEqual(find({ sort: 'name' }), [2, 3, 1]); // І, О, Р
});

test('невідомий збережений вибір не ламає список', () => {
  assert.deepEqual(find({ filter: 'зникла', sort: 'зникло' }), [2, 3, 1]);
});

test('витрати: категорія, пошук за назвою категорії, порожній опис', () => {
  const rows = [
    { id: 1, category: 'food', amount: '90.50', spent_on: '2026-12-02', note: null },
    { id: 2, category: 'other', amount: '1000.00', spent_on: '2026-12-01', note: 'Сувеніри' },
  ];
  const run = (choice) => ids(arrange(rows, expenseList(), choice));
  assert.deepEqual(run(), [2, 1]);
  assert.deepEqual(run({ query: 'харч' }), [1]);
  assert.deepEqual(run({ query: 'null' }), []);
  assert.deepEqual(run({ filter: 'other' }), [2]);
  assert.deepEqual(run({ sort: 'amount' }), [1, 2]);
});

test('екскурсії: у фільтрі лише наявні категорії', () => {
  const labels = { culture: 'Культура', food: 'Гастрономія', beach: 'Пляж' };
  const tours = [
    { id: 1, name: 'Музей', description: '', category: 'culture', price: 300, duration_hours: 2, in_plan: false, status: 'approved', destination_name: 'Рим' },
    { id: 2, name: 'Дегустація', description: 'Вино', category: 'food', price: 50, duration_hours: 4, in_plan: true, status: 'pending', destination_name: 'Прага' },
  ];
  const spec = tourList(tours, labels);
  assert.deepEqual(spec.filters.map(([code]) => code), ['all', 'in-plan', 'culture', 'food']);
  assert.deepEqual(ids(arrange(tours, spec)), [2, 1]);
  assert.deepEqual(ids(arrange(tours, spec, { filter: 'in-plan' })), [2]);
  assert.deepEqual(ids(arrange(tours, spec, { query: 'вино' })), [2]);
  assert.deepEqual(ids(arrange(tours, spec, { sort: 'price-desc' })), [1, 2]);
  assert.deepEqual(ids(arrange(tours, guideTourList(labels), { filter: 'approved', query: 'рим' })), [1]);
  assert.deepEqual(ids(arrange(tours, guideTourList(labels))), [2, 1]);
});
