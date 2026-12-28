// Фото захищені токеном, тому <img src> напряму не працює: завантажуємо самі.
import { api } from './api.js';

let urls = [];

/** Звільняє пам'ять від фото попереднього екрана. */
export function releasePhotos() {
  urls.forEach((url) => URL.revokeObjectURL(url));
  urls = [];
}

/** Мініатюри; removable додає під кожною кнопку «Видалити». */
export const Photos = (ids, removable = false) => (ids.length ? `<div class="photos">${ids.map((id, i) => `
  <figure><button type="button" class="thumb" data-zoom aria-label="Збільшити фото ${i + 1}"><img data-photo="${id}" alt="Фото ${i + 1}"></button>
    ${removable ? `<button type="button" class="btn link danger" data-remove-photo="${id}">Видалити</button>` : ''}</figure>`).join('')}</div>` : '');

export function loadPhotos(root) {
  root.querySelectorAll('[data-zoom]').forEach((button) => {
    button.onclick = () => zoom(button.querySelector('img'));
  });
  return Promise.allSettled([...root.querySelectorAll('img[data-photo]')].map(async (img) => {
    try {
      const url = URL.createObjectURL(await api(`/photos/${img.dataset.photo}`, { blob: true }));
      urls.push(url);
      img.src = url;
      await img.decode();
    } catch {
      img.alt = 'Фото недоступне';
    }
  }));
}

function zoom(img) {
  if (!img.src) return;
  const dialog = document.createElement('dialog');
  dialog.className = 'zoom';
  dialog.innerHTML = '<form method="dialog" class="stack"><img alt="Фото екскурсії"><button class="btn secondary">Закрити</button></form>';
  dialog.querySelector('img').src = img.src;
  dialog.addEventListener('close', () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
}
