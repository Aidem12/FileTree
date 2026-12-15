import {
  addEventListener, callable, definePlugin, removeEventListener, routerHook, toaster,
} from "@decky/api";
import {
  ButtonItem, ConfirmModal, DialogButton, Field, Focusable, Menu, MenuItem, Navigation, PanelSection,
  PanelSectionRow, ProgressBarWithInfo, TextField, showContextMenu, showModal, staticClasses,
} from "@decky/ui";
import { useCallback, useEffect, useRef, useState } from "react";
import type { IconType } from "react-icons";
import {
  FaArrowUp, FaCheckSquare, FaDownload, FaFile, FaFileAlt, FaFileArchive, FaFileAudio, FaFileImage,
  FaFilePdf, FaFileVideo, FaFolder, FaFolderOpen, FaFolderPlus, FaImage, FaLink, FaMusic, FaPaste,
  FaTimes, FaTrash, FaTrashRestore,
} from "react-icons/fa";
import {
  PlaceKey, describe, errorText, formatBytes, formatDate, loadSteamLanguage, strings,
} from "./i18n";
import { validName } from "./names";

const ROUTE = "/filetree";
const PLACES: PlaceKey[] = ["downloads", "documents", "pictures", "music"];

type Kind = "folder" | "file" | "link" | "other";
type Entry = { name: string; kind: Kind; size: number | null; modified: number };
type Listing = {
  place: PlaceKey; path: string[]; folder: string; entries: Entry[]; truncated: boolean;
  free: number; total: number;
};
type Failure = { error: string; name: string };
type TransferKind = "copy" | "move";
type Transfer = {
  kind: TransferKind; state: "running" | "done" | "cancelled" | "failed"; total: number; done: number;
  items: number; finished: number; current: string; error: string | null; error_name: string;
};
type TrashEntry = { name: string; kind: Kind; original: string; from: string; deleted: string; restorable: boolean };
type TrashListing = { entries: TrashEntry[]; size: number };
type Places = { places: { key: PlaceKey; folder: string }[]; busy: boolean; trash: number };
type Folder = { place: PlaceKey; path: string[] };
type View = Folder | { trash: true };
type Clip = Folder & { kind: TransferKind; names: string[] };

const getPlaces = callable<[], Places>("get_places");
const listFolder = callable<[PlaceKey, string[]], Listing | Failure>("list_folder");
const createFolder = callable<[PlaceKey, string[], string], { name: string } | Failure>("create_folder");
const renameItem = callable<[PlaceKey, string[], string, string], { name: string } | Failure>("rename");
const moveToTrash = callable<[PlaceKey, string[], string[]], { count: number } | Failure>("move_to_trash");
const startTransfer = callable<[TransferKind, PlaceKey, string[], string[], PlaceKey, string[]], Transfer | Failure>(
  "start_transfer");
const getTransfer = callable<[], Transfer | null>("get_transfer");
const cancelTransfer = callable<[], boolean>("cancel_transfer");
const listTrash = callable<[], TrashListing | Failure>("list_trash");
const restoreFromTrash = callable<[string[]], { count: number; place: PlaceKey; path: string[] } | Failure>(
  "restore_from_trash");
const deleteFromTrash = callable<[string[]], { count: number } | Failure>("delete_from_trash");
const emptyTrash = callable<[], { count: number } | Failure>("empty_trash");

const isFailure = (value: unknown): value is Failure =>
  typeof value === "object" && value !== null && "error" in value;
const isTrash = (view: View): view is { trash: true } => "trash" in view;

const PLACE_ICONS: Record<PlaceKey, IconType> = {
  downloads: FaDownload, documents: FaFileAlt, pictures: FaImage, music: FaMusic,
};
const EXTENSIONS: [IconType, string[]][] = [
  [FaFileImage, ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "heic", "avif", "tif", "tiff"]],
  [FaFileAudio, ["mp3", "flac", "ogg", "opus", "wav", "m4a", "aac", "wma"]],
  [FaFileVideo, ["mp4", "mkv", "webm", "avi", "mov", "m4v"]],
  [FaFileArchive, ["zip", "7z", "rar", "tar", "gz", "xz", "zst", "bz2", "iso"]],
  [FaFilePdf, ["pdf"]],
  [FaFileAlt, ["txt", "md", "json", "ini", "cfg", "log", "xml", "yml", "yaml", "csv", "doc", "docx", "odt"]],
];

