<script setup lang="ts">
import { useRoute } from "vue-router";
const route = useRoute();
</script>

<template>
  <a-card :title="`课程学习 - ${route.params.courseId}`">
    <a-empty description="学习模块开发中，敬请期待..." />
  </a-card>
</template>
