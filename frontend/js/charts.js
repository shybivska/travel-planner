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

/** Прогнозна ціна залежно від дня бронювання, зі смугою розкиду. */
export function priceCurve(canvas, points) {
  const band = { borderWidth: 0, pointRadius: 0, backgroundColor: 'rgb(11 122 132 / 14%)' };
  create(canvas, {
    type: 'line',
    data: {
      labels: points.map((p) => shortDate(p.booking_date).replace(/\s\d{4}\s?р\.$/, '')),
      datasets: [
        { ...band, label: 'нижня межа', data: points.map((p) => p.lower), fill: false },
        { ...band, label: 'верхня межа', data: points.map((p) => p.upper), fill: '-1' },
        { label: 'прогноз', data: points.map((p) => p.price), borderColor: '#0B7A84', backgroundColor: '#0B7A84', borderWidth: 3, borderDash: [7, 6] },
      ],
    },
    options: {
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      scales: { y: { ticks: { callback: (v) => money(v) } } },
      plugins: { tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${money(c.raw)}` } } },
    },
  });
}
