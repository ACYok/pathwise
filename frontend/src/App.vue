<script setup lang="ts">
import { onMounted } from "vue";
import { useAuthStore } from "@/stores/auth";
import { useCourseStore } from "@/stores/course";
import { getAntdThemeTokens } from "@/styles/antdTokens";
import { getToken } from "@/utils/token";

const authStore = useAuthStore();
const courseStore = useCourseStore();

onMounted(() => {
  authStore.fetchUser();
  if (getToken()) {
    courseStore.fetchCourses();
  }
});
</script>

<template>
  <a-config-provider :theme="getAntdThemeTokens()">
    <router-view />
  </a-config-provider>
</template>
