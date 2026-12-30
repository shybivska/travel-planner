import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ALL_YEAR, monthsText, seasonNote } from '../js/season.js';

test('місяці збираються в проміжки, зокрема через Новий рік', () => {
  assert.equal(monthsText(ALL_YEAR), 'цілий рік');
  assert.equal(monthsText([6, 7, 8, 9]), 'червень–вересень');
  assert.equal(monthsText([1, 2, 3, 6, 7, 12]), 'грудень–березень, червень–липень');
  assert.equal(monthsText([5]), 'травень');
  assert.equal(monthsText([1, 3]), 'січень, березень');
});

test('попередження залежить від дат', () => {
  const summer = [6, 7, 8, 9];
  assert.equal(seasonNote(summer, '2027-07-01', '2027-07-10'), '');
  assert.equal(seasonNote(summer, '2027-01-01', '2027-01-10'), 'Ваші дати поза сезоном. Сезон: червень–вересень.');
  assert.match(seasonNote(summer, '2027-09-29', '2027-10-02'), /^Частина подорожі/);
  assert.equal(seasonNote(ALL_YEAR, '2027-01-01', '2027-01-10'), '');
});

test('без дат або з хибними датами попередження немає', () => {
  assert.equal(seasonNote([6], '', ''), '');
  assert.equal(seasonNote([6], '2027-01-10', '2027-01-01'), '');
});
