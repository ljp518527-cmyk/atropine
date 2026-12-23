<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { storeToRefs } from 'pinia'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import en from 'element-plus/es/locale/lang/en'
import WorkstationLayout from '@/layouts/WorkstationLayout.vue'
import { useSystemStore } from '@/stores/systemStore'

const systemStore = useSystemStore()
const { locale } = storeToRefs(systemStore)
const elLocale = computed(() => (locale.value === 'zh' ? zhCn : en))

watchEffect(() => {
  document.documentElement.lang = locale.value === 'zh' ? 'zh-CN' : 'en-US'
})
</script>

<template>
  <el-config-provider :locale="elLocale">
    <WorkstationLayout />
  </el-config-provider>
</template>
