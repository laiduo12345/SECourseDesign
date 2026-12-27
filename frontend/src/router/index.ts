import { createRouter, createWebHistory } from 'vue-router'
import AuthView from '../views/AuthView.vue'
import HomeView from '../views/HomeView.vue'
import DraftView from '../views/DraftView.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/login', name: 'login', component: AuthView, props: { register: false } },
    { path: '/register', name: 'register', component: AuthView, props: { register: true } },
    { path: '/submit', name: 'submit', component: DraftView, meta: { memberOnly: true } },
    { path: '/:unknown(.*)*', redirect: '/' },
  ],
})
