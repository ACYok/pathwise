/**
 * 首次登录引导状态 Store
 */
import { ref } from "vue";
import { defineStore } from "pinia";
import { getOnboardingStatus, type OnboardingStatus } from "@/api/onboarding";

export const useOnboardingStore = defineStore("onboarding", () => {
  const status = ref<OnboardingStatus | null>(null);
  const loading = ref(false);

  /** 拉取最新引导状态；失败时保留原值并返回 null（调用方不应因此阻塞导航） */
  async function refresh(): Promise<OnboardingStatus | null> {
    loading.value = true;
    try {
      const res = await getOnboardingStatus();
      if (res.data.code === 0) {
        status.value = res.data.data;
        return status.value;
      }
      return null;
    } catch (e) {
      console.warn("[onboardingStore] refresh failed", e);
      return null;
    } finally {
      loading.value = false;
    }
  }

  function reset() {
    status.value = null;
  }

  return { status, loading, refresh, reset };
});
