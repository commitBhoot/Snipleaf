import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Relative base, so the same build works at a domain root and under github.io/<repo>/
export default defineConfig({ base: './', plugins: [react()], worker: { format: 'es' }, server: { fs: { allow: ['..'] }, proxy: { '/api': 'http://localhost:8000' } } })
