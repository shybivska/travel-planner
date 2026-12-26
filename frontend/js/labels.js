// Лише підписи та кольори інтерфейсу. Усі дані надходять з API.
export const CATEGORIES = [
  { key: 'transport', name: 'Транспорт', color: '#084F56' },
  { key: 'accommodation', name: 'Житло', color: '#0B7A84' },
  { key: 'food', name: 'Харчування', color: '#45AEB4' },
  { key: 'activity', name: 'Розваги', color: '#A9DADC' },
];
export const EXPENSE_CATEGORIES = [...CATEGORIES, { key: 'other', name: 'Інше', color: '#8A9AA3' }];
export const VARIANTS = { economy: 'Економний', balanced: 'Збалансований', comfort: 'Комфортний' };

const WORDS = { train: 'поїзд', bus: 'автобус', plane: 'літак' };
const FOOD = { economy: 'Економне харчування', standard: 'Стандартне харчування', premium: 'Преміум-харчування' };

export function itemName(item) {
  if (item.category === 'food') return FOOD[item.name] ?? item.name;
  if (item.category === 'transport') return translateKinds(item.name);
  return item.name;
}
export const translateKinds = (text) => text
  .replace(/\((train|bus|plane)\b/, (_, kind) => `(${WORDS[kind]}`)
  .replace('через Варшава', 'через Варшаву');
export const kindName = (kind) => WORDS[kind] ?? kind;
