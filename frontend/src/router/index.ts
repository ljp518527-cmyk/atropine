import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/overview' },
    {
      path: '/overview',
      name: 'overview',
      component: () => import('@/views/overview/OverviewView.vue'),
      meta: { title: 'Overview' }
    },
    {
      path: '/hardware',
      name: 'hardware',
      component: () => import('@/views/hardware/HardwareView.vue'),
      meta: { title: 'Hardware Monitor' }
    },
    {
      path: '/models',
      name: 'models',
      component: () => import('@/views/models/ModelsView.vue'),
      meta: { title: 'Models' }
    },
    {
      path: '/benchmark-lab',
      name: 'benchmark-lab',
      component: () => import('@/views/benchmark-lab/BenchmarkLabView.vue'),
      meta: { title: 'Benchmark Lab' }
    },
    {
      path: '/leaderboard',
      name: 'leaderboard',
      component: () => import('@/views/leaderboard/LeaderboardView.vue'),
      meta: { title: 'Leaderboard' }
    },
    {
      path: '/comparison',
      name: 'comparison',
      component: () => import('@/views/comparison/ComparisonView.vue'),
      meta: { title: 'Model Comparison' }
    },
    {
      path: '/reports',
      name: 'reports',
      component: () => import('@/views/reports/ReportsView.vue'),
      meta: { title: 'Reports' }
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('@/views/settings/SettingsView.vue'),
      meta: { title: 'Settings' }
    }
  ]
})

export default router
