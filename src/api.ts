import { callable } from "@decky/api";
import type { PlaceKey, SortKey } from "./i18n";

export type Kind = "folder" | "file" | "link" | "other";
export type Entry = { name: string; kind: Kind; size: number | null; modified: number };
export type Listing = {
  place: PlaceKey; path: string[]; folder: string; entries: Entry[]; truncated: boolean;
  free: number; total: number;
};
export type Failure = { error: string; name: string };
export type TransferKind = "copy" | "move" | "extract";
export type Transfer = {
  kind: TransferKind; state: "running" | "done" | "cancelled" | "failed"; total: number; done: number;
  items: number; finished: number; current: string; error: string | null; error_name: string; result?: string;
};
export type TrashEntry = {
  name: string; kind: Kind; original: string; from: string; deleted: string; restorable: boolean;
};
export type TrashListing = { entries: TrashEntry[]; size: number };
export type Places = { places: { key: PlaceKey; folder: string }[]; busy: boolean; trash: number };
export type ViewMode = "list" | "details" | "small" | "medium" | "large";
export type Settings = {
  views: Record<PlaceKey, ViewMode>; sorts: Record<PlaceKey, SortKey>;
  /** AppImage shortcuts that only exist while the program runs: program key -> Steam app id. */
  temporary: Record<string, number>;
};
export type Properties = {
  size: number; files: number; folders: number; links: number; partial: boolean; modified?: number;
  kind?: "file" | "folder" | "link";
};
export type ShotGame = { app: string; count: number; size: number; latest: number };
export type Shot = { id: string; name: string; size: number; modified: number };
export type Program = {
  path: string; folder: string; title: string; key: string; shortcut: number | null; launcher: string;
  /** The shortcut was added to the library on purpose (not removed when the program closes). */
  kept: boolean;
};
/** What an AppImage printed the last time; code null: still open, or closed from Steam. */
export type ProgramLog = {
  code: number | null; seconds: number | null; started: string | null; lines: string[]; cut: boolean; admin: boolean;
};
export type Folder = { place: PlaceKey; path: string[] };
export type FileRef = Folder & { name: string };
export type TextFormat = { encoding: "utf-8" | "latin-1"; bom: boolean; newline: "lf" | "crlf"; final_newline: boolean };
export type TextFile = TextFormat & { lines: string[]; version: string; size: number };

export const getPlaces = callable<[], Places>("get_places");
export const getSettings = callable<[], Settings>("get_settings");
export const setView = callable<[PlaceKey, ViewMode], Settings | Failure>("set_view");
export const listFolder = callable<[PlaceKey, string[]], Listing | Failure>("list_folder");
export const createFolder = callable<[PlaceKey, string[], string], { name: string } | Failure>("create_folder");
export const createTextFile = callable<[PlaceKey, string[], string], { name: string } | Failure>("create_text_file");
export const renameItem = callable<[PlaceKey, string[], string, string], { name: string } | Failure>("rename");
export const moveToTrash = callable<[PlaceKey, string[], string[]], { count: number } | Failure>("move_to_trash");
export const startTransfer = callable<
  [TransferKind, PlaceKey, string[], string[], PlaceKey, string[]], Transfer | Failure>("start_transfer");
export const getTransfer = callable<[], Transfer | null>("get_transfer");
export const cancelTransfer = callable<[], boolean>("cancel_transfer");
export const listTrash = callable<[], TrashListing | Failure>("list_trash");
export const restoreFromTrash = callable<[string[]], { count: number; place: PlaceKey; path: string[] } | Failure>(
  "restore_from_trash");
export const deleteFromTrash = callable<[string[]], { count: number } | Failure>("delete_from_trash");
export const emptyTrash = callable<[], { count: number } | Failure>("empty_trash");
export const readText = callable<[PlaceKey, string[], string], TextFile | Failure>("read_text");
export const writeText = callable<
  [PlaceKey, string[], string, string[], TextFormat, string | null], { version: string; size: number } | Failure>(
  "write_text");
export const setSort = callable<[PlaceKey, SortKey], Settings | Failure>("set_sort");
export const getProperties = callable<[PlaceKey, string[], string[]], Properties | Failure>("get_properties");
export const startExtract = callable<[PlaceKey, string[], string], Transfer | Failure>("start_extract");
export const listScreenshotGames = callable<[], { games: ShotGame[] } | Failure>("list_screenshot_games");
export const listScreenshots = callable<[string], { app: string; shots: Shot[] } | Failure>("list_screenshots");
export const readScreenshot = callable<[string, string, boolean], { url: string; size: number } | Failure>(
  "read_screenshot");
export const copyScreenshots = callable<[string, string[] | null, string, string], Transfer | Failure>(
  "copy_screenshots");
export const prepareProgram = callable<[PlaceKey, string[], string], Program | Failure>("prepare_program");
export const rememberShortcut = callable<[string, number, boolean], { ok: boolean } | Failure>("remember_shortcut");
export const rememberCompatTool = callable<[string, string, string[]], { ok: boolean } | Failure>(
  "remember_compat_tool");
export const forgetShortcut =callable<[number], { ok: boolean } | Failure>("forget_shortcut");
export const programLog = callable<[string], ProgramLog | Failure>("program_log");
export const finishedProgram = callable<
  [number], { key: string; temporary: boolean; log: ProgramLog | null } | { none: true } | Failure>("finished_program");
export const readImage = callable<[PlaceKey, string[], string], { url: string; size: number } | Failure>("read_image");
export const getThumbnail = callable<[PlaceKey, string[], string], { url: string | null } | Failure>("get_thumbnail");
export const storeThumbnail = callable<[PlaceKey, string[], string, string], { ok: boolean } | Failure>(
  "store_thumbnail");

export const isFailure = (value: unknown): value is Failure =>
  typeof value === "object" && value !== null && !("state" in value)
  && typeof (value as { error?: unknown }).error === "string";

// A rejected call (backend restarted, socket closed) is shown like a backend error.
export const settle = <T,>(work: Promise<T>): Promise<T | Failure> =>
  work.catch(() => ({ error: "io", name: "" }));
