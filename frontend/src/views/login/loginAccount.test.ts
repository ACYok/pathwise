import { describe, expect, it } from "vitest";

import {
  getAccountType,
  getUserDisplayName,
  normalizeAccount,
} from "./loginAccount";

describe("login account helpers", () => {
  it("normalizes email accounts", () => {
    expect(normalizeAccount(" Student@Example.COM ")).toBe("student@example.com");
  });

  it("keeps phone accounts as trimmed digits", () => {
    expect(normalizeAccount(" 13800138000 ")).toBe("13800138000");
  });

  it("detects account type for email, phone, and invalid input", () => {
    expect(getAccountType("student@example.com")).toBe("email");
    expect(getAccountType("13800138000")).toBe("phone");
    expect(getAccountType("student")).toBe("invalid");
  });

  it("prefers nickname, then email prefix, then phone suffix, then legacy username for display", () => {
    expect(getUserDisplayName({ nickname: "小明", username: "legacy", email: "a@example.com", phone: "13800138000" })).toBe("小明");
    expect(getUserDisplayName({ nickname: null, username: "legacy", email: "a@example.com", phone: "13800138000" })).toBe("a");
    expect(getUserDisplayName({ nickname: null, username: "", email: "student@example.com", phone: "13800138000" })).toBe("student");
    expect(getUserDisplayName({ nickname: null, username: "", email: null, phone: "13800138000" })).toBe("用户8000");
    expect(getUserDisplayName({ nickname: null, username: "legacy", email: null, phone: null })).toBe("legacy");
  });
});
