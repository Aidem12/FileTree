import { DialogButton, Field, Focusable, Menu, MenuItem, showContextMenu } from "@decky/ui";
import { ReactNode, useEffect, useRef, useState } from "react";
import { FaCamera, FaCheckSquare, FaCopy, FaGamepad } from "react-icons/fa";
import {
  Shot, ShotGame, Transfer, copyScreenshots, isFailure, listScreenshotGames, listScreenshots, readScreenshot, settle,
} from "./api";
import { errorText, formatBytes, formatDate, strings } from "./i18n";

const MAINTAIN_X = 2;   // NavEntryPositionPreferences.MAINTAIN_X
const TILE = { width: 236, picture: 133 };
const button = { width: "auto", minWidth: 0, padding: "0 14px", display: "flex", alignItems: "center", gap: 8 };

type AppStore = { GetAppOverviewByAppID(appId: number): { display_name?: string } | null };

/** The game's name as Steam shows it, or null for an unknown app id. */
export function steamName(app: string): string | null {
  try {
    const store = (window as unknown as { appStore?: AppStore }).appStore;
    return store?.GetAppOverviewByAppID(Number(app))?.display_name || null;
  } catch {
    return null;
  }
}

export const gameTitle = (app: string) => steamName(app) ?? strings().shots.game(app);
export const shotName = (id: string) => id.split("/")[1] ?? id;

/** Copies screenshots (all of the game with ids = null) to Pictures/Steam Screenshots/<game>. */
export async function copyShots(app: string, ids: string[] | null): Promise<Transfer | string> {
  const t = strings();
  const result = await settle(copyScreenshots(app, ids, t.shots.baseFolder, steamName(app) ?? ""));
  return isFailure(result) ? errorText(result.error, result.name || gameTitle(app)) : result;
}

type Props = {
  app?: string;
  running: boolean;
  status: ReactNode;                     // progress bar while a copy runs
  message: string;
  report: (text: string) => void;
  onStarted: (transfer: Transfer, count: number) => void;
  openGame: (app: string) => void;
  view: (app: string, ids: string[], index: number) => void;
};

export function ShotsPage(props: Props) {
  return props.app ? <GameShots {...props} app={props.app} /> : <Games {...props} />;
}

