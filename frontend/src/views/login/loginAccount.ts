import type { UserInfo } from "@/types/auth";

export type AccountType = "email" | "phone" | "invalid";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const PHONE_RE = /^1[3-9]\d{9}$/;

export function normalizeAccount(account: string): string {
  const trimmed = account.trim();
  return EMAIL_RE.test(trimmed) ? trimmed.toLowerCase() : trimmed;
}

export function getAccountType(account: string): AccountType {
  const normalized = normalizeAccount(account);
  if (EMAIL_RE.test(normalized)) return "email";
  if (PHONE_RE.test(normalized)) return "phone";
  return "invalid";
}

export function getUserDisplayName(user: Pick<UserInfo, "nickname" | "username" | "email" | "phone"> | null | undefined): string {
  if (!user) return "?";
  if (user.nickname?.trim()) return user.nickname.trim();
  if (user.email?.trim()) return user.email.split("@", 1)[0];
  if (user.phone?.trim()) return `用户${user.phone.slice(-4)}`;
  if (user.username?.trim()) return user.username.trim();
  return "?";
}

export function getAuthErrorMessage(err: unknown, fallback: string): string {
  if (typeof err === "object" && err && "response" in err) {
    const response = (err as { response?: { data?: { message?: string; detail?: string } } }).response;
    return response?.data?.message || response?.data?.detail || fallback;
  }
  return fallback;
}
