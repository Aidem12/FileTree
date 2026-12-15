// User-facing text. The language follows Steam; without a translation, English is used.

export type PlaceKey = "downloads" | "documents" | "pictures" | "music";
export type SortKey = "name" | "name-desc" | "date" | "date-desc" | "size" | "size-desc";
type TransferKey = "copy" | "move" | "extract";

export type Strings = {
  places: Record<PlaceKey, string>;
  trash: string;
  trashCount: (count: number) => string;
  open: string;
  panelHelp: string;
  up: string;
  exitTitle: string;
  exitBody: string;
  exit: string;
  newFolder: string;
  pasteHere: (count: number) => string;
  cancelPaste: string;
  clearSelection: (count: number) => string;
  empty: string;
  truncated: string;
  free: (free: string) => string;
  loading: string;
  item: (count: number) => string;
  menu: {
    open: string;
    copy: string;
    move: string;
    rename: string;
    trash: string;
    select: string;
    unselect: string;
  };
  hints: { options: string; select: string };
  clipboard: { copy: (what: string) => string; move: (what: string) => string };
  name: string;
  renameTitle: string;
  newFolderTitle: string;
  save: string;
  cancel: string;
  trashTitle: (what: string) => string;
  trashBody: string;
  trashConfirm: string;
  trashed: (what: string) => string;
  trashPage: {
    empty: string;
    from: (path: string) => string;
    restore: string;
    restored: (what: string, count: number) => string;
    deleteForever: string;
    deleteTitle: (what: string) => string;
    emptyTrash: (size: string) => string;
    emptyTitle: string;
    emptyBody: (count: number, size: string) => string;
    elsewhere: string;
    cannotUndo: string;
  };
  transfer: {
    running: Record<TransferKey, (name: string) => string>;
    cancel: string;
    done: Record<TransferKey, (what: string, count: number) => string>;
    to: (folder: string) => string;
    cancelled: Record<TransferKey, string>;
    cancelledBody: (finished: number, total: number) => string;
    failed: Record<TransferKey, (name: string) => string>;
  };
  views: { label: string; list: string; details: string; small: string; medium: string; large: string };
  columns: { name: string; type: string; size: string; modified: string };
  folderType: string;
  fileType: string;
  newTextFile: string;
  defaultTextName: string;
  openEditor: string;
  viewImage: string;
  editor: {
    save: string;
    saved: string;
    saveFailed: (name: string) => string;
    undo: string;
    find: string;
    close: string;
    addLine: string;
    findTitle: string;
    findLabel: string;
    notFound: (text: string) => string;
    found: (line: number) => string;
    lines: (from: number, to: number, total: number) => string;
    previous: string;
    next: string;
    modified: string;
    insertAbove: string;
    insertBelow: string;
    duplicate: string;
    deleteLine: string;
    unsavedTitle: string;
    unsavedBody: string;
    saveAndClose: string;
    discard: string;
    changedTitle: string;
    changedBody: string;
    overwrite: string;
    reload: string;
    draftRestored: string;
    hint: string;
    line: (number: number) => string;
    lineCount: (count: number) => string;
  };
  viewer: { position: (index: number, total: number) => string; previous: string; next: string; close: string; hint: string };
  program: {
    open: string;
    add: string;
    openTitle: (name: string) => string;
    addTitle: (name: string) => string;
    canTitle: string;
    can: string[];
    cannotTitle: string;
    cannot: string[];
    whenTitle: string;
    whenOpen: string;
    whenAdd: string;
    versions: string;
    advice: string;
    opening: (title: string) => string;
    added: (title: string) => string;
    logMenu: string;
    logTitle: (title: string) => string;
    logClose: string;
    logOpen: string;
    logDone: (seconds: number) => string;
    logFailed: (code: number, seconds: number) => string;
    logAdmin: string;
    logStarted: (date: string) => string;
    logEmpty: string;
    logLast: string;
    logAll: string;
    disabled: string;
  };
  sort: { label: string } & Record<SortKey, string>;
  filter: {
    button: string; title: string; label: string; clear: string;
    active: (text: string, shown: number, total: number) => string;
  };
  properties: {
    menu: string; title: string; close: string; calculating: string; name: string; location: string; type: string;
    size: string; contains: string; modified: string; partial: string;
    bytes: (count: number) => string; contents: (files: number, folders: number) => string;
    links: (count: number) => string; kinds: Record<"file" | "folder" | "link", string>;
  };
  extract: { menu: string; checking: (name: string) => string };
  shots: {
    tab: string; title: string; readOnly: string; empty: string; noShots: string; game: (app: string) => string;
    summary: (count: number, size: string, date: string) => string; copyAll: string;
    copySelected: (count: number) => string; copyOne: string; baseFolder: string; started: (count: number) => string;
  };
  errors: Record<string, (name: string) => string>;
};

