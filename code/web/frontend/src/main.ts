import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import './styles/design-system.css'

createApp(App).use(router).mount('#app')
