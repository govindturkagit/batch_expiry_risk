import { defineConfig } from 'vite'
import AdmZip from 'adm-zip'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react(), {
    name: 'zip-dist',
    closeBundle() {
      const zip = new AdmZip()
      zip.addLocalFolder('dist')
      zip.writeZip('dist/batch-expiry-risk-dashboard.zip')
    }
  }],
  server: {
    proxy: {
      '/dashboard': 'http://localhost:4004'
    }
  }
})
