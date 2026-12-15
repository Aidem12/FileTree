import { ConfirmModal, Navigation, Router, showModal } from "@decky/ui";
import { useEffect, useRef } from "react";
import {
  FileRef, Program, ProgramLog, finishedProgram, forgetShortcut, getSettings, isFailure, prepareProgram, programLog,
  rememberCompatTool, rememberShortcut, settle,
} from "./api";
import { errorText, strings } from "./i18n";

/**
 * Opening AppImages is switched off: since the October 2026 Steam client they do not start from Gaming Mode
 * (they run in Steam's container: no FUSE, seccomp). The code stays; the backend refuses too
 * (PROGRAMS_ENABLED in main.py). Temporary shortcuts left by earlier versions are still cleaned up.
 */
export const PROGRAMS_ENABLED = false;

// Steam's own client API (not part of @decky/ui): only the calls FileTree needs.
type SteamApps = {
  AddShortcut(name: string, exe: string, startDir: string, launchOptions: string): Promise<number>;
  SetShortcutName(appId: number, name: string): void;
  SetShortcutExe(appId: number, exe: string): void;
  SetShortcutStartDir(appId: number, dir: string): void;
  SpecifyCompatTool?(appId: number, tool: string): void;
  GetAvailableCompatTools?(appId: number): Promise<{ strToolName: string; strDisplayName: string }[]>;
  RemoveShortcut?(appId: number): void;
  RunGame(gameId: string, unknown: string, launchSource: number, unknown2: number): void;
};
type SteamWindow = {
  SteamClient?: { Apps?: SteamApps };
  appStore?: { GetAppOverviewByAppID(appId: number): { m_gameid?: string } | null };
};

const steamWindow = () => window as unknown as SteamWindow;
const wait = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

// A shortcut the user deleted from Steam is created again.
function exists(appId: number): boolean {
  const store = steamWindow().appStore;
  return store ? store.GetAppOverviewByAppID(appId) != null : true;
}

function gameId(appId: number): string {
  const known = steamWindow().appStore?.GetAppOverviewByAppID(appId)?.m_gameid;
  // Non-Steam shortcuts: app id in the high 32 bits, type "shortcut" (0x02000000) in the low bits.
  return known || ((BigInt(appId) << BigInt(32)) | BigInt(0x02000000)).toString();
}

/**
 * AppImages are Linux programs: never through Proton. Since the October 2026 Steam client, the default
 * runs non-Steam Linux programs in a container where FUSE (and some system calls) are not available;
 * "Legacy Steam Runtime" runs them on SteamOS itself, as before. The choice goes to the program's log.
 */
async function chooseCompatTool(apps: SteamApps, appId: number, key: string) {
  let tools: { strToolName: string; strDisplayName: string }[] = [];
  try {
    tools = (await apps.GetAvailableCompatTools?.(appId)) ?? [];
  } catch {
    tools = [];
  }
  const legacy = tools.find(tool => /legacy/i.test(tool.strToolName) || /legacy/i.test(tool.strDisplayName));
  const chosen = legacy?.strToolName ?? "";
  try {
    apps.SpecifyCompatTool?.(appId, chosen);
  } catch {
    // Steam keeps its own choice; the launcher still tries the other ways.
  }
  await settle(rememberCompatTool(key, chosen, tools.map(tool => tool.strToolName)));
}

/** Adds the program to Steam (one shortcut per program, reused by new versions) and maybe runs it. */
async function openInSteam(program: Program, run: boolean): Promise<string | null> {
  const apps = steamWindow().SteamClient?.Apps;
  if (!apps) return "steam";
  // Names cannot contain quotes (see clean_name), but the place folders come from user-dirs.
  if (program.path.includes("\"") || program.launcher.includes("\"")) return "not_program";
  // Steam opens FileTree's launcher, which runs the AppImage and keeps what it printed.
  const exe = `"${program.launcher}"`;
  const folder = `"${program.folder}"`;
  try {
    let appId = program.shortcut && exists(program.shortcut) ? program.shortcut : 0;
    const created = !appId;
    if (created) {
      appId = await apps.AddShortcut(program.title, exe, folder, "");
      if (!appId) return "steam";
      // Opened: only while it runs. Added: stays in the library.
      await settle(rememberShortcut(program.key, appId, !run));
    } else if (!run && !program.kept) {
      await settle(rememberShortcut(program.key, appId, true));
    }
    // Also points an older shortcut of the same program at this version.
    apps.SetShortcutName(appId, program.title);
    apps.SetShortcutExe(appId, exe);
    apps.SetShortcutStartDir(appId, folder);
    await chooseCompatTool(apps, appId, program.key);
    if (run) {
      // Gives Steam time to store the new shortcut (or its new launcher) before running it.
      await wait(created ? 600 : 300);
      apps.RunGame(gameId(appId), "", -1, 100);
    }
    return null;
  } catch {
    return "steam";
  }
}

// A program that ends this fast without an error probably never showed a window.
const QUICK_SECONDS = 30;

