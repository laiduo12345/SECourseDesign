import { createRouter, createWebHistory } from 'vue-router'
import AuthView from '../views/AuthView.vue'
import PostsView from '../views/PostsView.vue'
import DraftView from '../views/DraftView.vue'

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, from) {
    if (from.name === 'post' && to.name === 'home') return false
    return {top: 0}
  },
  routes: [
    { path: '/', name: 'home', component: PostsView },
    { path: '/posts/:postId([1-9][0-9]*)', name: 'post', component: () => import('../views/PostDetailView.vue') },
    { path: '/login', name: 'login', component: AuthView, props: { register: false } },
    { path: '/register', name: 'register', component: AuthView, props: { register: true } },
    { path: '/inbox', name: 'inbox', component: () => import('../views/InboxView.vue'), meta: { memberOnly: true } },
    { path: '/submit', name: 'submit', component: DraftView, meta: { memberOnly: true } },
    { path: '/members/:memberId([1-9][0-9]*)', name: 'member', component: () => import('../views/MemberView.vue'), props: true },
    { path: '/:unknown(.*)*', redirect: '/' },
  ],
})
