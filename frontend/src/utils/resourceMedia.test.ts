import { describe, expect, it } from "vitest";
import { getResourceVideoUrl } from "./resourceMedia";

describe("getResourceVideoUrl", () => {
  it("uses media urls stored directly in resource content", () => {
    expect(getResourceVideoUrl({ content: "/media/videos/demo.mp4" })).toBe("/media/videos/demo.mp4");
  });

  it("uses video_url from json content", () => {
    expect(getResourceVideoUrl({ content: '{"video_url":"/media/videos/demo.mp4"}' })).toBe("/media/videos/demo.mp4");
  });

  it("uses video_url from backend metadata before legacy script content", () => {
    expect(getResourceVideoUrl({
      content: "# Video Script\nNarration...",
      metadata_json: { video_url: "/media/videos/zhixue-demo.mp4" },
    })).toBe("/media/videos/zhixue-demo.mp4");
  });
  it("ignores old markdown scripts", () => {
    expect(getResourceVideoUrl({ content: "# Video Script\nNarration..." })).toBe("");
  });
});
