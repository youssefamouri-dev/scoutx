import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const {
    VITE_SUPABASE_URL: url = '',
    VITE_SUPABASE_PUBLISHABLE_KEY: publishableKey = '',
  } = loadEnv(mode, '.', 'VITE_SUPABASE_')

  if (url && (!URL.canParse(url) || !/^https?:\/\//i.test(url))) {
    throw new Error('VITE_SUPABASE_URL must be an HTTP or HTTPS URL.')
  }
  if (publishableKey && !/^sb_publishable_.+$/.test(publishableKey)) {
    throw new Error('VITE_SUPABASE_PUBLISHABLE_KEY must be a Supabase publishable key.')
  }

  return {
    envPrefix: [],
    define: {
      'import.meta.env.VITE_SUPABASE_URL': JSON.stringify(url),
      'import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY': JSON.stringify(publishableKey),
    },
    server: {
      proxy: {
        '/api': 'http://127.0.0.1:8000',
      },
    },
    devtools: {
      // Remove this apply property to enable devtools for build as well
      apply: 'serve',
    },
  }
})