function iconFor(entry: { name: string; kind: Kind }): IconType {
  if (entry.kind === "folder") return FaFolder;
  if (entry.kind === "link") return FaLink;
  const extension = entry.name.includes(".") ? entry.name.split(".").pop()!.toLowerCase() : "";
  return EXTENSIONS.find(([, list]) => list.includes(extension))?.[0] ?? FaFile;
}

// The page opens on this view; the panel sets it before navigating.
let startView: View = { place: "downloads", path: [] };

function openView(view: View) {
  startView = view;
  Navigation.CloseSideMenus();
  Navigation.Navigate(ROUTE);
}

function NameModal({ closeModal, title, initial, onSave }: {
  closeModal?: () => void; title: string; initial: string; onSave: (name: string) => void;
}) {
  const t = strings();
  const [name, setName] = useState(initial);
  const valid = validName(name);
  return <ConfirmModal strTitle={title} strOKButtonText={t.save} strCancelButtonText={t.cancel}
    bOKDisabled={!valid} closeModal={closeModal} onOK={() => { if (valid) onSave(name.trim()); }}>
    <TextField label={t.name} value={name} focusOnMount onChange={event => setName(event.target.value)} />
    {!valid && name.trim() !== "" && <div style={{ color: "#ff8a80", fontSize: 13, marginTop: 6 }}>
      {t.errors.invalid_name("")}
    </div>}
  </ConfirmModal>;
}

function TransferBar({ transfer, onCancel }: { transfer: Transfer; onCancel: () => void }) {
  const t = strings();
  const progress = transfer.total ? transfer.done * 100 / transfer.total : 0;
  return <Focusable style={{ display: "flex", alignItems: "center", gap: 12, margin: "8px 0" }}>
    <div style={{ flex: 1 }}>
      <ProgressBarWithInfo nProgress={progress} nTransitionSec={0.4}
        sOperationText={t.transfer.running[transfer.kind](transfer.current || "…")}
        sTimeRemaining={`${formatBytes(transfer.done)} / ${formatBytes(transfer.total)}`} />
    </div>
    <DialogButton style={{ width: "auto", minWidth: 0 }} onClick={onCancel}>{t.transfer.cancel}</DialogButton>
  </Focusable>;
}

const smallButton = { width: "auto", minWidth: 0, padding: "0 14px", display: "flex", alignItems: "center", gap: 8 };

