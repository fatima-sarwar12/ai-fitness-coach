const KEY = 'fitcoach-theme'

// saved choice first, otherwise follow the laptop's own light/dark setting
export function initialTheme() {
  return localStorage.getItem(KEY) || (window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark')
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme
  localStorage.setItem(KEY, theme)
}
