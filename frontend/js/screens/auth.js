import { api, session } from '../api.js';
import { Alert, busy, esc, Field, Select } from '../components.js';

const fieldsOf = (error) => ({ ...error.fields, email: error.fields.email ?? error.fields.username });

async function signIn(email, password) {
  const { access_token } = await api('/auth/login', { method: 'POST', form: { username: email, password } });
  session.start(access_token);
  location.hash = '#/trips';
}

// Пароль живе лише в полі форми: не зберігається й не підставляється назад.
function form(ctx, { template, send }) {
  const draw = (values = {}, errors = {}, message = '') => {
    ctx.root.innerHTML = template(values, errors, message);
    const element = ctx.root.querySelector('form');
    element.onsubmit = (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(element));
      busy(element.querySelector('button'), async () => {
        try {
          await send(data);
        } catch (error) {
          if (!ctx.alive()) return;
          const fields = fieldsOf(error);
          const general = Object.keys(error.fields).length ? 'Перевірте поля.' : error.message;
          draw({ ...data, password: '' }, fields, fields.form ?? general);
        }
      });
    };
  };
  draw({}, {}, session.takeMessage());
}

export function login(ctx) {
  form(ctx, {
    send: (d) => signIn(d.email, d.password),
    template: (v, e, message) => `
    <div class="auth">
      <div class="promo"><b>Мандри · Зі Львова</b><h1>Предиктивне планування подорожей та оптимізація бюджету</h1>
        <p class="muted">Три варіанти поїздки під ваш бюджет, прогноз цін і порівняння плану з фактичними витратами.</p></div>
      <div><form class="stack" novalidate><h1>Вхід</h1>
        ${Alert(message)}
        ${Field({ label: 'Email', name: 'email', type: 'email', value: v.email, error: e.email, attrs: 'autocomplete="username"' })}
        ${Field({ label: 'Пароль', name: 'password', type: 'password', error: e.password, attrs: 'autocomplete="current-password"' })}
        <button class="btn">Увійти</button>
        <p class="small">Немає акаунта? <a href="#/register">Зареєструватися</a></p></form></div>
    </div>`,
  });
}

export function register(ctx) {
  form(ctx, {
    send: async (d) => {
      await api('/auth/register', { method: 'POST', body: { email: d.email, password: d.password, full_name: d.full_name, role: d.role } });
      await signIn(d.email, d.password);
    },
    template: (v, e, message) => `
    <div class="page" style="max-width:488px"><form class="card" novalidate><h1>Реєстрація</h1>
      ${Alert(message)}
      ${Field({ label: 'Ім’я', name: 'full_name', value: v.full_name, error: e.full_name, attrs: 'autocomplete="name"' })}
      ${Field({ label: 'Email', name: 'email', type: 'email', value: v.email, error: e.email, attrs: 'autocomplete="username"' })}
      ${Field({ label: 'Пароль', name: 'password', type: 'password', error: e.password, attrs: 'autocomplete="new-password"' })}
      <p class="small muted">Щонайменше 8 символів, літера й цифра.</p>
      ${Select({ label: 'Тип акаунта', name: 'role', value: v.role ?? 'user', error: e.role, options: [['user', 'Користувач'], ['guide', 'Гід']] })}
      <p class="small muted">Гід зможе додавати екскурсії після підтвердження модератором.</p>
      <button class="btn">Створити акаунт</button>
      <p class="small">Вже є акаунт? <a href="${esc('#/login')}">Увійти</a></p></form></div>`,
  });
}
