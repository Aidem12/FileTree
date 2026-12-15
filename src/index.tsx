import { addEventListener, definePlugin, removeEventListener, routerHook, toaster } from "@decky/api";
import {
  ButtonItem, ConfirmModal, DialogButton, Field, Focusable, GamepadEvent, Menu, MenuItem, Navigation, PanelSection,
  PanelSectionRow, ProgressBarWithInfo, showContextMenu, showModal, staticClasses,
} from "@decky/ui";
import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import {
  FaArrowUp, FaCamera, FaCheckSquare, FaCopy, FaEye, FaFileMedical, FaFolderOpen, FaFolderPlus, FaPaste, FaSearch,
  FaSortAmountDown, FaTimes, FaTrash, FaTrashRestore,
} from "react-icons/fa";
import {
  Entry, FileRef, Folder, Listing, Places, Transfer, TransferKind, TrashEntry, TrashListing, ViewMode,
  cancelTransfer, createFolder, createTextFile, deleteFromTrash, emptyTrash, getPlaces, getSettings, getTransfer,
  isFailure, listFolder, listTrash, moveToTrash, readImage, readScreenshot, renameItem, restoreFromTrash, setSort,
  setView, settle, startExtract, startTransfer,
} from "./api";
import { PropertiesBody, filterEntries, sortEntries } from "./details";
import { Editor } from "./editor";
import { PlaceKey, SortKey, describe, errorText, formatBytes, loadSteamLanguage, strings } from "./i18n";
import { PLACE_ICONS, iconFor, isArchive, isImage, isProgram, isText } from "./kinds";
import { FOCUS_CSS, Notice, PromptModal } from "./modals";
import { PROGRAMS_ENABLED, confirmProgram, openProgramLog, watchPrograms } from "./programs";

// Opening AppImages is switched off (see PROGRAMS_ENABLED): they are listed but cannot be run.
const runnable = (entry: Entry) => PROGRAMS_ENABLED && isProgram(entry);
import { ShotsPage, copyShots, shotName } from "./shots";
import { Viewer } from "./viewer";
import { EntryView } from "./views";

const ROUTE = "/filetree";
const PLACES: PlaceKey[] = ["downloads", "documents", "pictures", "music"];
const VIEW_MODES: ViewMode[] = ["list", "details", "small", "medium", "large"];
const SORTS: SortKey[] = ["name", "name-desc", "date-desc", "date", "size-desc", "size"];
// L1 / R1 go through the tabs in this order.
type Tab = PlaceKey | "shots" | "trash";
const TABS: Tab[] = [...PLACES, "shots", "trash"];
const BUMPER_LEFT = 5;
const BUMPER_RIGHT = 6;

// Steam screenshots: the list of games, or the screenshots of one game.
type ShotsView = { shots: true; app?: string };
type View = Folder | { trash: true } | ShotsView | { editor: FileRef; back: Folder }
  | { viewer: Folder | { app: string }; names: string[]; index: number };
type Clip = Folder & { kind: Exclude<TransferKind, "extract">; names: string[] };

const isFolderView = (view: View): view is Folder => "place" in view;

// The page opens on this view; the panel sets it before navigating.
let startView: View = { place: "downloads", path: [] };
// What was copied or cut stays while FileTree is closed and reopened.
let savedClip: Clip | null = null;

function openView(view: View) {
  startView = view;
  Navigation.CloseSideMenus();
  Navigation.Navigate(ROUTE);
}

const smallButton = { width: "auto", minWidth: 0, padding: "0 14px", display: "flex", alignItems: "center", gap: 8 };

function TransferBar({ transfer }: { transfer: Transfer }) {
  const t = strings();
  return <Focusable style={{ display: "flex", alignItems: "center", gap: 12, margin: "8px 0" }}>
    <div style={{ flex: 1 }}>
      <ProgressBarWithInfo nProgress={transfer.total ? transfer.done * 100 / transfer.total : 0} nTransitionSec={0.4}
        indeterminate={!transfer.total}
        sOperationText={t.transfer.running[transfer.kind](transfer.current || "…")}
        sTimeRemaining={`${formatBytes(transfer.done)} / ${formatBytes(transfer.total)}`} />
    </div>
    <DialogButton style={smallButton} onClick={() => void cancelTransfer()}>{t.transfer.cancel}</DialogButton>
  </Focusable>;
}

