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

let refreshPromise: Promise<string | null> | null = null;

async function requestNewAccessToken(): Promise<string | null> {
  const refreshToken = localStorage.getItem("refresh_token");
  if (!refreshToken) return null;
  try {
    const { data } = await axios.post("/api/auth/refresh", { refresh_token: refreshToken });
    if (data.code !== 0) return null;
    setToken(data.data.access_token, data.data.refresh_token);
    return data.data.access_token as string;
  } catch {
    return null;
  }
}

/** 单飞刷新：并发 401 只发起一次刷新请求 */
export function refreshAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = requestNewAccessToken().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

function redirectToLogin(): void {
  clearToken();
  window.location.href = "/login";
}

/** 带 JWT 自动续期的 fetch，供 SSE 等绕过 Axios 拦截器的请求使用 */
export async function authFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const send = (token: string | null) => {
    const headers = new Headers(init.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return fetch(input, { ...init, headers });
  };

  const response = await send(getToken());
  if (response.status !== 401) return response;

  const token = await refreshAccessToken();
  if (!token) {
    redirectToLogin();
    return response;
  }
  return send(token);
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
      const token = await refreshAccessToken();
      if (token) {
        originalRequest.headers.Authorization = `Bearer ${token}`;
        return client(originalRequest);
      }
      redirectToLogin();
    }
    return Promise.reject(error);
  }
);

export default client;
