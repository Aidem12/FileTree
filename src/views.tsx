import { Field, Focusable } from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import { FaCheckSquare, FaFileImage } from "react-icons/fa";
import { Entry, Folder, ViewMode, getThumbnail, isFailure, readImage, settle, storeThumbnail } from "./api";
import { formatBytes, formatDate, strings } from "./i18n";
import { extension, iconFor, isImage } from "./kinds";

type Handlers = {
  folder: Folder;
  entries: Entry[];
  selected: string[];
  onActivate: (entry: Entry, target?: EventTarget) => void;
  onOptions: (entry: Entry, target?: EventTarget) => void;
  onToggle: (entry: Entry) => void;
};

const MAINTAIN_X = 2;        // NavEntryPositionPreferences.MAINTAIN_X: up/down keeps the column
const IMAGE_LIMIT = 30 * 1024 * 1024;
const THUMB_SIZE = 256;
const TILES: Record<"small" | "medium" | "large", { width: number; picture: number }> = {
  small: { width: 112, picture: 64 },
  medium: { width: 172, picture: 124 },
  large: { width: 262, picture: 210 },
};

function typeName(entry: Entry) {
  const t = strings();
  if (entry.kind === "folder") return t.folderType;
  return extension(entry.name).toUpperCase() || t.fileType;
}

function legend(selected: boolean) {
  const t = strings();
  return {
    onOptionsActionDescription: t.hints.options,
    onSecondaryActionDescription: selected ? t.menu.unselect : t.hints.select,
  };
}

export function EntryView(props: Handlers & { mode: ViewMode }) {
  if (props.mode === "list" || props.mode === "details") return <Rows {...props} details={props.mode === "details"} />;
  return <Tiles {...props} size={props.mode} />;
}

function Rows({ entries, selected, onActivate, onOptions, onToggle, details }: Handlers & { details: boolean }) {
  const t = strings();
  const column = (width: number, text: string, align: "left" | "right" = "left") =>
    <div style={{ width, textAlign: align, opacity: .75, whiteSpace: "nowrap", overflow: "hidden" }}>{text}</div>;
  return <>
    {details && <div style={{ display: "flex", gap: 16, padding: "4px 16px 4px 52px", fontSize: 13, opacity: .6 }}>
      <div style={{ flex: 1 }}>{t.columns.name}</div>
      {column(90, t.columns.type)}{column(90, t.columns.size, "right")}{column(130, t.columns.modified)}
    </div>}
    <Focusable style={{ display: "flex", flexDirection: "column" }}>
      {entries.map(entry => {
        const Icon = iconFor(entry);
        const isSelected = selected.includes(entry.name);
        return <Field key={entry.name} label={entry.name} focusable highlightOnFocus
          padding={details ? "standard" : "compact"} bottomSeparator={details ? "standard" : "none"}
          icon={<Icon color={entry.kind === "folder" ? "#ffc875" : undefined} />}
          onActivate={event => onActivate(entry, event?.target ?? undefined)}
          onOptionsButton={event => onOptions(entry, event.target ?? undefined)}
          onMenuButton={event => onOptions(entry, event.target ?? undefined)}
          onSecondaryButton={() => onToggle(entry)} {...legend(isSelected)}>
          <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
            {details && column(90, typeName(entry))}
            {details && column(90, entry.size != null ? formatBytes(entry.size) : "", "right")}
            {details && column(130, formatDate(entry.modified))}
            {isSelected && <FaCheckSquare color="#1a9fff" />}
          </div>
        </Field>;
      })}
    </Focusable>
  </>;
}

