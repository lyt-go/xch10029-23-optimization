import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import RiskDashboard from '@/views/RiskDashboard.vue'
import CoordinationView from '@/views/CoordinationView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/risk', name: 'risk', component: RiskDashboard },
    { path: '/coordination', name: 'coordination', component: CoordinationView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router