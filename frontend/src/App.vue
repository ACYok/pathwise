<script setup lang="ts">
import { onMounted } from "vue";
import { useAuthStore } from "@/stores/auth";

const authStore = useAuthStore();

onMounted(() => {
  authStore.fetchUser();
});
</script>

<template>
  <a-config-provider
    :theme="{
      token: {
        colorPrimary: '#4f6ef6',
        colorSuccess: '#22c55e',
        colorWarning: '#f59e0b',
        colorError: '#ef4444',
        colorInfo: '#3b82f6',
        borderRadius: 8,
        borderRadiusLG: 12,
        borderRadiusSM: 6,
        fontFamily: 'Inter Variable, Inter, PingFang SC, Microsoft YaHei, sans-serif',
        fontSize: 14,
        fontSizeLG: 16,
        fontSizeXL: 20,
        colorBgContainer: '#ffffff',
        colorBgLayout: '#f5f7fa',
        colorText: '#1a1a2e',
        colorTextSecondary: '#6b7280',
        colorBorder: '#e5e7eb',
        paddingLG: 20,
        paddingXL: 32,
        controlHeight: 36,
        controlHeightLG: 42,
        controlHeightSM: 30,
        lineWidth: 1,
        lineType: 'solid',
        motionUnit: 0.1,
        boxShadow: '0 1px 3px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04)',
        boxShadowSecondary: '0 4px 6px rgba(0,0,0,0.05), 0 2px 4px rgba(0,0,0,0.04)',
      },
      components: {
        Card: {
          borderRadiusLG: 12,
          paddingLG: 20,
        },
        Button: {
          borderRadius: 8,
          borderRadiusLG: 10,
          controlHeight: 36,
          controlHeightLG: 42,
          fontWeight: 500,
        },
        Menu: {
          itemBg: '#ffffff',
          subMenuItemBg: '#ffffff',
          itemColor: '#6b7280',
          itemSelectedColor: '#4f6ef6',
          itemSelectedBg: '#eff3ff',
          itemHoverBg: '#f8f9fb',
          itemHoverColor: '#1a1a2e',
          horizontalItemSelectedColor: '#4f6ef6',
          itemBorderRadius: 8,
          iconSize: 18,
          collapsedIconSize: 20,
        },
        Layout: {
          siderBg: '#ffffff',
          bodyBg: '#f5f7fa',
          headerBg: '#ffffff',
          headerHeight: 56,
        },
        Tag: {
          borderRadiusSM: 6,
        },
        Input: {
          borderRadius: 8,
          borderRadiusLG: 10,
          controlHeight: 36,
          controlHeightLG: 42,
        },
        Progress: {
          defaultColor: '#4f6ef6',
          remainingColor: '#e5e7eb',
        },
        Tabs: {
          itemSelectedColor: '#4f6ef6',
          inkBarColor: '#4f6ef6',
        },
        Modal: {
          borderRadiusLG: 16,
        },
        Tooltip: {
          borderRadius: 8,
        },
      },
    }"
  >
    <router-view />
  </a-config-provider>
</template>