function Tiles({ folder, entries, selected, onActivate, onOptions, onToggle, size }: Handlers & {
  size: "small" | "medium" | "large";
}) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(1200);
  useEffect(() => {
    const node = box.current;
    if (!node) return;
    setWidth(node.clientWidth || 1200);
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setWidth(node.clientWidth || 1200));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const tile = TILES[size];
  const gap = 10;
  const columns = Math.max(1, Math.floor((width + gap) / (tile.width + gap)));
  const rows: Entry[][] = [];
  for (let index = 0; index < entries.length; index += columns) rows.push(entries.slice(index, index + columns));
  return <div ref={box}>
    <Focusable style={{ display: "flex", flexDirection: "column", gap }}>
      {rows.map(row => <Focusable key={row[0].name} flow-children="row" navEntryPreferPosition={MAINTAIN_X}
        style={{ display: "flex", gap }}>
        {row.map(entry => {
          const Icon = iconFor(entry);
          const isSelected = selected.includes(entry.name);
          return <Focusable key={entry.name} className="ft-item" focusClassName="ft-focus"
            style={{ width: tile.width, padding: 6, boxSizing: "border-box", position: "relative",
              background: isSelected ? "rgba(26, 159, 255, 0.18)" : undefined }}
            onActivate={event => onActivate(entry, event?.target ?? undefined)}
            onOptionsButton={event => onOptions(entry, event.target ?? undefined)}
          onMenuButton={event => onOptions(entry, event.target ?? undefined)}
            onSecondaryButton={() => onToggle(entry)} {...legend(isSelected)}>
            <div style={{ height: tile.picture, display: "flex", alignItems: "center", justifyContent: "center" }}>
              {isImage(entry)
                ? <Thumb folder={folder} entry={entry} size={tile.picture} />
                : <Icon size={tile.picture * .55} color={entry.kind === "folder" ? "#ffc875" : "#c7d5e0"} />}
            </div>
            <div style={{ marginTop: 4, fontSize: size === "small" ? 12 : 13, textAlign: "center", lineHeight: 1.25,
              overflow: "hidden", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical",
              wordBreak: "break-word" }}>{entry.name}</div>
            {isSelected && <FaCheckSquare color="#1a9fff" style={{ position: "absolute", top: 6, right: 6 }} />}
          </Focusable>;
        })}
      </Focusable>)}
    </Focusable>
  </div>;
}

// Thumbnails: made one at a time, only for tiles near the screen, and kept by the backend.
const thumbs = new Map<string, string>();
const queue: (() => Promise<void>)[] = [];
let working = false;

async function pump() {
  if (working) return;
  working = true;
  while (queue.length) {
    const job = queue.shift()!;
    try { await job(); } catch { /* a broken image keeps its icon */ }
  }
  working = false;
}

function remember(key: string, url: string) {
  thumbs.set(key, url);
  if (thumbs.size > 600) thumbs.delete(thumbs.keys().next().value as string);
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = reject;
    image.src = url;
  });
}

async function makeThumbnail(folder: Folder, entry: Entry): Promise<string | null> {
  const cached = await settle(getThumbnail(folder.place, folder.path, entry.name));
  if (!isFailure(cached) && cached.url) return cached.url;
  if ((entry.size ?? 0) > IMAGE_LIMIT) return null;
  const full = await settle(readImage(folder.place, folder.path, entry.name));
  if (isFailure(full)) return null;
  const image = await loadImage(full.url);
  const scale = Math.min(1, THUMB_SIZE / Math.max(image.naturalWidth, image.naturalHeight, 1));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
  const context = canvas.getContext("2d");
  if (!context) return null;
  context.fillStyle = "#1b2838";   // JPEG has no transparency
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  const url = canvas.toDataURL("image/jpeg", 0.8);
  void settle(storeThumbnail(folder.place, folder.path, entry.name, url));
  return url;
}

function Thumb({ folder, entry, size }: { folder: Folder; entry: Entry; size: number }) {
  const key = `${folder.place}/${folder.path.join("/")}/${entry.name}:${entry.modified}:${entry.size}`;
  const [url, setUrl] = useState<string | null>(thumbs.get(key) ?? null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const known = thumbs.get(key);
    if (known) { setUrl(known); return; }
    setUrl(null);
    let cancelled = false;
    let queued = false;
    const start = () => {
      if (queued) return;
      queued = true;
      queue.push(async () => {
        if (cancelled) return;
        const made = await makeThumbnail(folder, entry);
        if (made) remember(key, made);
        if (made && !cancelled) setUrl(made);
      });
      void pump();
    };
    const node = box.current;
    if (node && typeof IntersectionObserver !== "undefined") {
      const observer = new IntersectionObserver(items => {
        if (items.some(item => item.isIntersecting)) { observer.disconnect(); start(); }
      }, { rootMargin: "400px" });
      observer.observe(node);
      return () => { cancelled = true; observer.disconnect(); };
    }
    start();
    return () => { cancelled = true; };
  }, [key]);
  return <div ref={box} style={{ width: size, height: size, display: "flex", alignItems: "center", justifyContent: "center" }}>
    {url
      ? <img src={url} alt="" style={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain", borderRadius: 3 }} />
      : <FaFileImage size={size * .5} style={{ opacity: .45 }} />}
  </div>;
}
