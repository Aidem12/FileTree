import { ConfirmModal, showModal } from "@decky/ui";
import { FileRef, Program, isFailure, prepareProgram, rememberShortcut, settle } from "./api";
import { errorText, strings } from "./i18n";

// Steam's own client API (not part of @decky/ui): only the calls FileTree needs.
type SteamApps = {
  AddShortcut(name: string, exe: string, startDir: string, launchOptions: string): Promise<number>;
  SetShortcutName(appId: number, name: string): void;
  SetShortcutExe(appId: number, exe: string): void;
  SetShortcutStartDir(appId: number, dir: string): void;
  SpecifyCompatTool?(appId: number, tool: string): void;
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

/** Adds the program to Steam (one shortcut per program, reused by new versions) and maybe runs it. */
async function openInSteam(program: Program, run: boolean): Promise<string | null> {
  const apps = steamWindow().SteamClient?.Apps;
  if (!apps) return "steam";
  // Names cannot contain quotes (see clean_name), but the place folders come from user-dirs.
  if (program.path.includes("\"")) return "not_program";
  const exe = `"${program.path}"`;
  const folder = `"${program.folder}"`;
  try {
    let appId = program.shortcut && exists(program.shortcut) ? program.shortcut : 0;
    const created = !appId;
    if (created) {
      appId = await apps.AddShortcut(program.title, exe, folder, "");
      if (!appId) return "steam";
      await settle(rememberShortcut(program.key, appId));
    }
    // Also points an older shortcut of the same program at this version.
    apps.SetShortcutName(appId, program.title);
    apps.SetShortcutExe(appId, exe);
    apps.SetShortcutStartDir(appId, folder);
    // AppImages are Linux programs: never through Proton.
    if (created) apps.SpecifyCompatTool?.(appId, "");
    if (run) {
      if (created) await wait(600);
      apps.RunGame(gameId(appId), "", -1, 100);
    }
    return null;
  } catch {
    return "steam";
  }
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
