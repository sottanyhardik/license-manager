import type { Page } from "@playwright/test";

/** In-memory File System Access folder so the ledger package flow can run headless; files land in window.__lmFiles. */
export async function installFakeDirectoryPicker(page: Page) {
  await page.addInitScript(() => {
    const files: Record<string, Blob> = {};
    (window as unknown as { __lmFiles: Record<string, Blob> }).__lmFiles = files;
    // Methods live on the prototype: the app stores the handle in IndexedDB, and structured
    // clone only accepts data properties.
    class FakeDirectory {
      name = "e2e-folder";
      async queryPermission() { return "granted"; }
      async requestPermission() { return "granted"; }
      async getDirectoryHandle() { return new FakeDirectory(); }
      async getFileHandle(name: string, options?: { create?: boolean }) {
        if (!files[name] && !options?.create) throw new DOMException("not found", "NotFoundError");
        return {
          getFile: async () => new File([files[name]], name),
          createWritable: async () => ({ write: async (data: Blob) => { files[name] = data; }, close: async () => {}, abort: async () => {} }),
        };
      }
    }
    (window as unknown as { showDirectoryPicker: () => Promise<unknown> }).showDirectoryPicker = async () => new FakeDirectory();
  });
}

/** Resolves with the saved file names once the package manager has written at least one PDF. */
export async function savedPackageFiles(page: Page, timeout = 90_000): Promise<string[]> {
  const handle = await page.waitForFunction(() => {
    const names = Object.keys((window as unknown as { __lmFiles: Record<string, Blob> }).__lmFiles ?? {});
    return names.length ? names : null;
  }, undefined, { timeout });
  return handle.jsonValue() as Promise<string[]>;
}
