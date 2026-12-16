import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
  define: { 'import.meta.env.VITE_PREVIEW': JSON.stringify(process.env.VERCEL_ENV === 'preview') },
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'react-vendor': ['react', 'react-dom', 'react-router-dom'],

          'three-vendor': ['three'],
        },
      },
    },
  },
  server: {
    port: 5173,
    host: '127.0.0.1',
    allowedHosts: ['.trycloudflare.com', '.loca.lt'],
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyRequest, request) => {
            const origin = request.headers.origin || '';
            if (origin.endsWith('.trycloudflare.com') || origin.endsWith('.loca.lt')) {
              proxyRequest.setHeader('origin', 'http://127.0.0.1:5173');
            }
          });
        },
      }
    }
  }
})
