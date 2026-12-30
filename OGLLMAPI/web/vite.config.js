import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

export default defineConfig({
  plugins: [
    vue(),
    AutoImport({ resolvers: [ElementPlusResolver()] }),
    Components({ resolvers: [ElementPlusResolver()] }),
  ],
  server: {
    host: '0.0.0.0',
    port: 3000,
    proxy: {
      '/api': { target: 'http://localhost:8100', changeOrigin: true },
      '/v1': { target: 'http://localhost:8100', changeOrigin: true },
    },
  },
  build: {
    // 保留历史 hashed 产物，避免用户持有旧 HTML/JS 缓存时刷新出现 chunk 404
    emptyOutDir: false,
    // 生产构建优化
    minify: 'terser',
    terserOptions: {
      compress: {
        drop_console: true,
        drop_debugger: true,
      },
    },
    // 代码分割策略
    rollupOptions: {
      output: {
        manualChunks: {
          'vue-vendor': ['vue', 'vue-router', 'pinia'],
          'element-plus': ['element-plus', '@element-plus/icons-vue'],
          'echarts': ['echarts', 'vue-echarts'],
        },
      },
    },
    // 生产环境不生成 sourcemap
    sourcemap: false,
    // chunk 大小警告阈值
    chunkSizeWarningLimit: 600,
  },
})
