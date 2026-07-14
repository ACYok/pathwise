import axios from "axios";
import { getToken, setToken, clearToken } from "@/utils/token";

const client = axios.create({
  baseURL: "",
  timeout: 30000,
  headers: { "Content-Type": "application/json" },
});

const PUBLIC_AUTH_PATHS = new Set([
  "/api/auth/login",
  "/api/auth/register",
  "/api/auth/refresh",
]);

export function shouldRefreshAuthentication(status: number | undefined, url: string | undefined, alreadyRetried: boolean): boolean {
  if (status !== 401 || alreadyRetried) return false;
  if (!url) return true;
  const path = url.split("?", 1)[0];
  return !PUBLIC_AUTH_PATHS.has(path);
}

// 请求拦截器：自动附加 token
client.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// 响应拦截器：处理 401 过期
client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    if (originalRequest && shouldRefreshAuthentication(error.response?.status, originalRequest.url, !!originalRequest._retry)) {
      originalRequest._retry = true;
      const refreshToken = localStorage.getItem("refresh_token");
      if (refreshToken) {
        try {
          const { data } = await axios.post("/api/auth/refresh", {
            refresh_token: refreshToken,
          });
          if (data.code === 0) {
            setToken(data.data.access_token, data.data.refresh_token);
            originalRequest.headers.Authorization = `Bearer ${data.data.access_token}`;
            return client(originalRequest);
          }
        } catch {
          clearToken();
          window.location.href = "/login";
        }
      } else {
        clearToken();
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export default client;
