import path from 'path'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import DefineOptions from 'unplugin-vue-define-options/vite'
import frappeui from 'frappe-ui/vite'

export default defineConfig({
  plugins: [
    frappeui({
      frappeProxy: {
        source: '^/(app|desk|login|api|assets|files|private|socket.io)',
      },
      lucideIcons: false,
      jinjaBootData: true,
      buildConfig: {
        indexHtmlPath: '../frappe_social_media/www/social.html',
        emptyOutDir: true,
      },
    }),
    vue({
      template: {
        transformAssetUrls: { base: null, includeAbsolute: false },
      },
    }),
    tailwindcss(),
    DefineOptions(),
  ],
  resolve: {
    alias: {
      '@inertiajs/vue3': path.resolve(import.meta.dirname, 'src/inertia/index.js'),
      'ziggy-js': path.resolve(import.meta.dirname, 'src/inertia/ziggy.js'),
      'laravel-vite-plugin/inertia-helpers': path.resolve(import.meta.dirname, 'src/inertia/inertia-helpers.js'),
      '@css': path.resolve(import.meta.dirname, 'resources/css'),
      '@img': path.resolve(import.meta.dirname, 'resources/img'),
      '@': path.resolve(import.meta.dirname, 'resources/js'),
    },
  },
  optimizeDeps: {
    exclude: ['frappe-ui'],
  },
  server: {
    port: 8080,
    allowedHosts: true,
  },
})
