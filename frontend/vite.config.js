import { defineConfig } from 'vite'

export default defineConfig({
  server: {
    // порт зафіксований: саме його відкриває Port Forwarding у VS Code
    port: 5173,
    strictPort: true,
    // адреса тунелю VS Code; localhost дозволено завжди
    allowedHosts: ['.devtunnels.ms'],
    // браузер звертається лише до цього порту, а бекенд ззовні закритий
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
