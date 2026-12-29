<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useSession } from '../session'
import MessageCenter from './MessageCenter.vue'
import GovernancePanel from './GovernancePanel.vue'

const route = useRoute()
const session = useSession()
</script>

<template>
  <GovernancePanel v-if="session.staff && route.hash === '#governance'" />
  <MessageCenter v-else />
</template>
