/**
 * Ant Design 主题 Token — 从 CSS 变量派生
 * 确保 tokens.css 与 Ant Design 主题单一来源
 */

/** 读取 CSS 变量值 */
function cssVar(name: string): string {
  if (typeof document === 'undefined') return ''
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/** Ant Design 全局 token */
export function getAntdThemeTokens() {
  return {
    token: {
      colorPrimary: cssVar('--color-primary-500') || '#2d8c5e',
      colorSuccess: cssVar('--color-success') || '#2d8c5e',
      colorWarning: cssVar('--color-warning') || '#f0ad4e',
      colorError: cssVar('--color-error') || '#e74c3c',
      colorInfo: cssVar('--color-info') || '#3498db',
      borderRadius: 6,
      borderRadiusLG: 8,
      borderRadiusSM: 4,
      fontFamily: cssVar('--font-sans') || 'PingFang SC, Microsoft YaHei, Helvetica Neue, Helvetica, Arial, sans-serif',
      fontSize: 14,
      fontSizeLG: 16,
      fontSizeXL: 18,
      colorBgContainer: cssVar('--color-bg-card') || '#ffffff',
      colorBgLayout: cssVar('--color-bg-page') || '#f5f6f7',
      colorText: cssVar('--color-text-primary') || '#1a1a1a',
      colorTextSecondary: cssVar('--color-text-secondary') || '#666666',
      colorBorder: cssVar('--color-border') || '#e8e8e8',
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
  }
}