function FileTreePage() {
  const t = strings();
  const [view, setView] = useState<View>(startView);
  const [listing, setListing] = useState<Listing | null>(null);
  const [trash, setTrash] = useState<TrashListing | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [clip, setClip] = useState<Clip | null>(null);
  const [transfer, setTransfer] = useState<Transfer | null>(null);
  const [message, setMessage] = useState("");
  const mounted = useRef(true);
  const request = useRef(0);

  const load = useCallback(async (target: View) => {
    const ticket = ++request.current;
    try {
      if (isTrash(target)) {
        const result = await listTrash();
        if (!mounted.current || ticket !== request.current) return;
        if (isFailure(result)) setMessage(errorText(result.error, result.name));
        else setTrash(result);
        return;
      }
      const result = await listFolder(target.place, target.path);
      if (!mounted.current || ticket !== request.current) return;
      if (isFailure(result)) {
        setMessage(errorText(result.error, result.name));
        // The folder disappeared or is not allowed: go back to the place itself.
        if (target.path.length) setView({ place: target.place, path: [] });
      } else {
        setListing(result);
      }
    } catch {
      if (mounted.current) setMessage(errorText("io"));
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    void getTransfer().then(value => { if (mounted.current && value?.state === "running") setTransfer(value); });
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    setSelected([]);
    if (isTrash(view)) setListing(null); else setTrash(null);
    void load(view);
  }, [view, load]);

  const running = transfer?.state === "running";
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(async () => {
      const value = await getTransfer().catch(() => null);
      if (!mounted.current) return;
      setTransfer(value?.state === "running" ? value : null);
      if (value?.state !== "running") void load(view);
    }, 500);
    return () => clearInterval(timer);
  }, [running, view, load]);

  const go = (next: View) => { setMessage(""); setView(next); };
  const reload = () => load(view);
  const report = async (work: Promise<unknown>, success: (value: never) => string) => {
    const result = await work.catch(() => ({ error: "io", name: "" }));
    if (!mounted.current) return;
    setMessage(isFailure(result) ? errorText(result.error, result.name) : success(result as never));
    await reload();
  };

  if (isTrash(view)) {
    const entries = trash?.entries ?? [];
    const trashMenu = (entry: TrashEntry, target?: EventTarget) => showContextMenu(
      <Menu label={entry.name}>
        <MenuItem disabled={!entry.restorable} onSelected={() => report(restoreFromTrash([entry.name]),
          (value: { count: number }) => t.trashPage.restored(entry.name, value.count))}>
          {entry.restorable ? t.trashPage.restore : t.trashPage.elsewhere}
        </MenuItem>
        <MenuItem tone="destructive" onSelected={() => showModal(<ConfirmModal bDestructiveWarning
          strTitle={t.trashPage.deleteTitle(entry.name)} strDescription={t.trashPage.cannotUndo}
          strOKButtonText={t.trashPage.deleteForever} strCancelButtonText={t.cancel}
          onOK={() => report(deleteFromTrash([entry.name]), () => "")} />)}>
          {t.trashPage.deleteForever}
        </MenuItem>
      </Menu>, target ?? window);
    return <Page view={view} go={go}>
      <Focusable style={{ display: "flex", gap: 8, margin: "8px 0" }}>
        <DialogButton style={smallButton} disabled={!entries.length} onClick={() => showModal(<ConfirmModal
          bDestructiveWarning strTitle={t.trashPage.emptyTitle}
          strDescription={t.trashPage.emptyBody(entries.length, formatBytes(trash?.size ?? 0))}
          strOKButtonText={t.trashPage.emptyTrash(formatBytes(trash?.size ?? 0))} strCancelButtonText={t.cancel}
          onOK={() => report(emptyTrash(), () => "")} />)}>
          <FaTrash /> {t.trashPage.emptyTrash(formatBytes(trash?.size ?? 0))}
        </DialogButton>
      </Focusable>
      {message && <Notice text={message} />}
      {trash && !entries.length && <div style={{ opacity: .7, padding: 12 }}>{t.trashPage.empty}</div>}
      <Focusable style={{ display: "flex", flexDirection: "column" }}>
        {entries.map(entry => {
          const Icon = iconFor(entry);
          return <Field key={entry.name} label={entry.name} icon={<Icon />} focusable highlightOnFocus
            description={`${t.trashPage.from(entry.from)} · ${entry.deleted.replace("T", " ")}`}
            onActivate={event => trashMenu(entry, event?.target ?? undefined)}
            onOptionsButton={event => trashMenu(entry, event.target ?? undefined)}
            onOptionsActionDescription={t.hints.options}>
            {entry.restorable ? <FaTrashRestore style={{ opacity: .6 }} /> : null}
          </Field>;
        })}
      </Focusable>
    </Page>;
  }

  const folder: Folder = view;
  const entries = listing?.entries ?? [];
  const targets = (entry: Entry) => selected.length && selected.includes(entry.name) ? selected : [entry.name];
  const toggle = (name: string) =>
    setSelected(current => current.includes(name) ? current.filter(item => item !== name) : [...current, name]);
  const take = (kind: TransferKind, names: string[]) => {
    setClip({ kind, place: folder.place, path: folder.path, names });
    setSelected([]);
    setMessage(t.clipboard[kind](describe(names)));
  };
  const paste = async () => {
    if (!clip) return;
    const result = await startTransfer(clip.kind, clip.place, clip.path, clip.names, folder.place, folder.path)
      .catch(() => ({ error: "io", name: "" }));
    if (!mounted.current) return;
    if (isFailure(result)) {
      setMessage(errorText(result.error, result.name));
      return;
    }
    setClip(null);
    setMessage("");
    setTransfer(result);
  };
  const rename = (entry: Entry) => showModal(<NameModal title={t.renameTitle} initial={entry.name}
    onSave={name => report(renameItem(folder.place, folder.path, entry.name, name), () => "")} />);
  const newFolder = () => showModal(<NameModal title={t.newFolderTitle} initial={t.newFolderTitle}
    onSave={name => report(createFolder(folder.place, folder.path, name), () => "")} />);
  const trashItems = (names: string[]) => showModal(<ConfirmModal strTitle={t.trashTitle(describe(names))}
    strDescription={t.trashBody} strOKButtonText={t.trashConfirm} strCancelButtonText={t.cancel}
    onOK={() => { setSelected([]); void report(moveToTrash(folder.place, folder.path, names), () => t.trashed(describe(names))); }} />);
  const open = (entry: Entry) => go({ place: folder.place, path: [...folder.path, entry.name] });
  const menu = (entry: Entry, target?: EventTarget) => {
    const names = targets(entry);
    const one = names.length === 1;
    showContextMenu(<Menu label={describe(names)}>
      {one && entry.kind === "folder" && <MenuItem onSelected={() => open(entry)}>{t.menu.open}</MenuItem>}
      <MenuItem onSelected={() => toggle(entry.name)}>
        {selected.includes(entry.name) ? t.menu.unselect : t.menu.select}
      </MenuItem>
      <MenuItem disabled={running} onSelected={() => take("copy", names)}>{t.menu.copy}</MenuItem>
      <MenuItem disabled={running} onSelected={() => take("move", names)}>{t.menu.move}</MenuItem>
      {one && <MenuItem onSelected={() => rename(entry)}>{t.menu.rename}</MenuItem>}
      <MenuItem tone="destructive" onSelected={() => trashItems(names)}>{t.menu.trash}</MenuItem>
    </Menu>, target ?? window);
  };
  const location = [t.places[folder.place], ...folder.path].join(" / ");

  return <Page view={view} go={go}>
    <div style={{ display: "flex", justifyContent: "space-between", margin: "10px 0 4px", gap: 12 }}>
      <div style={{ fontSize: 18, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{location}</div>
      {listing && <div style={{ opacity: .7, whiteSpace: "nowrap" }}>{t.free(formatBytes(listing.free))}</div>}
    </div>
    <Focusable style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "4px 0 8px" }}>
      <DialogButton style={smallButton} disabled={!folder.path.length}
        onClick={() => go({ place: folder.place, path: folder.path.slice(0, -1) })}><FaArrowUp /> {t.up}</DialogButton>
      <DialogButton style={smallButton} onClick={newFolder}><FaFolderPlus /> {t.newFolder}</DialogButton>
      {clip && <DialogButton style={smallButton} disabled={running} onClick={paste}>
        <FaPaste /> {t.pasteHere(clip.names.length)}</DialogButton>}
      {clip && <DialogButton style={smallButton} onClick={() => { setClip(null); setMessage(""); }}>
        <FaTimes /> {t.cancelPaste}</DialogButton>}
      {selected.length > 0 && <DialogButton style={smallButton} onClick={() => setSelected([])}>
        <FaCheckSquare /> {t.clearSelection(selected.length)}</DialogButton>}
    </Focusable>
    {transfer && running && <TransferBar transfer={transfer} onCancel={() => void cancelTransfer()} />}
    {message && <Notice text={message} />}
    {!listing && !message && <div style={{ opacity: .7, padding: 12 }}>{t.loading}</div>}
    {listing && !entries.length && <div style={{ opacity: .7, padding: 12 }}>{t.empty}</div>}
    <Focusable style={{ display: "flex", flexDirection: "column" }}>
      {entries.map(entry => {
        const Icon = iconFor(entry);
        const isSelected = selected.includes(entry.name);
        const details = [entry.size != null ? formatBytes(entry.size) : "", formatDate(entry.modified)]
          .filter(Boolean).join(" · ");
        return <Field key={entry.name} label={entry.name} description={details} focusable highlightOnFocus
          icon={<Icon color={entry.kind === "folder" ? "#ffc875" : undefined} />}
          onActivate={event => entry.kind === "folder" ? open(entry) : menu(entry, event?.target ?? undefined)}
          onOptionsButton={event => menu(entry, event.target ?? undefined)} onOptionsActionDescription={t.hints.options}
          onSecondaryButton={() => toggle(entry.name)}
          onSecondaryActionDescription={isSelected ? t.menu.unselect : t.hints.select}>
          {isSelected ? <FaCheckSquare color="#1a9fff" /> : null}
        </Field>;
      })}
    </Focusable>
    {listing?.truncated && <div style={{ opacity: .7, padding: 12 }}>{t.truncated}</div>}
  </Page>;
}

