# Contexto para agentes

## Decisiones del dueño

- Solo cuatro carpetas: Descargas, Documentos, Imágenes y Música. Nada más.
- Prevenir cualquier error por diseño: sin permisos de administrador, sin sobrescribir, todo borrado pasa por la Papelera.
- Todo desde el modo juego con los controles; nunca pedir el modo escritorio ni la terminal.

## Detalles de diseño

- Sin flag `root`: así todo lo que se crea pertenece a `deck`. El backend se niega a trabajar si corre como root.
- La Papelera es la estándar de freedesktop (`~/.local/share/Trash`), la misma que usa Dolphin.
  Solo se restauran elementos que venían de las cuatro carpetas; el resto se restaura en el modo escritorio.
- Se reserva 512 MB libres al copiar. Mover en la misma unidad es un `rename` y no necesita espacio.
- Nombres prohibidos: `/ \ : * ? " < > |`, caracteres de control, empezar o terminar con punto (problemas en SD exFAT y Windows).

- Editor por líneas porque el teclado de Steam es de una línea: Intro parte la línea y sigue escribiendo
  en la siguiente; Retroceso al inicio la une con la anterior.
- Sin librería de imágenes en el Python de Decky: la miniatura la dibuja el panel (canvas) y el backend la guarda.
- Vistas por carpeta: Descargas, Documentos y Música en detalles; Imágenes en iconos medianos.

- Botones de Steam: `onOptionsButton` es **Y**; ☰ es `onMenuButton`. Las opciones usan los dos.
- Un estado de transferencia trae `"error": null`: `isFailure` solo acepta `{error: string}` sin `state`
  (0.2.0 lo tomaba como error, no limpiaba «Pegar aquí» ni recargaba la carpeta).

- El anillo de foco de Steam no se mueve si la página cambia de alto sin cambiar el foco: los botones
  que aparecen y desaparecen (pegar, quitar selección, avisos, progreso) van en una fila de alto fijo.
- «Subir» solo aparece dentro de una subcarpeta. L1/R1 mueven también el foco a la pestaña nueva (`focus()`).

- AppImage (0.3.0): el dueño los usa para instaladores y actualizadores de ports y emuladores, ninguno
  pide contraseña. Advertencia en cada apertura (pedido del dueño). Un acceso de Steam por programa
  (título sin versión) que se reapunta a la versión abierta.

- 0.4.6: la 0.4.5 siguió fallando en la Deck. El dueño pidió cerrar la función sin borrarla:
  `PROGRAMS_ENABLED = False` en el panel y en el backend (prepare_program responde `programs_off`).
  La limpieza de accesos temporales sigue activa. Primer release en GitHub: v0.4.6.

- 0.4.5: ni `fusermount` ni `systemd-run` existían para el lanzador: Steam lo corría dentro de su
  contenedor (pressure-vessel). Steam issue ValveSoftware/steam-for-linux#13736 (octubre de 2026) muestra
  el mismo error de `fusermount` con AppImages; Valve sugiere la herramienta «Legacy Steam Runtime».
  El panel la elige si está en `GetAvailableCompatTools`; el lanzador además usa `/run/host` si sigue
  dentro del contenedor.

- 0.4.4: el registro de la 0.4.3 mostró `NoNewPrivs: 1 Seccomp: 2` en los procesos de Steam y que su
  `PATH` no tenía `fusermount` ni `systemd-run` (no se intentó «outside»). El lanzador antepone las
  carpetas del sistema al `PATH`.

- 0.4.3: la copia extraída de LongshotLauncher murió con `Bad system call (core dumped)`, código 159
  (SIGSYS): los procesos que lanza Steam tienen límites. El lanzador prueba ahora a abrirlo con
  `systemd-run --user` (fuera de esos límites, como en el modo escritorio), montado y como copia.
  Sin confirmar en la Deck que gamescope muestre la ventana de un programa lanzado así.

- 0.4.2: el registro de la 0.4.1 mostró «Cannot mount AppImage, please check your FUSE setup» al
  abrirlo desde Steam, y `APPIMAGE_EXTRACT_AND_RUN=1` terminó con código 127 sin mensaje. Ahora el
  lanzador extrae una copia con `--appimage-extract` y ejecuta su `AppRun`. El otro AppImage sí abrió.
  El dueño pidió que el acceso de Steam creado al abrir se borre al cerrar el programa.

- 0.4.1: en la Deck, dos AppImage abiertos por Steam cargaban y se cerraban sin ventana. Causa sin
  confirmar; ahora Steam abre un lanzador que quita `LD_LIBRARY_PATH` del runtime de Steam, fuerza X11,
  reintenta sin FUSE y guarda la salida; el panel la muestra al cerrarse. Leer ese registro antes de
  cambiar más cosas.

- 0.4.0 (pedido del dueño): descomprimir, ordenar y buscar, propiedades y capturas de Steam.
  En WSL no hay `bsdtar` (y no se instaló nada): 7z/RAR/zst se probaron con un `bsdtar` simulado.

## Pendiente de validar en una Steam Deck

- 0.4.3: qué forma funciona para LongshotLauncher («opening it: ...» en el registro) y que su ventana
  se vea en el modo juego cuando se abre con `systemd-run`; que «Salir del juego» lo cierre.

- 0.4.2: que la copia extraída de LongshotLauncher abra; que el acceso temporal se borre al cerrar
  (`RemoveShortcut`) y que la vuelta desde su página funcione (`Navigation.NavigateBack`).

- 0.4.1: si los AppImage ya se muestran con el lanzador y, si no, qué dice el aviso «se cerró»
  (`RegisterForAppLifetimeNotifications` con el app id del acceso directo).

- 0.4.0: que exista `/usr/bin/bsdtar` y abra 7z, RAR y .tar.zst reales; que los nombres de juego salgan
  de `appStore` en la pestaña Capturas; miniaturas de Steam (`screenshots/thumbnails`).

- 0.3.0: que `AddShortcut` + `RunGame` abran el AppImage en pantalla, que no se dupliquen accesos y que
  el nombre salga bien en la biblioteca.

- 0.2.1: que B no salga de la página sin preguntar (se usa `stopPropagation`), que «Guardar y cerrar»
  guarde (ahora avisa con una notificación si guardó o por qué no) y que ☰ abra las opciones.

- Que Intro y Retroceso del teclado de Steam lleguen al editor (si no, el menú ☰ cubre insertar y borrar líneas).
- Que B suba de carpeta / cierre el editor y el visor sin salir de FileTree.
- Navegación arriba/abajo en la cuadrícula de iconos y L1/R1 en el visor.
- Navegación con los controles en la página completa y en los menús (A, ☰, X/Y, B).
- Teclado en pantalla al renombrar y crear carpetas.
- Que la Papelera se vea igual desde Dolphin en el modo escritorio.
- Que `decky.DECKY_USER_HOME` y la ejecución sin root den `/home/deck` como se espera.
