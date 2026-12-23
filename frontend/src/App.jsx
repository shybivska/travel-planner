import { useEffect, useState } from 'react'
import { fetchHealth } from './api/health.js'

const LABELS = {
  loading: 'Перевірка…',
  ok: 'Працює',
  error: 'Не працює',
  unknown: 'Невідомо',
}

const LOADING = { server: 'loading', database: 'loading' }

function StatusRow({ name, state }) {
  return (
    <li className={`row row--${state}`}>
      <span className="dot" />
      <span>{name}</span>
      <strong>{LABELS[state]}</strong>
    </li>
  )
}

export default function App() {
  const [health, setHealth] = useState(LOADING)

  useEffect(() => {
    fetchHealth().then(setHealth)
  }, [])

  async function refresh() {
    setHealth(LOADING)
    setHealth(await fetchHealth())
  }

  return (
    <main className="card">
      <h1>Планувальник подорожей</h1>
      <p>Стан системи</p>
      <ul aria-live="polite">
        <StatusRow name="Сервер (FastAPI)" state={health.server} />
        <StatusRow name="База даних (PostgreSQL)" state={health.database} />
      </ul>
      <button onClick={refresh} disabled={health.server === 'loading'}>
        Перевірити ще раз
      </button>
    </main>
  )
}
