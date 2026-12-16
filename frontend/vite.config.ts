import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:5050',
      '/trex': 'http://127.0.0.1:5050',
      '/iptables': 'http://127.0.0.1:5050',
      '/pcap_num': 'http://127.0.0.1:5050',
      '/socket.io': {
        target: 'http://127.0.0.1:5050',
        ws: true
      },
      '/static': 'http://127.0.0.1:5050'
    }
  }
})
