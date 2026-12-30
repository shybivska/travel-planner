// Місяці сезону: підписи й попередження. Без звернень до сторінки, тому легко тестується.
export const MONTHS = ['січень', 'лютий', 'березень', 'квітень', 'травень', 'червень', 'липень', 'серпень', 'вересень', 'жовтень', 'листопад', 'грудень'];
export const ALL_YEAR = MONTHS.map((_, i) => i + 1);

/** [12, 1, 2, 6] -> «грудень–лютий, червень»; рік замкнений у коло. */
export function monthsText(months) {
  const set = new Set(months);
  if (set.size === 12) return 'цілий рік';
  const next = (m) => (m % 12) + 1;
  const starts = [...set].filter((m) => !set.has(m === 1 ? 12 : m - 1)).sort((a, b) => a - b);
  // проміжок через Новий рік починається восени чи взимку, але читається першим
  const ranges = starts.map((first) => {
    let last = first;
    while (set.has(next(last))) last = next(last);
    return { first, last };
  }).sort((a, b) => (b.last < b.first) - (a.last < a.first));
  return ranges.map(({ first, last }) => (first === last ? MONTHS[first - 1] : `${MONTHS[first - 1]}–${MONTHS[last - 1]}`)).join(', ');
}

/** Попередження для дат РРРР-ММ-ДД; порожній рядок, якщо все в сезон або дат ще немає. */
export function seasonNote(months, start, end) {
  const [from, to] = [Date.parse(start), Date.parse(end)];
  if (!(from <= to)) return '';
  let inside = 0;
  let days = 0;
  for (let day = from; day <= to; day += 86400000) {
    days += 1;
    if (months.includes(new Date(day).getUTCMonth() + 1)) inside += 1;
  }
  if (inside === days) return '';
  return `${inside ? 'Частина подорожі припадає не на сезон' : 'Ваші дати поза сезоном'}. Сезон: ${monthsText(months)}.`;
}
