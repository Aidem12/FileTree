import type { IconType } from "react-icons";
import {
  FaDownload, FaFile, FaFileAlt, FaFileArchive, FaFileAudio, FaFileImage, FaFilePdf, FaFileVideo, FaFolder,
  FaImage, FaLink, FaMusic, FaRocket,
} from "react-icons/fa";
import type { Kind } from "./api";
import type { PlaceKey } from "./i18n";

export const PLACE_ICONS: Record<PlaceKey, IconType> = {
  downloads: FaDownload, documents: FaFileAlt, pictures: FaImage, music: FaMusic,
};

// Same list as backend/images.py MIME.
export const IMAGE_EXTENSIONS = ["png", "jpg", "jpeg", "gif", "webp", "bmp", "avif"];
// Opened in the editor with A; any other file can still be opened from the menu.
export const TEXT_EXTENSIONS = [
  "txt", "md", "ini", "cfg", "conf", "json", "log", "xml", "yml", "yaml", "csv", "toml", "properties",
  "sh", "desktop", "vdf", "lua", "nfo",
];
const GROUPS: [IconType, string[]][] = [
  [FaFileImage, [...IMAGE_EXTENSIONS, "svg", "heic", "tif", "tiff"]],
  [FaFileAudio, ["mp3", "flac", "ogg", "opus", "wav", "m4a", "aac", "wma"]],
  [FaFileVideo, ["mp4", "mkv", "webm", "avi", "mov", "m4v"]],
  [FaFileArchive, ["zip", "7z", "rar", "tar", "gz", "xz", "zst", "zstd", "bz2", "tgz", "txz", "tzst", "tbz2", "iso"]],
  [FaFilePdf, ["pdf"]],
  [FaFileAlt, [...TEXT_EXTENSIONS, "doc", "docx", "odt"]],
];

export function extension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : "";
}

export const isImage = (entry: { name: string; kind: Kind }) =>
  entry.kind === "file" && IMAGE_EXTENSIONS.includes(extension(entry.name));
export const isText = (entry: { name: string; kind: Kind }) =>
  entry.kind === "file" && TEXT_EXTENSIONS.includes(extension(entry.name));

// Same list as backend/archives.py SUFFIXES.
const ARCHIVES = [".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz", ".tar", ".zip", ".7z", ".rar",
  ".tar.zst", ".tar.zstd", ".tzst"];
export const isArchive = (entry: { name: string; kind: Kind }) => {
  const lower = entry.name.toLowerCase();
  return entry.kind === "file" && ARCHIVES.some(suffix => lower.endsWith(suffix) && lower.length > suffix.length);
};

// AppImage programs open through Steam (see programs.tsx).
export const isProgram = (entry: { name: string; kind: Kind }) =>
  entry.kind === "file" && extension(entry.name) === "appimage";

export function iconFor(entry: { name: string; kind: Kind }): IconType {
  if (entry.kind === "folder") return FaFolder;
  if (entry.kind === "link") return FaLink;
  const ext = extension(entry.name);
  if (ext === "appimage") return FaRocket;
  return GROUPS.find(([, list]) => list.includes(ext))?.[0] ?? FaFile;
}
