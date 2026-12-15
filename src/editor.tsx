import { toaster } from "@decky/api";
import { ConfirmModal, DialogButton, Focusable, Menu, MenuItem, TextField, showContextMenu, showModal } from "@decky/ui";
import { KeyboardEvent, useCallback, useEffect, useRef, useState } from "react";
import { FaChevronLeft, FaChevronRight, FaPlus, FaSave, FaSearch, FaTimes, FaUndo } from "react-icons/fa";
import { FileRef, TextFormat, isFailure, readText, settle, writeText } from "./api";
import { errorText, strings } from "./i18n";
import { Notice, PromptModal } from "./modals";

const PAGE = 100;
const UNDO_LIMIT = 100;

type Draft = { lines: string[]; format: TextFormat; version: string | null; undo: string[][] };
// Unsaved work survives leaving the page (B, opening the menu…) until the file is saved or discarded.
const drafts = new Map<string, Draft>();
const keyOf = (file: FileRef) => `${file.place}/${file.path.join("/")}/${file.name}`;

type Editing = { index: number; caret: number };

const button = { width: "auto", minWidth: 0, padding: "0 14px", display: "flex", alignItems: "center", gap: 8 };

export function Editor({ file, onClose }: { file: FileRef; onClose: () => void }) {
  const t = strings();
  const key = keyOf(file);
  const [lines, setLines] = useState<string[] | null>(null);
  const [format, setFormat] = useState<TextFormat | null>(null);
  const [version, setVersion] = useState<string | null>(null);
  const [undo, setUndo] = useState<string[][]>([]);
  const [dirty, setDirty] = useState(false);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [page, setPage] = useState(0);
  const [found, setFound] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const state = useRef({ lines, format, version, undo, dirty });
  state.current = { lines, format, version, undo, dirty };

  const load = useCallback(async (useDraft: boolean) => {
    const draft = useDraft ? drafts.get(key) : undefined;
    if (draft) {
      setLines(draft.lines); setFormat(draft.format); setVersion(draft.version); setUndo(draft.undo);
      setDirty(true); setMessage(t.editor.draftRestored);
      return;
    }
    const result = await settle(readText(file.place, file.path, file.name));
    if (isFailure(result)) {
      setFailed(true);
      setMessage(errorText(result.error, result.name || file.name));
      return;
    }
    const { lines: content, version: current, size: _size, ...rest } = result;
    setLines(content); setFormat(rest); setVersion(current); setUndo([]); setDirty(false);
    drafts.delete(key);
  }, [key]);

  useEffect(() => { void load(true); }, [load]);
  // Keep the draft when the page closes with unsaved changes.
  useEffect(() => () => {
    const { lines: current, format: kind, version: base, undo: history, dirty: changed } = state.current;
    if (changed && current && kind) drafts.set(key, { lines: current, format: kind, version: base, undo: history });
  }, [key]);

  // After Enter or Backspace the caret goes where the text was split or joined.
  useEffect(() => {
    if (!editing) return;
    const input = document.activeElement as HTMLInputElement | null;
    if (input && typeof input.setSelectionRange === "function") input.setSelectionRange(editing.caret, editing.caret);
  }, [editing]);

  if (!lines || !format) {
    return <div>
      <Header file={file} dirty={false} format={null} count={0} />
      {message ? <Notice text={message} /> : <div style={{ opacity: .7, padding: 12 }}>…</div>}
      {failed && <Focusable style={{ display: "flex", gap: 8 }}>
        <DialogButton style={button} onClick={onClose}><FaTimes /> {t.editor.close}</DialogButton>
      </Focusable>}
    </div>;
  }

  const change = (next: string[], snapshot = true) => {
    if (snapshot) setUndo(history => [...history.slice(-(UNDO_LIMIT - 1)), lines]);
    setLines(next);
    setDirty(true);
  };
  const show = (index: number) => setPage(Math.floor(index / PAGE));

  const save = async (base: string | null = version): Promise<boolean> => {
    // Always the newest text, also when called from a dialog opened before the last change.
    const text = state.current.lines ?? lines;
    const kind = state.current.format ?? format;
    const result = await settle(writeText(file.place, file.path, file.name, text, kind, base));
    if (isFailure(result)) {
      toaster.toast({ title: t.editor.saveFailed(file.name), body: errorText(result.error, result.name || file.name) });
      if (result.error === "changed") {
        showModal(<ConfirmModal strTitle={t.editor.changedTitle} strDescription={t.editor.changedBody}
          strOKButtonText={t.editor.overwrite} strMiddleButtonText={t.editor.reload} strCancelButtonText={t.cancel}
          onOK={() => void save(null)} onMiddleButton={() => { drafts.delete(key); void load(false); }} />);
      } else {
        setMessage(errorText(result.error, result.name || file.name));
      }
      return false;
    }
    setVersion(result.version);
    setDirty(false);
    state.current.dirty = false;   // closing right after saving must not keep a draft
    drafts.delete(key);
    setMessage(t.editor.saved);
    toaster.toast({ title: t.editor.saved, body: file.name });
    return true;
  };

  const close = () => {
    if (!dirty) { onClose(); return; }
    showModal(<ConfirmModal strTitle={t.editor.unsavedTitle} strDescription={t.editor.unsavedBody}
      strOKButtonText={t.editor.saveAndClose} strMiddleButtonText={t.editor.discard} strCancelButtonText={t.cancel}
      onOK={async () => { if (await save()) onClose(); }}
      onMiddleButton={() => { drafts.delete(key); setDirty(false); state.current.dirty = false; onClose(); }} />);
  };

  const startEdit = (index: number) => {
    setUndo(history => [...history.slice(-(UNDO_LIMIT - 1)), lines]);
    setEditing({ index, caret: lines[index].length });
  };
  const keyDown = (index: number, event: KeyboardEvent<HTMLInputElement>) => {
    const input = event.currentTarget;
    const start = input.selectionStart ?? input.value.length;
    const end = input.selectionEnd ?? start;
    if (event.key === "Enter") {
      // Split the line at the caret and keep writing on the new one.
      event.preventDefault();
      const next = [...lines];
      next.splice(index, 1, input.value.slice(0, start), input.value.slice(end));
      change(next, false);
      setEditing({ index: index + 1, caret: 0 });
      show(index + 1);
    } else if (event.key === "Backspace" && start === 0 && end === 0 && index > 0) {
      // Join with the line above.
      event.preventDefault();
      const next = [...lines];
      const caret = next[index - 1].length;
      next.splice(index - 1, 2, next[index - 1] + input.value);
      change(next, false);
      setEditing({ index: index - 1, caret });
      show(index - 1);
    } else if (event.key === "Escape") {
      setEditing(null);
    }
  };
  const lineMenu = (index: number, target?: EventTarget) => showContextMenu(
    <Menu label={t.editor.line(index + 1)}>
      <MenuItem onSelected={() => { const n = [...lines]; n.splice(index, 0, ""); change(n); setEditing({ index, caret: 0 }); }}>
        {t.editor.insertAbove}</MenuItem>
      <MenuItem onSelected={() => { const n = [...lines]; n.splice(index + 1, 0, ""); change(n); setEditing({ index: index + 1, caret: 0 }); show(index + 1); }}>
        {t.editor.insertBelow}</MenuItem>
      <MenuItem onSelected={() => { const n = [...lines]; n.splice(index + 1, 0, lines[index]); change(n); }}>
        {t.editor.duplicate}</MenuItem>
      <MenuItem tone="destructive" onSelected={() => {
        const n = [...lines]; n.splice(index, 1); change(n.length ? n : [""]);
      }}>{t.editor.deleteLine}</MenuItem>
    </Menu>, target ?? window);
  const find = () => showModal(<PromptModal title={t.editor.findTitle} label={t.editor.findLabel} initial=""
    okText={t.editor.find} names={false} onSave={query => {
      const needle = query.toLowerCase();
      const from = (found ?? page * PAGE - 1) + 1;
      for (let step = 0; step < lines.length; step += 1) {
        const index = (from + step) % lines.length;
        if (lines[index].toLowerCase().includes(needle)) {
          setFound(index); show(index); setMessage(t.editor.found(index + 1));
          return;
        }
      }
      setFound(null); setMessage(t.editor.notFound(query));
    }} />);
  const addLine = () => {
    change([...lines, ""]);
    setEditing({ index: lines.length, caret: 0 });
    show(lines.length);
  };

  const pages = Math.max(1, Math.ceil(lines.length / PAGE));
  const first = page * PAGE;
  const visible = lines.slice(first, first + PAGE);

  return <Focusable onCancelButton={event => { event.stopPropagation(); close(); }}
    onCancelActionDescription={t.editor.close}>
    <Header file={file} dirty={dirty} format={format} count={lines.length} />
    <Focusable style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "6px 0" }}>
      <DialogButton style={button} disabled={!dirty} onClick={() => void save()}><FaSave /> {t.editor.save}</DialogButton>
      <DialogButton style={button} disabled={!undo.length} onClick={() => {
        setLines(undo[undo.length - 1]); setUndo(undo.slice(0, -1)); setDirty(true); setEditing(null);
      }}><FaUndo /> {t.editor.undo}</DialogButton>
      <DialogButton style={button} onClick={find}><FaSearch /> {t.editor.find}</DialogButton>
      <DialogButton style={button} onClick={addLine}><FaPlus /> {t.editor.addLine}</DialogButton>
      <DialogButton style={button} onClick={close}><FaTimes /> {t.editor.close}</DialogButton>
    </Focusable>
    <div style={{ fontSize: 12, opacity: .65, margin: "2px 0 6px" }}>{t.editor.hint}</div>
    {message && <Notice text={message} />}
    <Focusable style={{ display: "flex", flexDirection: "column", fontFamily: "monospace", fontSize: 14 }}>
      {visible.map((text, offset) => {
        const index = first + offset;
        const number = <div style={{ width: 52, flexShrink: 0, textAlign: "right", opacity: .45, paddingRight: 10 }}>
          {index + 1}</div>;
        if (editing?.index === index) {
          return <div key={`edit-${index}`} style={{ display: "flex", alignItems: "center" }}>
            {number}
            <div style={{ flex: 1 }}>
              <TextField value={text} focusOnMount
                onChange={event => { const n = [...lines]; n[index] = event.target.value; change(n, false); }}
                onKeyDown={event => keyDown(index, event)}
                onBlur={() => setEditing(current => current?.index === index ? null : current)} />
            </div>
          </div>;
        }
        return <Focusable key={index} className="ft-item" focusClassName="ft-focus"
          style={{ display: "flex", padding: "3px 0", background: found === index ? "rgba(255, 200, 117, 0.2)" : undefined }}
          onActivate={() => startEdit(index)}
          onOptionsButton={event => lineMenu(index, event.target ?? undefined)}
          onMenuButton={event => lineMenu(index, event.target ?? undefined)}
          onOptionsActionDescription={t.hints.options}>
          {number}
          <div style={{ flex: 1, whiteSpace: "pre", overflow: "hidden", textOverflow: "ellipsis" }}>{text || " "}</div>
        </Focusable>;
      })}
    </Focusable>
    {pages > 1 && <Focusable style={{ display: "flex", gap: 8, alignItems: "center", margin: "10px 0" }}>
      <DialogButton style={button} disabled={page === 0} onClick={() => setPage(page - 1)}>
        <FaChevronLeft /> {t.editor.previous}</DialogButton>
      <div style={{ opacity: .75 }}>{t.editor.lines(first + 1, Math.min(lines.length, first + PAGE), lines.length)}</div>
      <DialogButton style={button} disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>
        {t.editor.next} <FaChevronRight /></DialogButton>
    </Focusable>}
  </Focusable>;
}

function Header({ file, dirty, format, count }: { file: FileRef; dirty: boolean; format: TextFormat | null; count: number }) {
  const t = strings();
  const details = format
    ? `${format.encoding.toUpperCase()}${format.bom ? " BOM" : ""} · ${format.newline.toUpperCase()} · ${t.editor.lineCount(count)}`
    : "";
  return <div style={{ display: "flex", justifyContent: "space-between", gap: 12, margin: "10px 0 2px" }}>
    <div style={{ fontSize: 18, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
      {file.name}{dirty && <span style={{ color: "#ffc875" }}> · {t.editor.modified}</span>}
    </div>
    {format && <div style={{ opacity: .6, whiteSpace: "nowrap", fontSize: 13 }}>{details}</div>}
  </div>;
}
