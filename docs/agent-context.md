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

## Pendiente de validar en una Steam Deck

- Navegación con los controles en la página completa y en los menús (A, ☰, X/Y, B).
- Teclado en pantalla al renombrar y crear carpetas.
- Que la Papelera se vea igual desde Dolphin en el modo escritorio.
- Que `decky.DECKY_USER_HOME` y la ejecución sin root den `/home/deck` como se espera.
