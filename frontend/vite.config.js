import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // порт зафіксований, бо саме його дозволено в CORS на бекенді
  server: { port: 5173, strictPort: true },
})
