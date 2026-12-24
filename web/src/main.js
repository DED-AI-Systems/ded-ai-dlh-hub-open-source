import { createApp } from 'vue'
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/500.css'
import '@fontsource/ibm-plex-sans/600.css'
import '@fontsource/ibm-plex-mono/400.css'
import './style.css'
import App from './App.vue'
import { router } from './router.js'
import { t } from './i18n.js'

const app = createApp(App)
app.config.globalProperties.$t = t   // também nos templates sem import
app.use(router).mount('#app')
