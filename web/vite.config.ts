import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// 8501 is the app's port (5173 is used by another project on this machine).
export default defineConfig({
  plugins: [react()],
  server: { port: 8501, strictPort: true },
  preview: { port: 8501, strictPort: true },
})
