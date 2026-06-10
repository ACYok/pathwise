<script setup lang="ts">
import { onMounted } from "vue";
import { useAuthStore } from "@/stores/auth";
import { useCourseStore } from "@/stores/course";
import { getAntdThemeTokens } from "@/styles/antdTokens";

const authStore = useAuthStore();
const courseStore = useCourseStore();

onMounted(() => {
  authStore.fetchUser();
  courseStore.fetchCourses();
});
</script>

<template>
  <a-config-provider :theme="getAntdThemeTokens()">
    <router-view />
  </a-config-provider>
</template>