function FileTreePage() {
  const t = strings();
  const [view, setViewState] = useState<View>(startView);
  const [listing, setListing] = useState<Listing | null>(null);
  const [trash, setTrash] = useState<TrashListing | null>(null);
  const [modes, setModes] = useState<Record<PlaceKey, ViewMode> | null>(null);
  const [sorts, setSorts] = useState<Record<PlaceKey, SortKey> | null>(null);
  const [filter, setFilter] = useState("");
  const lastFolder = useRef("");
  const [selected, setSelected] = useState<string[]>([]);
  const [clip, setClipState] = useState<Clip | null>(savedClip);
  const [transfer, setTransfer] = useState<Transfer | null>(null);
  const [message, setMessage] = useState("");
  const mounted = useRef(true);
  const request = useRef(0);
  const tabBar = useRef<HTMLDivElement>(null);

  const setClip = (value: Clip | null) => { savedClip = value; setClipState(value); };

  const load = useCallback(async (target: View) => {
    const ticket = ++request.current;
    if ("trash" in target) {
      const result = await settle(listTrash());
      if (!mounted.current || ticket !== request.current) return;
      if (isFailure(result)) setMessage(errorText(result.error, result.name)); else setTrash(result);
    } else if (isFolderView(target)) {
      const result = await settle(listFolder(target.place, target.path));
      if (!mounted.current || ticket !== request.current) return;
      if (isFailure(result)) {
        setMessage(errorText(result.error, result.name));
        // The folder disappeared or is not allowed: go back to the place itself.
        if (target.path.length) setViewState({ place: target.place, path: [] });
      } else {
        setListing(result);
      }
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    void settle(getSettings()).then(value => {
      if (mounted.current && !isFailure(value)) { setModes(value.views); setSorts(value.sorts); }
    });
    void settle(getTransfer()).then(value => {
      if (mounted.current && value && !isFailure(value) && value.state === "running") setTransfer(value);
    });
    return () => { mounted.current = false; };
  }, []);

  // The search is for one folder: it ends when another folder opens (not when an image or file is opened).
  const where = isFolderView(view) ? `${view.place}/${view.path.join("/")}` : "";
  useEffect(() => {
    if (where && where !== lastFolder.current) { lastFolder.current = where; setFilter(""); }
  }, [where]);

  useEffect(() => {
    if (isFolderView(view) || "trash" in view) {
      setSelected([]);
      if ("trash" in view) setListing(null); else setTrash(null);
      void load(view);
    }
  }, [view, load]);

  const running = transfer?.state === "running";
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(async () => {
      const value = await settle(getTransfer());
      if (!mounted.current) return;
      const still = value && !isFailure(value) && value.state === "running";
      setTransfer(still ? value : null);
      if (!still) void load(view);
    }, 500);
    return () => clearInterval(timer);
  }, [running, view, load]);

  const go = (next: View) => { setMessage(""); setViewState(next); };
  const report = async (work: Promise<unknown>, success: (value: never) => string) => {
    const result = await settle(work);
    if (!mounted.current) return;
    setMessage(isFailure(result) ? errorText(result.error, result.name) : success(result as never));
    await load(view);
  };

  let body: ReactNode;
  let back: (() => void) | undefined;

  if ("editor" in view) {
    const returnTo = view.back;
    body = <Editor file={view.editor} onClose={() => go(returnTo)} />;
  } else if ("viewer" in view) {
    const source = view.viewer;
    if ("place" in source) {
      body = <Viewer names={view.names} start={view.index} onClose={() => go(source)}
        load={name => readImage(source.place, source.path, name)}
        onTrash={name => moveToTrash(source.place, source.path, [name])} />;
    } else {
      body = <Viewer names={view.names} start={view.index} onClose={() => go({ shots: true, app: source.app })}
        load={id => readScreenshot(source.app, id, false)} label={shotName}
        actions={[{ label: t.shots.copyOne, icon: <FaCopy />, run: async id => {
          const result = await copyShots(source.app, [id]);
          if (typeof result === "string") return result;
          setTransfer(result);
          return t.shots.started(1);
        } }]} />;
    }
  } else if ("shots" in view) {
    body = <ShotsPage key={view.app ?? "games"} app={view.app} running={running} message={message}
      status={transfer && running ? <TransferBar transfer={transfer} /> : null} report={setMessage}
      onStarted={(started, count) => { setTransfer(started); setMessage(t.shots.started(count)); }}
      openGame={app => go({ shots: true, app })}
      view={(app, ids, index) => go({ viewer: { app }, names: ids, index })} />;
    if (view.app) back = () => go({ shots: true });
  } else if ("trash" in view) {
    const entries = trash?.entries ?? [];
    const size = formatBytes(trash?.size ?? 0);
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
    body = <>
      <Focusable style={{ display: "flex", gap: 8, margin: "8px 0" }}>
        <DialogButton style={smallButton} disabled={!entries.length} onClick={() => showModal(<ConfirmModal
          bDestructiveWarning strTitle={t.trashPage.emptyTitle} strDescription={t.trashPage.emptyBody(entries.length, size)}
          strOKButtonText={t.trashPage.emptyTrash(size)} strCancelButtonText={t.cancel}
          onOK={() => report(emptyTrash(), () => "")} />)}>
          <FaTrash /> {t.trashPage.emptyTrash(size)}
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
            onMenuButton={event => trashMenu(entry, event.target ?? undefined)}
            onOptionsActionDescription={t.hints.options}>
            {entry.restorable ? <FaTrashRestore style={{ opacity: .6 }} /> : null}
          </Field>;
        })}
      </Focusable>
    </>;
  } else {
    const folder: Folder = view;
    const all = listing && listing.place === folder.place && listing.path.join("/") === folder.path.join("/")
      ? listing.entries : [];
    const mode = modes?.[folder.place] ?? "details";
    const sort = sorts?.[folder.place] ?? "name";
    const entries = filterEntries(sortEntries(all, sort), filter);
    const targets = (entry: Entry) => selected.length && selected.includes(entry.name) ? selected : [entry.name];
    const toggle = (entry: Entry) => setSelected(current =>
      current.includes(entry.name) ? current.filter(item => item !== entry.name) : [...current, entry.name]);
    const take = (kind: Clip["kind"], names: string[]) => {
      setClip({ kind, place: folder.place, path: folder.path, names });
      setSelected([]);
      setMessage(t.clipboard[kind](describe(names)));
    };
    const paste = async () => {
      if (!clip) return;
      const result = await settle(startTransfer(clip.kind, clip.place, clip.path, clip.names, folder.place, folder.path));
      if (!mounted.current) return;
      if (isFailure(result)) { setMessage(errorText(result.error, result.name)); return; }
      setClip(null);
      setMessage("");
      setTransfer(result);
    };
    const edit = (name: string) => go({ editor: { ...folder, name }, back: folder });
    const viewImage = (entry: Entry) => {
      const images = entries.filter(isImage).map(item => item.name);
      go({ viewer: folder, names: images, index: Math.max(0, images.indexOf(entry.name)) });
    };
    const rename = (entry: Entry) => showModal(<PromptModal title={t.renameTitle} label={t.name} initial={entry.name}
      onSave={name => report(renameItem(folder.place, folder.path, entry.name, name), () => "")} />);
    const newFolder = () => showModal(<PromptModal title={t.newFolderTitle} label={t.name} initial={t.newFolderTitle}
      onSave={name => report(createFolder(folder.place, folder.path, name), () => "")} />);
    const newText = () => showModal(<PromptModal title={t.newTextFile} label={t.name} initial={t.defaultTextName}
      onSave={async name => {
        const result = await settle(createTextFile(folder.place, folder.path, name));
        if (isFailure(result)) setMessage(errorText(result.error, result.name)); else edit(result.name);
      }} />);
    const trashItems = (names: string[]) => showModal(<ConfirmModal strTitle={t.trashTitle(describe(names))}
      strDescription={t.trashBody} strOKButtonText={t.trashConfirm} strCancelButtonText={t.cancel}
      onOK={() => { setSelected([]); void report(moveToTrash(folder.place, folder.path, names), () => t.trashed(describe(names))); }} />);
    const open = (entry: Entry) => go({ place: folder.place, path: [...folder.path, entry.name] });
    const program = (entry: Entry, run: boolean) => confirmProgram({ ...folder, name: entry.name }, run,
      text => { if (mounted.current) setMessage(text); });
    const extract = async (entry: Entry) => {
      setMessage(t.extract.checking(entry.name));
      const result = await settle(startExtract(folder.place, folder.path, entry.name));
      if (!mounted.current) return;
      if (isFailure(result)) { setMessage(errorText(result.error, result.name || entry.name)); return; }
      setMessage("");
      setTransfer(result);
    };
    const showProperties = (names: string[]) => showModal(<ConfirmModal bAlertDialog strTitle={t.properties.title}
      strDescription={<PropertiesBody folder={folder} names={names} location={location} />}
      strOKButtonText={t.properties.close} />);
    const search = () => showModal(<PromptModal title={t.filter.title} label={t.filter.label} initial={filter}
      okText={t.filter.button} names={false} onSave={text => setFilter(text.trim())} />);
    const menu = (entry: Entry, target?: EventTarget) => {
      const names = targets(entry);
      const one = names.length === 1;
      showContextMenu(<Menu label={describe(names)}>
        {one && isArchive(entry) &&
          <MenuItem disabled={running} onSelected={() => void extract(entry)}>{t.extract.menu}</MenuItem>}
        {one && entry.kind === "folder" && <MenuItem onSelected={() => open(entry)}>{t.menu.open}</MenuItem>}
        {one && isImage(entry) && <MenuItem onSelected={() => viewImage(entry)}>{t.viewImage}</MenuItem>}
        {one && runnable(entry) && <MenuItem onSelected={() => program(entry, true)}>{t.program.open}</MenuItem>}
        {one && runnable(entry) && <MenuItem onSelected={() => program(entry, false)}>{t.program.add}</MenuItem>}
        {one && runnable(entry) && <MenuItem onSelected={() => void openProgramLog(entry.name,
          text => { if (mounted.current) setMessage(text); })}>{t.program.logMenu}</MenuItem>}
        {one && entry.kind === "file" && !isImage(entry) && !isProgram(entry) && !isArchive(entry) &&
          <MenuItem onSelected={() => edit(entry.name)}>{t.openEditor}</MenuItem>}
        <MenuItem onSelected={() => toggle(entry)}>
          {selected.includes(entry.name) ? t.menu.unselect : t.menu.select}
        </MenuItem>
        <MenuItem disabled={running} onSelected={() => take("copy", names)}>{t.menu.copy}</MenuItem>
        <MenuItem disabled={running} onSelected={() => take("move", names)}>{t.menu.move}</MenuItem>
        {one && <MenuItem onSelected={() => rename(entry)}>{t.menu.rename}</MenuItem>}
        <MenuItem onSelected={() => showProperties(names)}>{t.properties.menu}</MenuItem>
        <MenuItem tone="destructive" onSelected={() => trashItems(names)}>{t.menu.trash}</MenuItem>
      </Menu>, target ?? window);
    };
    const activate = (entry: Entry, target?: EventTarget) => {
      if (entry.kind === "folder") open(entry);
      else if (isImage(entry)) viewImage(entry);
      else if (runnable(entry)) program(entry, true);
      else if (isProgram(entry)) setMessage(t.program.disabled);
      else if (isText(entry)) edit(entry.name);
      else menu(entry, target);
    };
    const chooseView = (target?: EventTarget) => showContextMenu(<Menu label={t.views.label}>
      {VIEW_MODES.map(item => <MenuItem key={item} selected={item === mode} onSelected={async () => {
        setModes(current => current && { ...current, [folder.place]: item });
        const saved = await settle(setView(folder.place, item));
        if (mounted.current && !isFailure(saved)) setModes(saved.views);
      }}>{item === mode ? "✓ " : ""}{t.views[item]}</MenuItem>)}
    </Menu>, target ?? window);
    const chooseSort = (target?: EventTarget) => showContextMenu(<Menu label={t.sort.label}>
      {SORTS.map(item => <MenuItem key={item} selected={item === sort} onSelected={async () => {
        setSorts(current => current && { ...current, [folder.place]: item });
        const saved = await settle(setSort(folder.place, item));
        if (mounted.current && !isFailure(saved)) setSorts(saved.sorts);
      }}>{item === sort ? "✓ " : ""}{t.sort[item]}</MenuItem>)}
    </Menu>, target ?? window);
    if (folder.path.length) back = () => go({ place: folder.place, path: folder.path.slice(0, -1) });
    const location = [t.places[folder.place], ...folder.path].join(" / ");

    body = <>
      <div style={{ display: "flex", justifyContent: "space-between", margin: "10px 0 4px", gap: 12 }}>
        <div style={{ fontSize: 18, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{location}</div>
        {listing && <div style={{ opacity: .7, whiteSpace: "nowrap" }}>{t.free(formatBytes(listing.free))}</div>}
      </div>
      <Focusable style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "4px 0 8px" }}>
        {folder.path.length > 0 && <DialogButton style={smallButton} onClick={() => back?.()}>
          <FaArrowUp /> {t.up}</DialogButton>}
        <DialogButton style={smallButton} onClick={event => chooseView(event.currentTarget ?? undefined)}>
          <FaEye /> {t.views.label}: {t.views[mode]}</DialogButton>
        <DialogButton style={smallButton} onClick={event => chooseSort(event.currentTarget ?? undefined)}>
          <FaSortAmountDown /> {t.sort.label}: {t.sort[sort]}</DialogButton>
        <DialogButton style={smallButton} onClick={search}><FaSearch /> {t.filter.button}</DialogButton>
        <DialogButton style={smallButton} onClick={newFolder}><FaFolderPlus /> {t.newFolder}</DialogButton>
        <DialogButton style={smallButton} onClick={newText}><FaFileMedical /> {t.newTextFile}</DialogButton>
      </Focusable>
      {/* Always the same height: buttons or messages appearing here must not move the files
          under the focus ring. */}
      <Focusable style={{ display: "flex", gap: 8, alignItems: "center", minHeight: 56, margin: "0 0 6px" }}>
        {transfer && running ? <div style={{ flex: 1 }}><TransferBar transfer={transfer} /></div> : <>
          {clip && <DialogButton style={smallButton} onClick={paste}>
            <FaPaste /> {t.pasteHere(clip.names.length)}</DialogButton>}
          {clip && <DialogButton style={smallButton} onClick={() => { setClip(null); setMessage(""); }}>
            <FaTimes /> {t.cancelPaste}</DialogButton>}
          {selected.length > 0 && <DialogButton style={smallButton} onClick={() => setSelected([])}>
            <FaCheckSquare /> {t.clearSelection(selected.length)}</DialogButton>}
          {filter && <DialogButton style={smallButton} onClick={() => setFilter("")}>
            <FaTimes /> {t.filter.clear}</DialogButton>}
          {(message || filter) && <div style={{ flex: 1, minWidth: 0, fontSize: 14, opacity: .85, overflow: "hidden",
            display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" }}>
            {message || t.filter.active(filter, entries.length, all.length)}</div>}
        </>}
      </Focusable>
      {!listing && !message && <div style={{ opacity: .7, padding: 12 }}>{t.loading}</div>}
      {listing && !all.length && <div style={{ opacity: .7, padding: 12 }}>{t.empty}</div>}
      <EntryView mode={mode} folder={folder} entries={entries} selected={selected}
        onActivate={activate} onOptions={menu} onToggle={toggle} />
      {listing?.truncated && <div style={{ opacity: .7, padding: 12 }}>{t.truncated}</div>}
    </>;
  }

  const current: Tab | null = isFolderView(view) ? view.place : "trash" in view ? "trash" : "shots" in view ? "shots" : null;
  const tabs = "editor" in view || "viewer" in view ? null
    : <Focusable ref={tabBar} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
      {PLACES.map(key => {
        const Icon = PLACE_ICONS[key];
        return <DialogButton key={key} style={{ ...smallButton, opacity: current === key ? 1 : .75,
          borderBottom: current === key ? "2px solid #1a9fff" : "2px solid transparent" }}
          onClick={() => go({ place: key, path: [] })}><Icon /> {t.places[key]}</DialogButton>;
      })}
      <DialogButton style={{ ...smallButton, opacity: current === "shots" ? 1 : .75,
        borderBottom: current === "shots" ? "2px solid #1a9fff" : "2px solid transparent" }}
        onClick={() => go({ shots: true })}><FaCamera /> {t.shots.tab}</DialogButton>
      <DialogButton style={{ ...smallButton, opacity: current === "trash" ? 1 : .75,
        borderBottom: current === "trash" ? "2px solid #1a9fff" : "2px solid transparent" }}
        onClick={() => go({ trash: true })}><FaTrash /> {t.trash}</DialogButton>
    </Focusable>;

  // B goes up a folder; at the top of a place or in the Trash it asks before leaving FileTree.
  // The editor and the viewer handle B themselves.
  const leave = () => showModal(<ConfirmModal strTitle={t.exitTitle} strDescription={t.exitBody}
    strOKButtonText={t.exit} strCancelButtonText={t.cancel} onOK={() => Navigation.NavigateBack()} />);
  const cancel = tabs ? back ?? leave : undefined;
  const switchTab = (event: GamepadEvent) => {
    const step = event.detail.button === BUMPER_LEFT ? -1 : event.detail.button === BUMPER_RIGHT ? 1 : 0;
    if (!step || !current) return;
    const next = TABS[(TABS.indexOf(current) + step + TABS.length) % TABS.length];
    go(next === "trash" ? { trash: true } : next === "shots" ? { shots: true } : { place: next, path: [] });
    (tabBar.current?.children[TABS.indexOf(next)] as HTMLElement | undefined)?.focus();
  };
  return <div style={{ marginTop: 40, height: "calc(100% - 40px)", overflowY: "auto", padding: "8px 24px 40px",
    boxSizing: "border-box" }}>
    <style>{FOCUS_CSS}</style>
    <Focusable onCancelButton={cancel && (event => { event.stopPropagation(); cancel(); })}
      onCancelActionDescription={cancel ? (back ? t.up : t.exit) : undefined}
      onButtonDown={tabs ? switchTab : undefined}>
      {tabs}
      {body}
    </Focusable>
  </div>;
}

function Panel() {
  const t = strings();
  const [places, setPlaces] = useState<Places | null>(null);
  const [transfer, setTransfer] = useState<Transfer | null>(null);
  useEffect(() => {
    let alive = true;
    const refresh = async () => {
      const [info, job] = await Promise.all([settle(getPlaces()), settle(getTransfer())]);
      if (!alive) return;
      setPlaces(isFailure(info) ? null : info);
      setTransfer(job && !isFailure(job) && job.state === "running" ? job : null);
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
      <ButtonItem layout="below" onClick={() => openView({ shots: true })}>
        <span style={{ display: "flex", alignItems: "center", gap: 10 }}><FaCamera /> {t.shots.tab}</span>
      </ButtonItem>
    </PanelSectionRow>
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
    // An extraction is named after its archive; the error text names the entry that failed.
    const what = kind === "extract" ? single || errorName : errorName || single;
    toaster.toast({ title: t.transfer.failed[kind](what || t.item(items)), body: errorText(error, errorName) });
  }
}

export default definePlugin(() => {
  void loadSteamLanguage();
  routerHook.addRoute(ROUTE, FileTreePage, { exact: true });
  const listener = addEventListener<[TransferKind, string, number, number, string, string, string, string]>(
    "transfer_finished", transferToast);
  const stopWatching = watchPrograms();
  return {
    name: "FileTree",
    titleView: <div className={staticClasses.Title}>FileTree</div>,
    content: <Panel />,
    icon: <FaFolderOpen />,
    onDismount() {
      stopWatching();
      removeEventListener("transfer_finished", listener);
      routerHook.removeRoute(ROUTE);
    },
  };
});
