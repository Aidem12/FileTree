import { ConfirmModal, TextField } from "@decky/ui";
import { useState } from "react";
import { strings } from "./i18n";
import { validName } from "./names";

// One text box in a dialog: names (checked like the backend) or free text such as a search.
export function PromptModal({ closeModal, title, label, initial, okText, names = true, onSave }: {
  closeModal?: () => void; title: string; label: string; initial: string; okText?: string; names?: boolean;
  onSave: (value: string) => void;
}) {
  const t = strings();
  const [value, setValue] = useState(initial);
  const valid = names ? validName(value) : value.length > 0;
  return <ConfirmModal strTitle={title} strOKButtonText={okText ?? t.save} strCancelButtonText={t.cancel}
    bOKDisabled={!valid} closeModal={closeModal} onOK={() => { if (valid) onSave(names ? value.trim() : value); }}>
    <TextField label={label} value={value} focusOnMount onChange={event => setValue(event.target.value)} />
    {names && !valid && value.trim() !== "" && <div style={{ color: "#ff8a80", fontSize: 13, marginTop: 6 }}>
      {t.errors.invalid_name("")}
    </div>}
  </ConfirmModal>;
}

// Highlight for custom focusable items (tiles, editor lines). Steam adds the class on focus.
export const FOCUS_CSS = `
.ft-item { border-radius: 6px; outline: 2px solid transparent; }
.ft-item.ft-focus { background: rgba(255, 255, 255, 0.14); outline-color: #1a9fff; }
`;

export function Notice({ text }: { text: string }) {
  return <div style={{ padding: "6px 10px", margin: "4px 0", borderRadius: 4, background: "#ffffff14" }}>{text}</div>;
}
