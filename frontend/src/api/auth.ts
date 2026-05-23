import client from "./client";
import type { ApiResponse, LoginRequest, RegisterRequest, TokenData, UserInfo } from "@/types/auth";

export function login(data: LoginRequest) {
  return client.post<ApiResponse<TokenData>>("/api/auth/login", data);
}

export function register(data: RegisterRequest) {
  return client.post<ApiResponse<UserInfo>>("/api/auth/register", data);
}

export function refreshToken(refreshToken: string) {
  return client.post<ApiResponse<TokenData>>("/api/auth/refresh", {
    refresh_token: refreshToken,
  });
}

export function getMe() {
  return client.get<ApiResponse<UserInfo>>("/api/auth/me");
}
