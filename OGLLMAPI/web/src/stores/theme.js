import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useThemeStore = defineStore('theme', () => {
  const isDark = ref(false)

  function init() {
    // Always light theme — clear any cached dark preference
    localStorage.removeItem('theme')
    document.documentElement.classList.remove('dark')
  }

  function toggleTheme() {
    // No-op — always light
  }

  return { isDark, init, toggleTheme }
})
