import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  base: './',
  build: {
    outDir: '../static',
    emptyOutDir: true
  },
  server: {
    host: true,
    port: 5173
  }
})