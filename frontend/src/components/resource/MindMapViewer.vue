<script setup lang="ts">
import { ref, watch, onMounted, onBeforeUnmount, nextTick } from "vue";
import { Transformer } from "markmap-lib";
import { Markmap } from "markmap-view";

const props = defineProps<{ content: string }>();
const containerRef = ref<HTMLElement | null>(null);
let mm: Markmap | null = null;
const transformer = new Transformer();

function renderMap() {
  if (!containerRef.value || !props.content) return;
  const { root } = transformer.transform(props.content);
  if (mm) {
    mm.setData(root);
    mm.fit();
  }
}

function initMap() {
  if (!containerRef.value) return;
  const { root } = transformer.transform(props.content || "");
  mm = Markmap.create(containerRef.value, { duration: 300, maxWidth: 300 }, root);
}

onMounted(async () => {
  await nextTick();
  initMap();
});

watch(() => props.content, async () => {
  await nextTick();
  if (mm) {
    renderMap();
  } else {
    initMap();
  }
});

onBeforeUnmount(() => {
  if (mm) {
    mm.destroy();
    mm = null;
  }
});
</script>

<template>
  <div class="mindmap-wrap">
    <svg ref="containerRef" class="mindmap-svg" />
  </div>
</template>

<style scoped>
.mindmap-wrap {
  width: 100%;
  min-height: 400px;
}
.mindmap-svg {
  width: 100%;
  height: 450px;
}
</style>