const en: Strings = {
  places: { downloads: "Downloads", documents: "Documents", pictures: "Pictures", music: "Music" },
  trash: "Trash",
  trashCount: (count) => count ? `${count} ${count === 1 ? "item" : "items"}` : "Empty",
  open: "Open",
  panelHelp: "Opens full screen. Deleted items go to the Trash and can be restored.",
  up: "Up",
  exitTitle: "Leave FileTree?",
  exitBody: "Copies and moves in progress keep running in the background.",
  exit: "Leave",
  newFolder: "New folder",
  pasteHere: (count) => `Paste here (${count})`,
  cancelPaste: "Cancel",
  clearSelection: (count) => `Clear selection (${count})`,
  empty: "This folder is empty.",
  truncated: "Only the first 3000 items are shown.",
  free: (free) => `${free} free`,
  loading: "Loading…",
  item: (count) => `${count} ${count === 1 ? "item" : "items"}`,
  menu: {
    open: "Open", copy: "Copy", move: "Move", rename: "Rename", trash: "Move to Trash",
    select: "Select", unselect: "Unselect",
  },
  hints: { options: "Options", select: "Select" },
  clipboard: {
    copy: (what) => `Copying ${what}: open the destination folder and paste.`,
    move: (what) => `Moving ${what}: open the destination folder and paste.`,
  },
  name: "Name",
  renameTitle: "Rename",
  newFolderTitle: "New folder",
  save: "Save",
  cancel: "Cancel",
  trashTitle: (what) => `Move ${what} to the Trash?`,
  trashBody: "You can restore it from the Trash in FileTree or in Desktop Mode.",
  trashConfirm: "Move to Trash",
  trashed: (what) => `${what} moved to the Trash`,
  trashPage: {
    empty: "The Trash is empty.",
    from: (path) => `From ${path}`,
    restore: "Restore",
    restored: (what) => `${what} restored`,
    deleteForever: "Delete forever",
    deleteTitle: (what) => `Delete ${what} forever?`,
    emptyTrash: (size) => `Empty Trash (${size})`,
    emptyTitle: "Empty the Trash?",
    emptyBody: (count, size) => `${count} ${count === 1 ? "item" : "items"} (${size}) will be deleted forever, including items deleted in Desktop Mode.`,
    elsewhere: "From another folder: restore it in Desktop Mode",
    cannotUndo: "This cannot be undone.",
  },
  transfer: {
    running: { copy: (name) => `Copying ${name}`, move: (name) => `Moving ${name}`,
      extract: (name) => `Extracting ${name}` },
    cancel: "Cancel",
    done: { copy: (what) => `${what} copied`, move: (what) => `${what} moved`,
      extract: (what) => `${what} extracted` },
    to: (folder) => `To ${folder}`,
    cancelled: { copy: "Copy cancelled", move: "Move cancelled", extract: "Extraction cancelled" },
    cancelledBody: (finished, total) => `${finished} of ${total} finished · nothing half-copied left`,
    failed: { copy: (name) => `Could not copy ${name}`, move: (name) => `Could not move ${name}`,
      extract: (name) => `Could not extract ${name}` },
  },
  views: { label: "View", list: "List", details: "Details", small: "Small icons", medium: "Medium icons", large: "Large icons" },
  columns: { name: "Name", type: "Type", size: "Size", modified: "Modified" },
  folderType: "Folder",
  fileType: "File",
  newTextFile: "New text file",
  defaultTextName: "New document.txt",
  openEditor: "Open in the editor",
  viewImage: "View image",
  editor: {
    save: "Save",
    saved: "Saved.",
    saveFailed: name => `Could not save ${name}`,
    undo: "Undo",
    find: "Find",
    close: "Close",
    addLine: "Add line",
    findTitle: "Find",
    findLabel: "Text to find",
    notFound: (text) => `"${text}" was not found.`,
    found: (line) => `Found on line ${line}.`,
    lines: (from, to, total) => `Lines ${from}–${to} of ${total}`,
    previous: "Previous",
    next: "Next",
    modified: "Modified",
    insertAbove: "Insert line above",
    insertBelow: "Insert line below",
    duplicate: "Duplicate line",
    deleteLine: "Delete line",
    unsavedTitle: "Save the changes?",
    unsavedBody: "If you close without saving, the changes are lost.",
    saveAndClose: "Save and close",
    discard: "Discard",
    changedTitle: "The file changed",
    changedBody: "Another program changed this file while you were editing it.",
    overwrite: "Keep my version",
    reload: "Load theirs",
    draftRestored: "Unsaved changes recovered.",
    hint: "A: edit a line · Enter: new line · Y or ☰: line options",
    line: (number) => `Line ${number}`,
    lineCount: (count) => `${count} ${count === 1 ? "line" : "lines"}`,
  },
  viewer: {
    position: (index, total) => `${index} of ${total}`,
    previous: "Previous", next: "Next", close: "Close",
    hint: "L1 / R1: previous / next",
  },
  sort: {
    label: "Order", name: "Name A–Z", "name-desc": "Name Z–A", "date-desc": "Newest", date: "Oldest",
    "size-desc": "Largest", size: "Smallest",
  },
  filter: {
    button: "Search", title: "Search in this folder", label: "Part of the name", clear: "Clear search",
    active: (text, shown, total) => `“${text}”: ${shown} of ${total}`,
  },
  properties: {
    menu: "Properties", title: "Properties", close: "Close", calculating: "Counting…", name: "Name",
    location: "Location", type: "Type", size: "Size", contains: "Contains", modified: "Modified",
    partial: "Very large folder: the count stopped early.",
    bytes: (count) => `${count.toLocaleString("en")} bytes`,
    contents: (files, folders) => `${files} ${files === 1 ? "file" : "files"}, ${folders} ${folders === 1 ? "folder" : "folders"}`,
    links: (count) => `${count} ${count === 1 ? "link" : "links"} (not followed)`,
    kinds: { file: "File", folder: "Folder", link: "Link" },
  },
  extract: { menu: "Extract here", checking: (name) => `Checking ${name}…` },
  shots: {
    tab: "Screenshots", title: "Steam screenshots", readOnly: "Read only: nothing is deleted or changed here.",
    empty: "No Steam screenshots yet. Take one with STEAM + R1.", noShots: "This game has no screenshots.",
    game: (app) => `Game ${app}`,
    summary: (count, size, date) => `${count} ${count === 1 ? "screenshot" : "screenshots"} · ${size} · ${date}`,
    copyAll: "Copy all to Pictures", copySelected: (count) => `Copy ${count} to Pictures`, copyOne: "Copy to Pictures",
    baseFolder: "Steam Screenshots",
    started: (count) => `Copying ${count} ${count === 1 ? "screenshot" : "screenshots"} to Pictures…`,
  },
  program: {
    open: "Open",
    add: "Add to Steam",
    openTitle: name => `Open ${name}?`,
    addTitle: name => `Add ${name} to Steam?`,
    canTitle: "What it can do",
    can: [
      "It is a full program and runs as you: it can read, change or delete any file in your home folder (games, saves, ROMs, settings).",
      "It can go online and download or install things inside your home folder.",
    ],
    cannotTitle: "What it cannot do",
    cannot: [
      "It has no administrator rights: it cannot change SteamOS or system files.",
      "FileTree gives it no more rights than yours: the same as a double click in Desktop Mode.",
    ],
    whenTitle: "If you confirm",
    whenOpen: "FileTree marks it as executable and opens it full screen through Steam. Its Steam entry only lasts while it is open: it is removed when it closes (use Add to Steam to keep one).",
    whenAdd: "FileTree marks it as executable and adds it to your Steam library as a non-Steam game, without opening it.",
    versions: "New versions of the same program reuse the same library entry.",
    advice: "Only open programs downloaded from their official page. If it asks for a password, close it: that window does not show in Gaming Mode.",
    opening: title => `Opening ${title}…`,
    added: title => `${title} is now in your Steam library.`,
    logMenu: "What it showed",
    logTitle: title => `${title} closed`,
    logClose: "Close",
    logOpen: "It is still open, or it was closed from Steam.",
    logDone: seconds => `It ended without errors after ${seconds} s. If no window appeared, it may be a terminal program: it does its work without a window and what it wrote is below.`,
    logFailed: (code, seconds) => `It closed with an error (code ${code}) after ${seconds} s.`,
    logAdmin: "It seems to ask for administrator rights or a password; Gaming Mode cannot give them.",
    logStarted: date => `Opened ${date}`,
    logEmpty: "It wrote nothing.",
    logLast: "The last lines it wrote:",
    logAll: "What it wrote:",
    disabled: "Opening AppImages is turned off for now: Steam's latest client does not let them start from Gaming Mode.",
  },
  errors: {
    not_found: (name) => `${name || "The item"} no longer exists.`,
    not_allowed: () => "That location is outside FileTree's folders.",
    not_program: (name) => `${name} is not an AppImage program.`,
    unsafe_archive: (name) => `An entry (${name}) tries to write outside the folder. For safety nothing was extracted.`,
    encrypted: (name) => `${name} has a password; FileTree does not open password-protected archives.`,
    bad_archive: (name) => `${name} is damaged or not a valid archive.`,
    not_archive: (name) => `${name} is not a supported archive.`,
    no_tool: () => "The system tool bsdtar, needed for this format, is missing.",
    too_many: (name) => `${name} has too many entries (more than 200,000).`,
    already_copied: (name) => `The screenshots of ${name} are already in Pictures.`,
    noexec: (name) => `${name} is on a drive that does not allow running programs.`,
    no_log: (name) => `Nothing yet: open ${name} from FileTree first.`,
    programs_off: () => "Opening AppImages is turned off for now.",
    steam: () => "Steam did not accept the shortcut. Try again.",
    link: (name) => `${name} is a link to another place; FileTree does not open links.`,
    exists: (name) => `There is already an item called ${name}.`,
    invalid_name: () => "Invalid name. Do not use / \\ : * ? \" < > |, start with a dot or end with one.",
    same_folder: (name) => `${name} is already in this folder.`,
    into_itself: (name) => `${name} cannot go inside itself.`,
    no_space: () => "Not enough free space (FileTree keeps 512 MB free).",
    denied: (name) => `No permission for ${name || "that item"}.`,
    read_only: () => "That drive is read-only.",
    other_drive: (name) => `${name} is on another drive and cannot go to the Trash.`,
    restore_elsewhere: (name) => `${name} came from another folder: restore it in Desktop Mode.`,
    busy: () => "Wait for the current copy or move to finish.",
    root: () => "FileTree must not run as administrator. Reinstall it.",
    io: (name) => `Read or write error${name ? ` on ${name}` : ""}.`,
    not_text: (name) => `${name} is not a text file.`,
    too_large: (name) => `${name} is too large to open here.`,
    changed: (name) => `${name} changed on disk.`,
    encoding: () => "Some characters cannot be saved in this file's encoding (Latin-1).",
    not_image: (name) => `${name} is not an image FileTree can show.`,
  },
};

