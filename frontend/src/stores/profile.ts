import { defineStore } from "pinia";
import { ref, computed } from "vue";
import type { ProfileData } from "@/api/chat";

// 扩展类型，包含 API 可能返回的额外字段
interface ProfileDataExt extends ProfileData {
  created_at?: string | null;
  updated_at?: string | null;
}

export const useProfileStore = defineStore("profile", () => {
  const profile = ref<ProfileDataExt | null>(null);

  const hasProfile = computed(() => !!profile.value);

  function setProfile(data: ProfileDataExt) {
    profile.value = data;
  }

  function clearProfile() {
    profile.value = null;
  }

  return { profile, hasProfile, setProfile, clearProfile };
});
