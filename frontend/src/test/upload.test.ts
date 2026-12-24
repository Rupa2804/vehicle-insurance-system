import { beforeEach, describe, expect, it, vi } from "vitest";

const post = vi.fn();
const put = vi.fn();

vi.mock("../api/client", () => ({ api: { post: (...args: unknown[]) => post(...args) } }));
vi.mock("axios", () => ({ default: { put: (...args: unknown[]) => put(...args) } }));

const { checkFile, uploadEvidence } = await import("../api/claims");

function file(name: string, type: string, size: number) {
  return new File([new Uint8Array(size)], name, { type });
}

describe("evidence upload", () => {
  beforeEach(() => {
    post.mockReset();
    put.mockReset();
  });

  it("rejects unsupported and oversized files before contacting the server", () => {
    expect(checkFile(file("a.gif", "image/gif", 10))).toMatch(/JPEG/);
    expect(checkFile(file("a.jpg", "image/jpeg", 11 * 1024 * 1024))).toMatch(/10 MB/);
    expect(checkFile(file("a.pdf", "application/pdf", 1000))).toBeNull();
  });

  it("asks for a signed link, uploads to storage, then confirms", async () => {
    post
      .mockResolvedValueOnce({ data: { evidence: { id: 9 }, upload_url: "https://storage.test/u?token=t", method: "PUT" } })
      .mockResolvedValueOnce({ data: { id: 9, status: "UPLOADED" } });
    put.mockResolvedValue({});
    const photo = file("front.jpg", "image/jpeg", 2048);

    const result = await uploadEvidence(3, photo, { angle: "FRONT", inspectionId: 5 });

    expect(post.mock.calls[0][0]).toBe("/claims/3/evidence/upload-url");
    expect(post.mock.calls[0][1]).toMatchObject({
      category: "PHOTO", angle: "FRONT", content_type: "image/jpeg", size_bytes: 2048, inspection_id: 5,
    });
    expect(put.mock.calls[0][0]).toBe("https://storage.test/u?token=t");
    expect(put.mock.calls[0][1]).toBe(photo);
    // The storage request carries no app token.
    expect(put.mock.calls[0][2].headers).not.toHaveProperty("Authorization");
    expect(post.mock.calls[1][0]).toBe("/claims/3/evidence/9/confirm");
    expect(result.status).toBe("UPLOADED");
  });

  it("does not confirm when the storage upload fails", async () => {
    post.mockResolvedValueOnce({ data: { evidence: { id: 2 }, upload_url: "https://storage.test/u", method: "PUT" } });
    put.mockRejectedValue(new Error("network"));
    await expect(uploadEvidence(3, file("a.png", "image/png", 10))).rejects.toThrow("network");
    expect(post).toHaveBeenCalledTimes(1);
  });
});
