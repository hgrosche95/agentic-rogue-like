import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Plugin } from 'vite'

// The API scales to zero when idle, and waking it takes seconds. Rather than
// starting that on the first click, the page's very first bytes open the
// connection (preconnect) and send /health - so the container boots while
// the JS bundle is still downloading. no-cors: the answer is never read, so
// the request needs no CORS round of its own and can't fail on one.
function apiWarmup(apiBase: string): Plugin {
  return {
    name: 'api-warmup',
    transformIndexHtml() {
      return [
        {
          tag: 'link',
          attrs: { rel: 'preconnect', href: apiBase, crossorigin: '' },
          injectTo: 'head-prepend',
        },
        {
          tag: 'script',
          children: `fetch(${JSON.stringify(`${apiBase}/health`)},{mode:"no-cors",cache:"no-store"}).catch(function(){})`,
          injectTo: 'head-prepend',
        },
      ]
    },
  }
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // same default as api.ts's API_BASE_URL
  const apiBase = (
    process.env.VITE_API_BASE_URL ??
    loadEnv(mode, process.cwd()).VITE_API_BASE_URL ??
    'http://localhost:8000'
  ).replace(/\/+$/, '')
  return {
    plugins: [react(), apiWarmup(apiBase)],
    build: {
      // Never inline fonts as data: URLs. Small ones would otherwise land
      // in the render-blocking CSS - every unicode-range subset, used or not
      // - where as files the browser fetches only the subsets a page needs.
      assetsInlineLimit: (file: string) => (/\.woff2?$/.test(file) ? false : undefined),
      rolldownOptions: {
        output: {
          // React in a chunk of its own: it changes far less often than the
          // game, so after a deploy a returning player's cache still holds
          // it (assets are cached as immutable) and only the game reloads
          codeSplitting: {
            groups: [{ name: 'react', test: /node_modules\/(react|react-dom|scheduler)\// }],
          },
        },
      },
    },
  }
})
