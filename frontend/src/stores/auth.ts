import { defineStore } from "pinia";
import { ref, computed } from "vue";
import type { UserInfo } from "@/types/auth";
import { getMe } from "@/api/auth";
import { getToken, clearToken } from "@/utils/token";

export const useAuthStore = defineStore("auth", () => {
  const user = ref<UserInfo | null>(null);
  const loading = ref(false);

  const isLoggedIn = computed(() => !!user.value);
  const hasProfile = computed(() => !!user.value);

  async function fetchUser() {
    const token = getToken();
    if (!token) return;
    loading.value = true;
    try {
      const { data } = await getMe();
      if (data.code === 0 && data.data) {
        user.value = data.data as UserInfo;
      }
    } catch {
      clearToken();
    } finally {
      loading.value = false;
    }
  }

  function logout() {
    user.value = null;
    clearToken();
  }

  return { user, loading, isLoggedIn, hasProfile, fetchUser, logout };
});