function Notice({ text }: { text: string }) {
  return <div style={{ padding: "6px 10px", margin: "4px 0", borderRadius: 4, background: "#ffffff14" }}>{text}</div>;
}

function Page({ view, go, children }: { view: View; go: (view: View) => void; children: React.ReactNode }) {
  const t = strings();
  return <div style={{ marginTop: 40, height: "calc(100% - 40px)", overflowY: "auto", padding: "8px 24px 40px",
    boxSizing: "border-box" }}>
    <Focusable style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
      {PLACES.map(key => {
        const Icon = PLACE_ICONS[key];
        const active = !isTrash(view) && view.place === key;
        return <DialogButton key={key} style={{ ...smallButton, opacity: active ? 1 : .75,
          borderBottom: active ? "2px solid #1a9fff" : "2px solid transparent" }}
          onClick={() => go({ place: key, path: [] })}><Icon /> {t.places[key]}</DialogButton>;
      })}
      <DialogButton style={{ ...smallButton, opacity: isTrash(view) ? 1 : .75,
        borderBottom: isTrash(view) ? "2px solid #1a9fff" : "2px solid transparent" }}
        onClick={() => go({ trash: true })}><FaTrash /> {t.trash}</DialogButton>
    </Focusable>
    {children}
  </div>;
}

