import { createRouter, createWebHistory } from 'vue-router'
import AuthView from '../views/AuthView.vue'
import PostsView from '../views/PostsView.vue'
import DraftView from '../views/DraftView.vue'
import DraftsView from '../views/DraftsView.vue'

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from) {
    if (from.name === 'post' && to.name === 'home') return false
    // PostSidebar aligns section links after the article and discussion render.
    if (to.name === 'post' && (to.hash || from.hash.startsWith('#write-')) && to.path === from.path) return false
    return {top: 0}
  },
  routes: [
    { path: '/', name: 'home', component: PostsView },
    { path: '/posts/:postId([1-9][0-9]*)', name: 'post', component: () => import('../views/PostDetailView.vue') },
    { path: '/login', name: 'login', component: AuthView, props: { register: false } },
    { path: '/register', name: 'register', component: AuthView, props: { register: true } },
    { path: '/inbox', name: 'inbox', component: () => import('../views/InboxView.vue'), meta: { memberOnly: true } },
    { path: '/submit', name: 'submit', component: DraftView, meta: { memberOnly: true } },
    { path: '/receipts', name: 'receipts', component: () => import('../views/ReceiptsView.vue'), meta: { memberOnly: true } },
    { path: '/receipts/drafts/:draftId([1-9][0-9]*)', name: 'draft-receipts', component: () => import('../views/ReceiptsView.vue'), props: true, meta: { memberOnly: true } },
    { path: '/receipts/:receiptId([1-9][0-9]*)', name: 'receipt', component: () => import('../views/ReceiptView.vue'), props: true, meta: { memberOnly: true } },
    { path: '/admin/harvest', name: 'harvest-admin', component: () => import('../views/HarvestView.vue'), meta: { memberOnly: true } },
    { path: '/admin/intake', name: 'intake-admin', component: () => import('../views/IntakeAdminView.vue'), meta: { memberOnly: true } },
    { path: '/sources', name: 'sources', component: () => import('../views/SourcesView.vue'), meta: { memberOnly: true } },
    { path: '/members/:memberId([1-9][0-9]*)', name: 'member', component: () => import('../views/MemberView.vue'), props: true },
    { path: '/drafts', name: 'drafts', component: DraftsView, meta: { memberOnly: true } },
    { path: '/drafts/:draftId([1-9][0-9]*)', name: 'draft', component: DraftView, props: true, meta: { memberOnly: true } },
    { path: '/:unknown(.*)*', redirect: '/' },
  ],
})
