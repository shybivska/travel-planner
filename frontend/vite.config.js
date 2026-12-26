import { defineConfig } from 'vite'

// порт зафіксований, бо саме його дозволено в CORS на бекенді
export default defineConfig({
  server: { port: 5173, strictPort: true },
})