function Panel() {
  const t = strings();
  const [places, setPlaces] = useState<Places | null>(null);
  const [transfer, setTransfer] = useState<Transfer | null>(null);
  useEffect(() => {
    let alive = true;
    const refresh = async () => {
      const [info, job] = await Promise.all([getPlaces().catch(() => null), getTransfer().catch(() => null)]);
      if (!alive) return;
      setPlaces(info);
      setTransfer(job?.state === "running" ? job : null);
    };
    void refresh();
    const timer = setInterval(refresh, 1500);
    return () => { alive = false; clearInterval(timer); };
  }, []);
  return <PanelSection>
    {PLACES.map(key => {
      const Icon = PLACE_ICONS[key];
      return <PanelSectionRow key={key}>
        <ButtonItem layout="below" onClick={() => openView({ place: key, path: [] })}>
          <span style={{ display: "flex", alignItems: "center", gap: 10 }}><Icon /> {t.places[key]}</span>
        </ButtonItem>
      </PanelSectionRow>;
    })}
    <PanelSectionRow>
      <ButtonItem layout="below" onClick={() => openView({ trash: true })}
        description={places ? t.trashCount(places.trash) : undefined}>
        <span style={{ display: "flex", alignItems: "center", gap: 10 }}><FaTrash /> {t.trash}</span>
      </ButtonItem>
    </PanelSectionRow>
    {transfer && <PanelSectionRow>
      <ProgressBarWithInfo nProgress={transfer.total ? transfer.done * 100 / transfer.total : 0}
        sOperationText={t.transfer.running[transfer.kind](transfer.current || "…")} />
    </PanelSectionRow>}
    <PanelSectionRow><div style={{ fontSize: 12, opacity: .8 }}>{t.panelHelp}</div></PanelSectionRow>
  </PanelSection>;
}

// Short toast when a copy or move ends, also with the page closed.
function transferToast(kind: TransferKind, state: string, finished: number, items: number, folder: string,
  error: string, errorName: string, single: string) {
  const t = strings();
  if (state === "done") {
    toaster.toast({ title: t.transfer.done[kind](single || t.item(finished), finished), body: t.transfer.to(folder) });
  } else if (state === "cancelled") {
    toaster.toast({ title: t.transfer.cancelled[kind], body: t.transfer.cancelledBody(finished, items) });
  } else {
    toaster.toast({ title: t.transfer.failed[kind](errorName || single || t.item(items)), body: errorText(error, errorName) });
  }
}

export default definePlugin(() => {
  void loadSteamLanguage();
  routerHook.addRoute(ROUTE, FileTreePage, { exact: true });
  const listener = addEventListener<[TransferKind, string, number, number, string, string, string, string]>(
    "transfer_finished", transferToast);
  return {
    name: "FileTree",
    titleView: <div className={staticClasses.Title}>FileTree</div>,
    content: <Panel />,
    icon: <FaFolderOpen />,
    onDismount() {
      removeEventListener("transfer_finished", listener);
      routerHook.removeRoute(ROUTE);
    },
  };
});