const es: Strings = {
  places: { downloads: "Descargas", documents: "Documentos", pictures: "Imágenes", music: "Música" },
  trash: "Papelera",
  trashCount: (count) => count ? `${count} ${count === 1 ? "elemento" : "elementos"}` : "Vacía",
  open: "Abrir",
  panelHelp: "Se abre en pantalla completa. Lo que borras va a la Papelera y se puede recuperar.",
  up: "Subir",
  exitTitle: "¿Salir de FileTree?",
  exitBody: "Las copias y movimientos en curso siguen en segundo plano.",
  exit: "Salir",
  newFolder: "Nueva carpeta",
  pasteHere: (count) => `Pegar aquí (${count})`,
  cancelPaste: "Cancelar",
  clearSelection: (count) => `Quitar selección (${count})`,
  empty: "Esta carpeta está vacía.",
  truncated: "Solo se muestran los primeros 3000 elementos.",
  free: (free) => `${free} libres`,
  loading: "Cargando…",
  item: (count) => `${count} ${count === 1 ? "elemento" : "elementos"}`,
  menu: {
    open: "Abrir", copy: "Copiar", move: "Mover", rename: "Renombrar", trash: "Mover a la Papelera",
    select: "Seleccionar", unselect: "Quitar de la selección",
  },
  hints: { options: "Opciones", select: "Seleccionar" },
  clipboard: {
    copy: (what) => `Copiando ${what}: abre la carpeta de destino y pega.`,
    move: (what) => `Moviendo ${what}: abre la carpeta de destino y pega.`,
  },
  name: "Nombre",
  renameTitle: "Renombrar",
  newFolderTitle: "Nueva carpeta",
  save: "Guardar",
  cancel: "Cancelar",
  trashTitle: (what) => `¿Mover ${what} a la Papelera?`,
  trashBody: "Podrás recuperarlo desde la Papelera de FileTree o en el modo escritorio.",
  trashConfirm: "Mover a la Papelera",
  trashed: (what) => `${what} en la Papelera`,
  trashPage: {
    empty: "La Papelera está vacía.",
    from: (path) => `De ${path}`,
    restore: "Restaurar",
    restored: (what, count) => `${what} ${count === 1 ? "restaurado" : "restaurados"}`,
    deleteForever: "Borrar para siempre",
    deleteTitle: (what) => `¿Borrar ${what} para siempre?`,
    emptyTrash: (size) => `Vaciar Papelera (${size})`,
    emptyTitle: "¿Vaciar la Papelera?",
    emptyBody: (count, size) => `Se borrarán para siempre ${count} ${count === 1 ? "elemento" : "elementos"} (${size}), también lo borrado en el modo escritorio.`,
    elsewhere: "De otra carpeta: restáuralo en el modo escritorio",
    cannotUndo: "No se puede deshacer.",
  },
  transfer: {
    running: { copy: (name) => `Copiando ${name}`, move: (name) => `Moviendo ${name}`,
      extract: (name) => `Descomprimiendo ${name}` },
    cancel: "Cancelar",
    done: {
      copy: (what, count) => `${what} ${count === 1 ? "copiado" : "copiados"}`,
      move: (what, count) => `${what} ${count === 1 ? "movido" : "movidos"}`,
      extract: (what) => `${what} descomprimido`,
    },
    to: (folder) => `A ${folder}`,
    cancelled: { copy: "Copia cancelada", move: "Movimiento cancelado", extract: "Descompresión cancelada" },
    cancelledBody: (finished, total) => `${finished} de ${total} terminados · no queda nada a medias`,
    failed: { copy: (name) => `No se pudo copiar ${name}`, move: (name) => `No se pudo mover ${name}`,
      extract: (name) => `No se pudo descomprimir ${name}` },
  },
  views: { label: "Vista", list: "Lista", details: "Detalles", small: "Iconos pequeños", medium: "Iconos medianos", large: "Iconos grandes" },
  columns: { name: "Nombre", type: "Tipo", size: "Tamaño", modified: "Modificado" },
  folderType: "Carpeta",
  fileType: "Archivo",
  newTextFile: "Nuevo archivo de texto",
  defaultTextName: "Nuevo documento.txt",
  openEditor: "Abrir en el editor",
  viewImage: "Ver imagen",
  editor: {
    save: "Guardar",
    saved: "Guardado.",
    saveFailed: name => `No se pudo guardar ${name}`,
    undo: "Deshacer",
    find: "Buscar",
    close: "Cerrar",
    addLine: "Añadir línea",
    findTitle: "Buscar",
    findLabel: "Texto a buscar",
    notFound: (text) => `No se encontró «${text}».`,
    found: (line) => `Encontrado en la línea ${line}.`,
    lines: (from, to, total) => `Líneas ${from}–${to} de ${total}`,
    previous: "Anterior",
    next: "Siguiente",
    modified: "Modificado",
    insertAbove: "Insertar línea arriba",
    insertBelow: "Insertar línea abajo",
    duplicate: "Duplicar línea",
    deleteLine: "Borrar línea",
    unsavedTitle: "¿Guardar los cambios?",
    unsavedBody: "Si cierras sin guardar, se pierden los cambios.",
    saveAndClose: "Guardar y cerrar",
    discard: "Descartar",
    changedTitle: "El archivo cambió",
    changedBody: "Otro programa cambió este archivo mientras lo editabas.",
    overwrite: "Quedarme con mi versión",
    reload: "Cargar la suya",
    draftRestored: "Se recuperaron cambios sin guardar.",
    hint: "A: editar una línea · Intro: nueva línea · Y o ☰: opciones de la línea",
    line: (number) => `Línea ${number}`,
    lineCount: (count) => `${count} ${count === 1 ? "línea" : "líneas"}`,
  },
  viewer: {
    position: (index, total) => `${index} de ${total}`,
    previous: "Anterior", next: "Siguiente", close: "Cerrar",
    hint: "L1 / R1: anterior / siguiente",
  },
  sort: {
    label: "Orden", name: "Nombre A–Z", "name-desc": "Nombre Z–A", "date-desc": "Recientes", date: "Antiguos",
    "size-desc": "Más grandes", size: "Más pequeños",
  },
  filter: {
    button: "Buscar", title: "Buscar en esta carpeta", label: "Parte del nombre", clear: "Quitar búsqueda",
    active: (text, shown, total) => `«${text}»: ${shown} de ${total}`,
  },
  properties: {
    menu: "Propiedades", title: "Propiedades", close: "Cerrar", calculating: "Contando…", name: "Nombre",
    location: "Ubicación", type: "Tipo", size: "Tamaño", contains: "Contiene", modified: "Modificado",
    partial: "Carpeta muy grande: el conteo se detuvo antes de terminar.",
    bytes: (count) => `${count.toLocaleString("es")} bytes`,
    contents: (files, folders) => `${files} ${files === 1 ? "archivo" : "archivos"}, ${folders} ${folders === 1 ? "carpeta" : "carpetas"}`,
    links: (count) => `${count} ${count === 1 ? "enlace" : "enlaces"} (no se siguen)`,
    kinds: { file: "Archivo", folder: "Carpeta", link: "Enlace" },
  },
  extract: { menu: "Descomprimir aquí", checking: (name) => `Revisando ${name}…` },
  shots: {
    tab: "Capturas", title: "Capturas de Steam", readOnly: "Solo lectura: aquí no se borra ni se cambia nada.",
    empty: "Todavía no hay capturas de Steam. Se hacen con STEAM + R1.", noShots: "Este juego no tiene capturas.",
    game: (app) => `Juego ${app}`,
    summary: (count, size, date) => `${count} ${count === 1 ? "captura" : "capturas"} · ${size} · ${date}`,
    copyAll: "Copiar todas a Imágenes", copySelected: (count) => `Copiar ${count} a Imágenes`,
    copyOne: "Copiar a Imágenes", baseFolder: "Capturas de Steam",
    started: (count) => `Copiando ${count} ${count === 1 ? "captura" : "capturas"} a Imágenes…`,
  },
  program: {
    open: "Abrir",
    add: "Añadir a Steam",
    openTitle: name => `¿Abrir ${name}?`,
    addTitle: name => `¿Añadir ${name} a Steam?`,
    canTitle: "Lo que puede hacer",
    can: [
      "Es un programa completo y se ejecuta con tu usuario: puede leer, cambiar o borrar cualquier archivo de tu carpeta personal (juegos, partidas guardadas, ROMs, configuraciones).",
      "Puede conectarse a internet y descargar o instalar cosas dentro de tu carpeta personal.",
    ],
    cannotTitle: "Lo que no puede hacer",
    cannot: [
      "No tiene permisos de administrador: no puede modificar SteamOS ni archivos del sistema.",
      "FileTree no le da más permisos que los tuyos: es lo mismo que abrirlo con doble clic en el modo escritorio.",
    ],
    whenTitle: "Si confirmas",
    whenOpen: "FileTree le da permiso de ejecución y lo abre en pantalla completa a través de Steam. Su entrada en Steam solo existe mientras está abierto: se borra al cerrarlo (usa «Añadir a Steam» para conservar una).",
    whenAdd: "FileTree le da permiso de ejecución y lo añade a tu biblioteca de Steam como juego no de Steam, sin abrirlo.",
    versions: "Las versiones nuevas del mismo programa usan la misma entrada de la biblioteca.",
    advice: "Abre solo programas descargados de su página oficial. Si pide una contraseña, ciérralo: en el modo juego esa ventana no aparece.",
    opening: title => `Abriendo ${title}…`,
    added: title => `${title} ya está en tu biblioteca de Steam.`,
    logMenu: "Lo que mostró",
    logTitle: title => `${title} se cerró`,
    logClose: "Cerrar",
    logOpen: "Sigue abierto, o se cerró desde Steam.",
    logDone: seconds => `Terminó sin errores tras ${seconds} s. Si no apareció ninguna ventana, puede ser un programa de terminal: hace su trabajo sin ventana y abajo está lo que escribió.`,
    logFailed: (code, seconds) => `Se cerró con un error (código ${code}) tras ${seconds} s.`,
    logAdmin: "Parece que pide permisos de administrador o una contraseña; el modo juego no puede darlos.",
    logStarted: date => `Abierto el ${date}`,
    logEmpty: "No escribió nada.",
    logLast: "Las últimas líneas que escribió:",
    logAll: "Lo que escribió:",
    disabled: "Abrir AppImage está desactivado por ahora: la versión actual de Steam no deja iniciarlos desde el modo juego.",
  },
  errors: {
    not_found: (name) => `${name || "El elemento"} ya no existe.`,
    not_allowed: () => "Esa ubicación está fuera de las carpetas de FileTree.",
    not_program: (name) => `${name} no es un programa AppImage.`,
    unsafe_archive: (name) => `Un elemento (${name}) intenta escribir fuera de la carpeta. Por seguridad no se extrajo nada.`,
    encrypted: (name) => `${name} tiene contraseña; FileTree no abre archivos con contraseña.`,
    bad_archive: (name) => `${name} está dañado o no es un archivo comprimido válido.`,
    not_archive: (name) => `${name} no es un archivo comprimido compatible.`,
    no_tool: () => "Falta la herramienta del sistema bsdtar, necesaria para este formato.",
    too_many: (name) => `${name} tiene demasiados elementos (más de 200 000).`,
    already_copied: (name) => `Las capturas de ${name} ya están en Imágenes.`,
    noexec: (name) => `${name} está en una unidad que no permite ejecutar programas.`,
    no_log: (name) => `Aún no hay nada: abre ${name} desde FileTree primero.`,
    programs_off: () => "Abrir AppImage está desactivado por ahora.",
    steam: () => "Steam no aceptó el acceso directo. Inténtalo de nuevo.",
    link: (name) => `${name} es un enlace a otro sitio; FileTree no abre enlaces.`,
    exists: (name) => `Ya hay un elemento llamado ${name}.`,
    invalid_name: () => "Nombre no válido. No uses / \\ : * ? \" < > |, ni empieces o termines con un punto.",
    same_folder: (name) => `${name} ya está en esta carpeta.`,
    into_itself: (name) => `${name} no puede ir dentro de sí misma.`,
    no_space: () => "No hay espacio suficiente (FileTree deja 512 MB libres).",
    denied: (name) => `Sin permiso para ${name || "ese elemento"}.`,
    read_only: () => "Esa unidad es de solo lectura.",
    other_drive: (name) => `${name} está en otra unidad y no puede ir a la Papelera.`,
    restore_elsewhere: (name) => `${name} viene de otra carpeta: restáuralo en el modo escritorio.`,
    busy: () => "Espera a que termine la copia o el movimiento actual.",
    root: () => "FileTree no debe ejecutarse como administrador. Reinstálalo.",
    io: (name) => `Error de lectura o escritura${name ? ` en ${name}` : ""}.`,
    not_text: (name) => `${name} no es un archivo de texto.`,
    too_large: (name) => `${name} es demasiado grande para abrirlo aquí.`,
    changed: (name) => `${name} cambió en el disco.`,
    encoding: () => "Algunos caracteres no se pueden guardar en la codificación de este archivo (Latin-1).",
    not_image: (name) => `${name} no es una imagen que FileTree pueda mostrar.`,
  },
};

