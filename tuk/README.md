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

Build: workflow `.github/workflows/tuk-release.yml`, que llama a `flutter-build.yml` (cambios marcados con `# TUK`).

- Lanzar a mano: `gh workflow run tuk-release.yml -R GrmnTUK/rustdesk-tuk --ref tuk -f tag=tuk-v1.5.3-N`.
- O con un tag: `git tag tuk-v1.5.3-N && git push origin tuk-v1.5.3-N`.
- Resultado: Release (prerelease) `tuk-v1.5.3-N` en `GrmnTUK/rustdesk-tuk` con
  `rustdesk-1.5.3-x86_64.exe`, `rustdesk-1.5.3-x86_64.msi`, `rustdesk-1.5.3-x86_64.dmg` y `rustdesk-1.5.3-aarch64.dmg`.
- El CI aplica `python3 tuk/apply_tuk.py` tras el checkout y escribe `custom_.txt`
  (`--write-custom`) junto a `rustdesk.exe` (exe autoextraíble y MSI) y en `RustDesk.app/Contents/Resources/` (macOS).
- `tuk-patch-tests.yml` ejecuta `pytest tuk/tests` en cada push a `tuk` y en cada PR.

Secretos de GitHub Actions para firmar macOS (si `MACOS_P12_BASE64` está vacío, el dmg sale sin firmar y se
saltan la firma y las verificaciones `codesign --verify` / `spctl`):

- `MACOS_P12_BASE64`: certificado "Developer ID Application" (.p12) en base64.
- `MACOS_P12_PASSWORD`: contraseña del .p12.
- `MACOS_CODESIGN_IDENTITY`: `"Developer ID Application: <Nombre> (<TEAMID>)"`. El workflow lo recibe por variable
  de entorno y quita las comillas dobles de los extremos si las lleva (upstream lo expandía sin comillas en el
  script), así que vale con o sin ellas.
- `MACOS_NOTARIZE_JSON`: clave de App Store Connect para `rcodesign notary-submit`, en base64.

Windows sale sin firmar (no se define `SIGN_BASE_URL`).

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
