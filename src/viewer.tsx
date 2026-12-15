import { ConfirmModal, DialogButton, Focusable, showModal } from "@decky/ui";
import { ReactNode, useEffect, useRef, useState } from "react";
import { FaChevronLeft, FaChevronRight, FaTimes, FaTrash } from "react-icons/fa";
import { Failure, isFailure, settle } from "./api";
import { errorText, strings } from "./i18n";
import { Notice } from "./modals";

const BUMPER_LEFT = 5;   // GamepadButton.BUMPER_LEFT
const BUMPER_RIGHT = 6;  // GamepadButton.BUMPER_RIGHT
const KEEP = 6;          // images kept in memory around the current one

const button = { width: "auto", minWidth: 0, padding: "0 14px", display: "flex", alignItems: "center", gap: 8 };

export type ViewerAction = { label: string; icon: ReactNode; run: (name: string) => Promise<string> };

/**
 * Full-screen pictures. `load` reads one picture; `onTrash` (folders only) moves it to the Trash;
 * `actions` add buttons (such as copying a Steam screenshot to Pictures).
 */
export function Viewer({ names: initialNames, start, onClose, load, label = name => name, onTrash, actions = [] }: {
  names: string[]; start: number; onClose: () => void;
  load: (name: string) => Promise<{ url: string } | Failure>;
  label?: (name: string) => string;
  onTrash?: (name: string) => Promise<unknown>;
  actions?: ViewerAction[];
}) {
  const t = strings();
  const [names, setNames] = useState(initialNames);
  const [index, setIndex] = useState(Math.min(start, initialNames.length - 1));
  const [url, setUrl] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const cache = useRef(new Map<string, string>());
  const name = names[index];

  const fetchImage = async (target: string) => {
    const known = cache.current.get(target);
    if (known) return known;
    const result = await settle(load(target));
    if (isFailure(result)) throw result;
    cache.current.set(target, result.url);
    while (cache.current.size > KEEP) cache.current.delete(cache.current.keys().next().value as string);
    return result.url;
  };

  useEffect(() => {
    if (!name) return;
    let cancelled = false;
    setMessage("");
    setUrl(cache.current.get(name) ?? null);
    fetchImage(name).then(value => {
      if (cancelled) return;
      setUrl(value);
      // Load the next one meanwhile, so moving forward is instant.
      const next = names[index + 1];
      if (next) void fetchImage(next).catch(() => undefined);
    }).catch((failure: { error?: string; name?: string }) => {
      if (!cancelled) { setUrl(null); setMessage(errorText(failure.error ?? "io", failure.name || label(name))); }
    });
    return () => { cancelled = true; };
  }, [name]);

  const go = (step: number) => setIndex(current => Math.min(names.length - 1, Math.max(0, current + step)));
  const trash = () => onTrash && showModal(<ConfirmModal strTitle={t.trashTitle(label(name))}
    strDescription={t.trashBody} strOKButtonText={t.trashConfirm} strCancelButtonText={t.cancel} onOK={async () => {
      const result = await settle(onTrash(name));
      if (isFailure(result)) { setMessage(errorText(result.error, result.name)); return; }
      cache.current.delete(name);
      const rest = names.filter(item => item !== name);
      if (!rest.length) { onClose(); return; }
      setNames(rest);
      setIndex(current => Math.min(current, rest.length - 1));
    }} />);

  if (!name) return null;
  return <Focusable onCancelButton={event => { event.stopPropagation(); onClose(); }} onCancelActionDescription={t.viewer.close}
    onButtonDown={event => {
      if (event.detail.button === BUMPER_LEFT) go(-1);
      if (event.detail.button === BUMPER_RIGHT) go(1);
    }}>
    <div style={{ display: "flex", justifyContent: "space-between", gap: 12, margin: "8px 0 4px" }}>
      <div style={{ fontSize: 18, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label(name)}</div>
      <div style={{ opacity: .7, whiteSpace: "nowrap" }}>{t.viewer.position(index + 1, names.length)}</div>
    </div>
    <Focusable style={{ display: "flex", gap: 8, alignItems: "center", margin: "4px 0 8px" }}>
      <DialogButton style={button} disabled={index === 0} onClick={() => go(-1)}>
        <FaChevronLeft /> {t.viewer.previous}</DialogButton>
      <DialogButton style={button} disabled={index >= names.length - 1} onClick={() => go(1)}>
        {t.viewer.next} <FaChevronRight /></DialogButton>
      {actions.map(action => <DialogButton key={action.label} style={button}
        onClick={async () => setMessage(await action.run(name))}>{action.icon} {action.label}</DialogButton>)}
      {onTrash && <DialogButton style={button} onClick={trash}><FaTrash /> {t.menu.trash}</DialogButton>}
      <DialogButton style={button} onClick={onClose}><FaTimes /> {t.viewer.close}</DialogButton>
      <div style={{ fontSize: 12, opacity: .6 }}>{t.viewer.hint}</div>
    </Focusable>
    {message && <Notice text={message} />}
    <div style={{ position: "relative", height: "calc(100vh - 190px)", display: "flex", alignItems: "center",
      justifyContent: "center", background: "#000", borderRadius: 6 }}>
      {url && <img src={url} alt={label(name)} style={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain" }} />}
      {/* Touch: tap the left or right side to change image. */}
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: "30%" }} onClick={() => go(-1)} />
      <div style={{ position: "absolute", right: 0, top: 0, bottom: 0, width: "30%" }} onClick={() => go(1)} />
    </div>
  </Focusable>;
}