const translations = { en, es };
export type Locale = keyof typeof translations;

// Steam language names (the console's) → translation.
const steamLanguages: Record<string, Locale> = { english: "en", spanish: "es", latam: "es" };

const has = (object: object, key: string) => Object.prototype.hasOwnProperty.call(object, key);

// Accepts Steam names ("spanish", "latam") and BCP 47 codes ("es-419").
export function localeFrom(value: unknown): Locale | null {
  if (typeof value !== "string" || !value) return null;
  const name = value.toLowerCase();
  if (has(steamLanguages, name)) return steamLanguages[name];
  const base = name.split(/[-_]/)[0];
  return has(translations, base) ? base as Locale : null;
}

let steamLanguage: string | null = null;

// SteamClient.Settings.GetCurrentLanguage() confirms the Steam language
// asynchronously; until then LocalizationManager, already loaded, is used.
export async function loadSteamLanguage() {
  const client = (globalThis as {
    SteamClient?: { Settings?: { GetCurrentLanguage?: () => Promise<string> } };
  }).SteamClient;
  try {
    const language = await client?.Settings?.GetCurrentLanguage?.();
    if (typeof language === "string") steamLanguage = language;
  } catch {
    // Without the Steam API the synchronous detection stays in use.
  }
}

export function currentLocale(): Locale {
  const steamUi = (globalThis as {
    window?: { LocalizationManager?: { m_rgLocalesToUse?: string[] } };
  }).window?.LocalizationManager?.m_rgLocalesToUse?.[0];
  const system = (globalThis as { navigator?: { language?: string } }).navigator?.language;
  return localeFrom(steamLanguage) ?? localeFrom(steamUi) ?? localeFrom(system) ?? "en";
}

export function strings(): Strings {
  return translations[currentLocale()];
}

// "1,2 GB" / "350 MB" / "12 KB", with the locale's decimal separator.
export function formatBytes(bytes: number): string {
  const locale = currentLocale();
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toLocaleString(locale, { maximumFractionDigits: unit >= 3 ? 1 : 0 })} ${units[unit]}`;
}

export function formatDate(seconds: number): string {
  return new Date(seconds * 1000).toLocaleDateString(currentLocale(), {
    year: "numeric", month: "short", day: "numeric",
  });
}

// "foto.jpg" or "3 items": how the toasts and dialogs name what was selected.
export function describe(names: string[]): string {
  return names.length === 1 ? names[0] : strings().item(names.length);
}

export function errorText(code: string, name = ""): string {
  const t = strings();
  return (t.errors[code] ?? t.errors.io)(name);
}
