import { describe, expect, it } from "vitest";
import {
  buildTutorAttachmentFromFile,
  getTutorFileModality,
  shouldReadTutorFileAsText,
} from "./tutorAttachments";

describe("tutorAttachments", () => {
  it("classifies image, audio, video, code, and text files", () => {
    expect(getTutorFileModality(new File([""], "question.png", { type: "image/png" }))).toBe("image");
    expect(getTutorFileModality(new File([""], "voice.webm", { type: "audio/webm" }))).toBe("audio");
    expect(getTutorFileModality(new File([""], "demo.mp4", { type: "video/mp4" }))).toBe("video");
    expect(getTutorFileModality(new File(["print(1)"], "demo.py", { type: "" }))).toBe("code");
    expect(getTutorFileModality(new File(["note"], "note.md", { type: "text/markdown" }))).toBe("file");
  });

  it("only reads safe small text-like files as prompt context", () => {
    expect(shouldReadTutorFileAsText(new File(["a"], "note.md", { type: "text/markdown" }))).toBe(true);
    expect(shouldReadTutorFileAsText(new File(["a"], "demo.py", { type: "" }))).toBe(true);
    expect(shouldReadTutorFileAsText(new File([""], "image.png", { type: "image/png" }))).toBe(false);
  });

  it("builds the transport payload with text content when available", async () => {
    const attachment = await buildTutorAttachmentFromFile(
      new File(["# 梯度下降\nloss 发散"], "note.md", { type: "text/markdown" }),
    );

    expect(attachment).toEqual(expect.objectContaining({
      name: "note.md",
      mime_type: "text/markdown",
      modality: "file",
      content_text: "# 梯度下降\nloss 发散",
    }));
  });

  it("builds the transport payload with image data when available", async () => {
    const attachment = await buildTutorAttachmentFromFile(
      new File(["image-bytes"], "question.png", { type: "image/png" }),
    );

    expect(attachment).toEqual(expect.objectContaining({
      name: "question.png",
      mime_type: "image/png",
      modality: "image",
    }));
    expect(attachment.image_data_url).toMatch(/^data:image\/png;base64,/);
  });
});
