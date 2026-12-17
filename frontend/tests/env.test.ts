import { afterEach, describe, expect, it } from "vitest";
import { getApiBaseUrl, getAppName } from "@/lib/env";

const originalApiUrl = process.env.NEXT_PUBLIC_API_URL;
const originalAppName = process.env.NEXT_PUBLIC_APP_NAME;

afterEach(() => {
  if (originalApiUrl === undefined) {
    delete process.env.NEXT_PUBLIC_API_URL;
  } else {
    process.env.NEXT_PUBLIC_API_URL = originalApiUrl;
  }

  if (originalAppName === undefined) {
    delete process.env.NEXT_PUBLIC_APP_NAME;
  } else {
    process.env.NEXT_PUBLIC_APP_NAME = originalAppName;
  }
});

describe("frontend environment helpers", () => {
  it("falls back to default local FastAPI URL when unset", () => {
    delete process.env.NEXT_PUBLIC_API_URL;
    expect(getApiBaseUrl()).toBe("http://localhost:8000");
  });

  it("strips trailing slashes from NEXT_PUBLIC_API_URL", () => {
    process.env.NEXT_PUBLIC_API_URL = "https://api.folhalab.example///";
    expect(getApiBaseUrl()).toBe("https://api.folhalab.example");
  });

  it("returns default FolhaLab app name", () => {
    delete process.env.NEXT_PUBLIC_APP_NAME;
    expect(getAppName()).toBe("FolhaLab");
  });
});
