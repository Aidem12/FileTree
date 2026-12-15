import { useEffect, useState } from "react";
import { Entry, Folder, Properties, getProperties, isFailure, settle } from "./api";
import { SortKey, describe, errorText, formatBytes, formatDate, strings } from "./i18n";
import { extension } from "./kinds";

const byName = (a: Entry, b: Entry) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: "base" });

/** Folders first, then the chosen order; equal values fall back to the name. */
export function sortEntries(entries: Entry[], key: SortKey): Entry[] {
  const descending = key.endsWith("-desc");
  const field = key.replace("-desc", "");
  return [...entries].sort((a, b) => {
    const folders = Number(b.kind === "folder") - Number(a.kind === "folder");
    if (folders) return folders;
    const result = field === "date" ? a.modified - b.modified
      : field === "size" ? (a.size ?? 0) - (b.size ?? 0)
      : byName(a, b);
    return (descending ? -result : result) || byName(a, b);
  });
}

export function filterEntries(entries: Entry[], text: string): Entry[] {
  const needle = text.trim().toLocaleLowerCase();
  return needle ? entries.filter(entry => entry.name.toLocaleLowerCase().includes(needle)) : entries;
}

/** Contents of the Properties dialog; counts in the backend (a big folder takes a moment). */
export function PropertiesBody({ folder, names, location }: { folder: Folder; names: string[]; location: string }) {
  const t = strings();
  const p = t.properties;
  const [info, setInfo] = useState<Properties | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    void settle(getProperties(folder.place, folder.path, names)).then(result => {
      if (!alive) return;
      if (isFailure(result)) setError(errorText(result.error, result.name)); else setInfo(result);
    });
    return () => { alive = false; };
  }, []);

  const row = (label: string, value: string) => <div key={label} style={{ display: "flex", gap: 16, padding: "3px 0" }}>
    <div style={{ width: 120, flexShrink: 0, opacity: .65 }}>{label}</div>
    <div style={{ wordBreak: "break-word" }}>{value}</div>
  </div>;
  if (error) return <div>{error}</div>;
  if (!info) return <div style={{ opacity: .75 }}>{p.calculating}</div>;
  const single = names.length === 1;
  const ext = extension(names[0]);
  const type = !single ? "" : info.kind === "file" && ext ? `${ext.toUpperCase()} · ${p.kinds.file}`
    : p.kinds[info.kind ?? "file"];
  const folders = info.kind !== "file" && info.kind !== "link";
  return <div style={{ fontSize: 14 }}>
    {row(p.name, describe(names))}
    {row(p.location, location)}
    {single && row(p.type, type)}
    {row(p.size, `${formatBytes(info.size)} (${p.bytes(info.size)})`)}
    {(folders || !single) && row(p.contains, p.contents(info.files, info.folders))}
    {info.links > 0 && row("", p.links(info.links))}
    {info.modified != null && row(p.modified, formatDate(info.modified))}
    {info.partial && <div style={{ color: "#ffc875", marginTop: 6 }}>{p.partial}</div>}
  </div>;
}
