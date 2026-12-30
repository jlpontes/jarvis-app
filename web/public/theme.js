// O tema escolhido neste aparelho (src/lib/theme.ts). Arquivo à parte: a página não aceita script solto.
try {
  const theme = localStorage.getItem('jarvis:tema')
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme
} catch {
  // sem armazenamento, vale o tema do aparelho
}
