import {
  ArcElement, CategoryScale, Chart, DoughnutController, Filler, LinearScale,
  LineController, LineElement, PointElement, Tooltip,
} from 'chart.js';
import { money, shortDate } from './components.js';

Chart.register(ArcElement, CategoryScale, DoughnutController, Filler, LinearScale, LineController, LineElement, PointElement, Tooltip);
Chart.defaults.font.family = 'Manrope, system-ui, sans-serif';
Chart.defaults.color = '#51626B';
if (matchMedia('(prefers-reduced-motion: reduce)').matches) Chart.defaults.animation = false;

const charts = new Set();
export function destroyCharts() {
  charts.forEach((chart) => chart.destroy());
  charts.clear();
}
function create(canvas, config) {
  const chart = new Chart(canvas, config);
  charts.add(chart);
}
export function donut(canvas, parts) {
  create(canvas, {
    type: 'doughnut',
    data: {
      labels: parts.map((p) => p.name),
      datasets: [{ data: parts.map((p) => p.value), backgroundColor: parts.map((p) => p.color), borderWidth: 2 }],
    },
    options: { cutout: '66%', maintainAspectRatio: false, plugins: { tooltip: { callbacks: { label: (c) => ` ${money(c.raw)}` } } } },
  });
}

const dayNumber = (iso) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) / 86400000;
const dayLabel = (iso) => shortDate(iso).replace(/\s\d{4}\s?р\.$/, '');

/**
 * Прогнозна ціна залежно від дня бронювання, зі смугою розкиду, та реальна
 * історія цін, якщо вона є. З історією вісь показує справжній час, без неї
 * точки прогнозу стоять через однакові проміжки.
 */
export function priceCurve(canvas, points, history = []) {
  const real = history.length > 1 ? history : [];
  const place = (p, i) => (real.length ? dayNumber(p.booking_date) : i);
  const labelAt = (x) => (real.length
    ? dayLabel(new Date(x * 86400000).toISOString().slice(0, 10))
    : points[x] && dayLabel(points[x].booking_date));
  const line = (field) => points.map((p, i) => ({ x: place(p, i), y: p[field] }));
  const band = { borderWidth: 0, pointRadius: 0, backgroundColor: 'rgb(11 122 132 / 14%)' };
  const datasets = [
    { ...band, label: 'нижня межа', data: line('lower'), fill: false },
    { ...band, label: 'верхня межа', data: line('upper'), fill: '-1' },
    { label: 'прогноз', data: line('price'), borderColor: '#0B7A84', backgroundColor: '#0B7A84', borderWidth: 3, borderDash: [7, 6] },
  ];
  if (real.length) {
    datasets.push({ label: 'реальна історія', data: real.map((p) => ({ x: dayNumber(p.date), y: p.price })), borderColor: '#C77700', backgroundColor: '#C77700', borderWidth: 2, pointRadius: 0 });
  }
  create(canvas, {
    type: 'line',
    data: { datasets },
    options: {
      maintainAspectRatio: false,
      interaction: { mode: real.length ? 'nearest' : 'index', axis: 'x', intersect: false },
      scales: {
        x: {
          type: 'linear',
          min: real.length ? dayNumber(real[0].date) : 0,
          max: place(points.at(-1), points.length - 1),
          ticks: { precision: 0, ...(real.length ? { maxTicksLimit: 7 } : { stepSize: 1 }), callback: labelAt },
        },
        y: { ticks: { callback: (v) => money(v) } },
      },
      plugins: { tooltip: { callbacks: { title: (items) => (items.length ? labelAt(items[0].parsed.x) : ''), label: (c) => ` ${c.dataset.label}: ${money(c.parsed.y)}` } } },
    },
  });
}
