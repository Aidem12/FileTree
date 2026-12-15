import assert from "node:assert/strict";
import test from "node:test";

// Load the built plugin with a simulated Decky and Steam. The page and panel stay unmounted.
const listeners = new Map();
const routes = new Map();
const toasts = [];

const api = {
  _version: 2,
  callable: () => () => Promise.resolve(null),
  addEventListener(name, fn) { listeners.set(name, fn); return fn; },
  removeEventListener(name, fn) {
    assert.equal(listeners.get(name), fn);
    listeners.delete(name);
  },
  toaster: { toast: (data) => toasts.push(data) },
  routerHook: {
    addRoute: (path, component) => routes.set(path, component),
    removeRoute: (path) => routes.delete(path),
  },
};
globalThis.window = { __DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit: {
  connect: () => api,
} };
globalThis.SP_REACT = {};
globalThis.SP_JSX = { jsx: (type, props) => ({ type, props }), jsxs: (type, props) => ({ type, props }) };
globalThis.DFL = { staticClasses: { Title: "Title" }, Navigation: {} };

const { default: load } = await import("../dist/index.js");

function setSteamLanguage(language) {
  globalThis.window.LocalizationManager = { m_rgLocalesToUse: [language] };
}

function session(language, steps) {
  setSteamLanguage(language);
  toasts.length = 0;
  const plugin = load();
  assert.ok(routes.has("/filetree"));
  steps(listeners.get("transfer_finished"));
  plugin.onDismount();
  assert.equal(listeners.size, 0);
  assert.equal(routes.size, 0);
  return toasts.map(({ title, body }) => ({ title, body }));
}

test("transfer toasts in English", () => {
  const shown = session("english", (finished) => {
    finished("copy", "done", 1, 1, "Pictures/Album", "", "", "photo.jpg");
    finished("move", "done", 3, 3, "Music", "", "", "");
    finished("copy", "cancelled", 1, 4, "Pictures", "", "", "");
    finished("copy", "failed", 0, 1, "Pictures", "no_space", "", "big.iso");
  });
  assert.deepEqual(shown, [
    { title: "photo.jpg copied", body: "To Pictures/Album" },
    { title: "3 items moved", body: "To Music" },
    { title: "Copy cancelled", body: "1 of 4 finished · nothing half-copied left" },
    { title: "Could not copy big.iso", body: "Not enough free space (FileTree keeps 512 MB free)." },
  ]);
});

test("extraction toasts name the archive", () => {
  const english = session("english", (finished) => {
    finished("extract", "done", 1, 1, "Downloads/mod", "", "", "mod.zip");
    finished("extract", "failed", 0, 1, "Downloads", "no_space", "roms.7z", "roms.7z");
  });
  assert.deepEqual(english, [
    { title: "mod.zip extracted", body: "To Downloads/mod" },
    { title: "Could not extract roms.7z", body: "Not enough free space (FileTree keeps 512 MB free)." },
  ]);
  const spanish = session("spanish", (finished) => {
    finished("extract", "done", 1, 1, "Downloads/mod", "", "", "mod.zip");
    finished("extract", "failed", 0, 1, "Downloads", "unsafe_archive", "data", "evil.zip");
  });
  assert.deepEqual(spanish, [
    { title: "mod.zip descomprimido", body: "A Downloads/mod" },
    { title: "No se pudo descomprimir evil.zip",
      body: "Un elemento (data) intenta escribir fuera de la carpeta. Por seguridad no se extrajo nada." },
  ]);
});

test("transfer toasts follow the Steam language", () => {
  const shown = session("latam", (finished) => {
    finished("move", "done", 2, 2, "Documents/Notas", "", "", "");
    finished("move", "failed", 1, 2, "Music", "denied", "song.flac", "");
  });
  assert.deepEqual(shown, [
    { title: "2 elementos movidos", body: "A Documents/Notas" },
    { title: "No se pudo mover song.flac", body: "Sin permiso para song.flac." },
  ]);
});
