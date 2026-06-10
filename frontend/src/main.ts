import { createApp } from "vue";
import Antd from "ant-design-vue";
import { createPinia } from "pinia";
import App from "./App.vue";
import ErrorBoundary from "@/components/common/ErrorBoundary.vue";
import router from "./router";
import "ant-design-vue/dist/reset.css";
import "@/styles/global.css";

const app = createApp(App);
app.use(createPinia());
app.use(router);
app.use(Antd);
app.component("ErrorBoundary", ErrorBoundary);
app.mount("#app");
