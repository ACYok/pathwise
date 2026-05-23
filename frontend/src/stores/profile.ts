import { defineStore } from "pinia";
import { ref, computed } from "vue";
import type { ProfileData } from "@/api/chat";

export const useProfileStore = defineStore("profile", () => {
  const profile = ref<ProfileData | null>(null);

  const hasProfile = computed(() => !!profile.value);

  function setProfile(data: ProfileData) {
    profile.value = data;
  }

  return { profile, hasProfile, setProfile };
});
