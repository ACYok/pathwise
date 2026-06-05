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
        colorPrimary: '#2d8c5e',
        colorSuccess: '#2d8c5e',
        colorWarning: '#f0ad4e',
        colorError: '#e74c3c',
        colorInfo: '#3498db',
        borderRadius: 6,
        borderRadiusLG: 8,
        borderRadiusSM: 4,
        fontFamily: 'PingFang SC, Microsoft YaHei, Helvetica Neue, Helvetica, Arial, sans-serif',
        fontSize: 14,
        fontSizeLG: 16,
        fontSizeXL: 18,
        colorBgContainer: '#ffffff',
        colorBgLayout: '#f5f6f7',
        colorText: '#1a1a1a',
        colorTextSecondary: '#666666',
        colorBorder: '#e8e8e8',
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
          itemSelectedColor: '#2d8c5e',
          itemSelectedBg: '#e8f5ee',
          itemHoverBg: '#f5f6f7',
          itemHoverColor: '#1a1a1a',
          horizontalItemSelectedColor: '#2d8c5e',
          itemBorderRadius: 8,
          iconSize: 18,
          collapsedIconSize: 20,
        },
        Layout: {
          siderBg: '#ffffff',
          bodyBg: '#f5f6f7',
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
