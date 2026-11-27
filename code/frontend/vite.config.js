import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5253,
    proxy: {
      '/api': {
        target: 'http://localhost:5252',
        changeOrigin: true,
      },
    },
  },
})