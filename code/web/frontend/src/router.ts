import { createRouter, createWebHashHistory } from 'vue-router'
import OverviewPage from './pages/OverviewPage.vue'
import ZonePage from './pages/ZonePage.vue'
import HistoryPage from './pages/HistoryPage.vue'
import QualityPage from './pages/QualityPage.vue'
import DevicePage from './pages/DevicePage.vue'
import AboutPage from './pages/AboutPage.vue'

/**
 * hash 路由：保证构建产物以 file:// 或任意静态目录托管时均可离线运行，
 * 不依赖服务端路由重写。
 */
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'overview', component: OverviewPage },
    { path: '/zone', name: 'zone', component: ZonePage },
    { path: '/history', name: 'history', component: HistoryPage },
    { path: '/quality', name: 'quality', component: QualityPage },
    { path: '/device', name: 'device', component: DevicePage },
    { path: '/about', name: 'about', component: AboutPage },
  ],
})