function StatusRow({ children, status, message }: { children?: ReactNode; status: ReactNode; message: string }) {
  // Fixed height, like the folder page: nothing below moves under the focus ring.
  return <Focusable style={{ display: "flex", gap: 8, alignItems: "center", minHeight: 56, margin: "0 0 6px" }}>
    {status ? <div style={{ flex: 1 }}>{status}</div> : <>
      {children}
      {message && <div style={{ flex: 1, minWidth: 0, fontSize: 14, opacity: .85, overflow: "hidden",
        display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" }}>{message}</div>}
    </>}
  </Focusable>;
}

function Games({ running, status, message, report, onStarted, openGame }: Props) {
  const t = strings();
  const [games, setGames] = useState<ShotGame[] | null>(null);
  useEffect(() => {
    let alive = true;
    void settle(listScreenshotGames()).then(result => {
      if (!alive) return;
      if (isFailure(result)) report(errorText(result.error, result.name)); else setGames(result.games);
    });
    return () => { alive = false; };
  }, []);
  const copyAll = async (game: ShotGame) => {
    const result = await copyShots(game.app, null);
    if (typeof result === "string") report(result); else onStarted(result, result.items);
  };
  const menu = (game: ShotGame, target?: EventTarget) => showContextMenu(<Menu label={gameTitle(game.app)}>
    <MenuItem onSelected={() => openGame(game.app)}>{t.menu.open}</MenuItem>
    <MenuItem disabled={running} onSelected={() => void copyAll(game)}>{t.shots.copyAll}</MenuItem>
  </Menu>, target ?? window);

  return <>
    <Header title={t.shots.title} />
    <StatusRow status={status} message={message} />
    {games && !games.length && <div style={{ opacity: .7, padding: 12 }}>{t.shots.empty}</div>}
    {!games && <div style={{ opacity: .7, padding: 12 }}>{t.loading}</div>}
    <Focusable style={{ display: "flex", flexDirection: "column" }}>
      {(games ?? []).map(game => <Field key={game.app} label={gameTitle(game.app)} focusable highlightOnFocus
        icon={<FaGamepad />} description={t.shots.summary(game.count, formatBytes(game.size), formatDate(game.latest))}
        onActivate={() => openGame(game.app)}
        onOptionsButton={event => menu(game, event.target ?? undefined)}
        onMenuButton={event => menu(game, event.target ?? undefined)}
        onOptionsActionDescription={t.hints.options} />)}
    </Focusable>
  </>;
}

function Header({ title }: { title: string }) {
  const t = strings();
  return <div style={{ display: "flex", justifyContent: "space-between", gap: 12, margin: "10px 0 4px" }}>
    <div style={{ fontSize: 18, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{title}</div>
    <div style={{ opacity: .6, fontSize: 13, whiteSpace: "nowrap" }}>{t.shots.readOnly}</div>
  </div>;
}

function GameShots({ app, running, status, message, report, onStarted, view }: Props & { app: string }) {
  const t = strings();
  const [shots, setShots] = useState<Shot[] | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(1200);
  useEffect(() => {
    let alive = true;
    void settle(listScreenshots(app)).then(result => {
      if (!alive) return;
      if (isFailure(result)) report(errorText(result.error, result.name)); else setShots(result.shots);
    });
    return () => { alive = false; };
  }, [app]);
  useEffect(() => {
    const node = box.current;
    if (!node) return;
    setWidth(node.clientWidth || 1200);
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => setWidth(node.clientWidth || 1200));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  const ids = (shots ?? []).map(shot => shot.id);
  const copy = async (list: string[] | null) => {
    const result = await copyShots(app, list);
    if (typeof result === "string") { report(result); return; }
    setSelected([]);
    onStarted(result, result.items);
  };
  const toggle = (id: string) => setSelected(current =>
    current.includes(id) ? current.filter(item => item !== id) : [...current, id]);
  const menu = (shot: Shot, target?: EventTarget) => showContextMenu(<Menu label={shot.name}>
    <MenuItem onSelected={() => view(app, ids, ids.indexOf(shot.id))}>{t.viewImage}</MenuItem>
    <MenuItem disabled={running} onSelected={() => void copy([shot.id])}>{t.shots.copyOne}</MenuItem>
    <MenuItem onSelected={() => toggle(shot.id)}>
      {selected.includes(shot.id) ? t.menu.unselect : t.menu.select}</MenuItem>
  </Menu>, target ?? window);

  const gap = 10;
  const columns = Math.max(1, Math.floor((width + gap) / (TILE.width + gap)));
  const rows: Shot[][] = [];
  for (let index = 0; index < (shots ?? []).length; index += columns) rows.push(shots!.slice(index, index + columns));

  return <>
    <Header title={`${t.shots.tab} / ${gameTitle(app)}`} />
    <Focusable style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "4px 0 8px" }}>
      <DialogButton style={button} disabled={running || !ids.length} onClick={() => void copy(null)}>
        <FaCopy /> {t.shots.copyAll}</DialogButton>
    </Focusable>
    <StatusRow status={status} message={message}>
      {selected.length > 0 && <DialogButton style={button} disabled={running} onClick={() => void copy(selected)}>
        <FaCopy /> {t.shots.copySelected(selected.length)}</DialogButton>}
      {selected.length > 0 && <DialogButton style={button} onClick={() => setSelected([])}>
        <FaCheckSquare /> {t.clearSelection(selected.length)}</DialogButton>}
    </StatusRow>
    {shots && !shots.length && <div style={{ opacity: .7, padding: 12 }}>{t.shots.noShots}</div>}
    {!shots && <div style={{ opacity: .7, padding: 12 }}>{t.loading}</div>}
    <div ref={box}>
      <Focusable style={{ display: "flex", flexDirection: "column", gap }}>
        {rows.map(row => <Focusable key={row[0].id} flow-children="row" navEntryPreferPosition={MAINTAIN_X}
          style={{ display: "flex", gap }}>
          {row.map(shot => {
            const isSelected = selected.includes(shot.id);
            return <Focusable key={shot.id} className="ft-item" focusClassName="ft-focus"
              style={{ width: TILE.width, padding: 6, boxSizing: "border-box", position: "relative",
                background: isSelected ? "rgba(26, 159, 255, 0.18)" : undefined }}
              onActivate={() => view(app, ids, ids.indexOf(shot.id))}
              onOptionsButton={event => menu(shot, event.target ?? undefined)}
              onMenuButton={event => menu(shot, event.target ?? undefined)}
              onSecondaryButton={() => toggle(shot.id)}
              onOptionsActionDescription={t.hints.options}
              onSecondaryActionDescription={isSelected ? t.menu.unselect : t.hints.select}>
              <ShotThumb app={app} shot={shot} />
              <div style={{ marginTop: 4, fontSize: 12, textAlign: "center", opacity: .8 }}>
                {formatDate(shot.modified)}</div>
              {isSelected && <FaCheckSquare color="#1a9fff" style={{ position: "absolute", top: 8, right: 8 }} />}
            </Focusable>;
          })}
        </Focusable>)}
      </Focusable>
    </div>
  </>;
}

// Steam keeps a small copy of each screenshot; they are read one at a time, only near the screen.
const small = new Map<string, string>();
const queue: (() => Promise<void>)[] = [];
let working = false;

async function pump() {
  if (working) return;
  working = true;
  while (queue.length) {
    try { await queue.shift()!(); } catch { /* the camera icon stays */ }
  }
  working = false;
}

function ShotThumb({ app, shot }: { app: string; shot: Shot }) {
  const key = `${app}/${shot.id}:${shot.modified}`;
  const [url, setUrl] = useState<string | null>(small.get(key) ?? null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (small.has(key)) return;
    let cancelled = false;
    let queued = false;
    const start = () => {
      if (queued) return;
      queued = true;
      queue.push(async () => {
        if (cancelled) return;
        const result = await settle(readScreenshot(app, shot.id, true));
        if (isFailure(result)) return;
        small.set(key, result.url);
        if (small.size > 400) small.delete(small.keys().next().value as string);
        if (!cancelled) setUrl(result.url);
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
  return <div ref={box} style={{ height: TILE.picture, display: "flex", alignItems: "center", justifyContent: "center",
    background: "#0e141b", borderRadius: 4, overflow: "hidden" }}>
    {url ? <img src={url} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      : <FaCamera size={36} color="#c7d5e0" opacity={.5} />}
  </div>;
}
