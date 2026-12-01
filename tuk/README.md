# Rama `tuk` — TUK Soporte

Esta rama es la base del cliente **TUK Soporte**, una versión de RustDesk con marca propia.

## Qué es

- Base: RustDesk **1.5.3** (tag upstream `1.5.3`, `rustdesk/rustdesk`).
- Personalización TUK: un único cliente de **solo entrada** (recibe conexiones de soporte), con nombre "TUK Soporte".
- Apunta al servidor propio de TUK, no a los servidores públicos de RustDesk.
  - Servidor: `116.203.142.108`
  - Clave pública: se toma del servidor (no incluir claves privadas en el repo).
- Bundle id de macOS conservado a propósito como el de upstream, `com.carriez.rustdesk` (los nombres de servicio y helper dependen de él; no se admite convivir con el RustDesk oficial en el mismo Mac).
- Los ficheros de la personalización viven en `tuk/`. El logo está en `tuk/logo.png`.
- `tuk/apply_tuk.py` aplica la personalización sobre el código de RustDesk (pendiente de Task 2-4).

## Cómo hacer un build

Build: workflow `tuk-release.yml`, ver Task 5 del plan. Todavía no existe; se creará en esa tarea.

No incluir secretos (contraseñas, tokens, claves de firma) en el repo. Van en los secretos de GitHub Actions.

## Cómo subir de versión de RustDesk

1. Obtener el nuevo tag upstream: `git fetch upstream --tags`.
2. Crear una rama nueva desde el tag: `git switch -c tuk-<versión> <tag>`.
3. Traer la carpeta `tuk/` y los cambios de personalización desde la rama `tuk` anterior.
4. Re-ejecutar los tests de `tuk/apply_tuk.py` y resolver los conflictos que aparezcan.
5. Comprobar que `libs/hbb_common` apunta al commit esperado por el nuevo tag.
6. Cuando el build pase, mover la rama por defecto a la nueva rama `tuk`.

## Remotos

- `origin`: `GrmnTUK/rustdesk-tuk` (fork propio).
- `upstream`: `rustdesk/rustdesk` (original).