function LogBody({ log }: { log: ProgramLog }) {
  const t = strings().program;
  const box = useRef<HTMLPreElement>(null);
  // The last lines usually say why it closed.
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight; }, []);
  const summary = log.code === null ? t.logOpen
    : log.code === 0 ? t.logDone(log.seconds ?? 0) : t.logFailed(log.code, log.seconds ?? 0);
  return <div style={{ fontSize: 14 }}>
    <div style={{ marginBottom: 8 }}>{summary}</div>
    {log.admin && <div style={{ marginBottom: 8, color: "#ffc875" }}>{t.logAdmin}</div>}
    {log.started && <div style={{ opacity: .7, marginBottom: 4 }}>{t.logStarted(log.started)}</div>}
    {log.lines.length === 0 ? <div style={{ opacity: .7 }}>{t.logEmpty}</div> : <>
      <div style={{ opacity: .7, marginBottom: 4 }}>{log.cut ? t.logLast : t.logAll}</div>
      <pre ref={box} style={{ margin: 0, padding: 8, maxHeight: "40vh", overflowY: "auto", fontSize: 11,
        lineHeight: 1.35, whiteSpace: "pre-wrap", wordBreak: "break-all", background: "rgba(0,0,0,.35)",
        borderRadius: 4 }}>{log.lines.join("\n")}</pre>
    </>}
  </div>;
}

export function showProgramLog(title: string, log: ProgramLog) {
  const t = strings();
  showModal(<ConfirmModal bAlertDialog strTitle={t.program.logTitle(title)} strOKButtonText={t.program.logClose}
    strDescription={<LogBody log={log} />} />);
}

/** The "What it showed" menu entry of an AppImage. */
export async function openProgramLog(name: string, report: (message: string) => void) {
  const log = await settle(programLog(name));
  if (isFailure(log)) report(errorText(log.error, log.name || name));
  else showProgramLog(name, log);
}

type Lifetime = { unAppID: number; bRunning: boolean };
type GameSessions = {
  RegisterForAppLifetimeNotifications?(callback: (event: Lifetime) => void): { unregister?(): void } | undefined;
};

const running = (appId: number) => {
  try {
    return Router.RunningApps?.some(app => Number(app.appid) === appId) ?? false;
  } catch {
    return false;
  }
};

/** Removes a shortcut that was only for one run, leaving its library page first if it is open. */
async function removeTemporary(appId: number) {
  const apps = steamWindow().SteamClient?.Apps;
  if (!apps?.RemoveShortcut || running(appId)) return;
  try {
    const path = Router.WindowStore?.GamepadUIMainWindowInstance?.BrowserWindow?.location?.pathname ?? "";
    if (path.includes(`/library/app/${appId}`)) {
      Navigation.NavigateBack();
      await wait(300);
    }
    if (exists(appId)) apps.RemoveShortcut(appId);
  } catch {
    return;  // Kept as temporary: tried again when FileTree loads.
  }
  await settle(forgetShortcut(appId));
}

/** Temporary shortcuts left by a restart of Steam or of FileTree while a program was open. */
async function removeLeftovers() {
  const settings = await settle(getSettings());
  if (!settings || isFailure(settings)) return;
  for (const appId of Object.values(settings.temporary ?? {})) {
    if (typeof appId === "number") await removeTemporary(appId);
  }
}

/** When an AppImage FileTree opened closes: says what it printed if it closed by itself quickly or
 * with an error, and removes its shortcut from Steam unless it was added to the library on purpose. */
export function watchPrograms(): () => void {
  const sessions = (window as unknown as { SteamClient?: { GameSessions?: GameSessions } }).SteamClient?.GameSessions;
  let handle: { unregister?(): void } | undefined;
  try {
    handle = sessions?.RegisterForAppLifetimeNotifications?.(event => {
      if (event.bRunning || !event.unAppID) return;
      void (async () => {
        await wait(500);  // The launcher writes its last line as it ends.
        const done = await settle(finishedProgram(event.unAppID));
        if (!done || isFailure(done) || "none" in done) return;
        const title = steamName(event.unAppID) || done.key;
        if (done.temporary) await removeTemporary(event.unAppID);
        const log = done.log;
        if (!log || log.code === null || (log.code === 0 && (log.seconds ?? 0) >= QUICK_SECONDS)) return;
        showProgramLog(title, log);
      })();
    });
  } catch {
    handle = undefined;
  }
  void wait(5000).then(removeLeftovers).catch(() => undefined);
  return () => { try { handle?.unregister?.(); } catch { /* Steam is closing */ } };
}

function steamName(appId: number): string {
  const overview = (steamWindow().appStore?.GetAppOverviewByAppID(appId) ?? null) as { display_name?: string } | null;
  return overview?.display_name || "";
}

function Warning({ run }: { run: boolean }) {
  const t = strings().program;
  const section = (title: string, items: string[]) => <div style={{ marginBottom: 10 }}>
    <div style={{ fontWeight: "bold", marginBottom: 4 }}>{title}</div>
    {items.map(item => <div key={item} style={{ display: "flex", gap: 8 }}><span>•</span><span>{item}</span></div>)}
  </div>;
  return <div style={{ fontSize: 14 }}>
    {section(t.canTitle, t.can)}
    {section(t.cannotTitle, t.cannot)}
    {section(t.whenTitle, [run ? t.whenOpen : t.whenAdd, t.versions])}
    <div style={{ color: "#ffc875" }}>{t.advice}</div>
  </div>;
}

/** Asks with the warning every time, then opens the AppImage (or only adds it to Steam). */
export function confirmProgram(file: FileRef, run: boolean, report: (message: string) => void) {
  const t = strings();
  showModal(<ConfirmModal strTitle={run ? t.program.openTitle(file.name) : t.program.addTitle(file.name)}
    strDescription={<Warning run={run} />} strOKButtonText={run ? t.program.open : t.program.add}
    strCancelButtonText={t.cancel}
    onOK={async () => {
      const program = await settle(prepareProgram(file.place, file.path, file.name));
      if (isFailure(program)) { report(errorText(program.error, program.name || file.name)); return; }
      const error = await openInSteam(program, run);
      report(error ? errorText(error, file.name) : run ? t.program.opening(program.title) : t.program.added(program.title));
    }} />);
}
