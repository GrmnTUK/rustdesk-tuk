# Patches vendored / adapted from rdgen

Source: https://github.com/bryangerlach/rdgen (`.github/patches/`, `.github/workflows/generator-windows.yml`,
`generator-macos.yml`). License: GPL-3.0. Upstream RustDesk is AGPL-3.0 (compatible).

What was taken:

- `removeSetupServerTip.diff`: copied verbatim. It applies cleanly to RustDesk 1.5.3
  (`git apply --check`). `tuk/apply_tuk.py` applies the same one-line change (comment out
  `setupServerWidget()` in `connection_page.dart`) through an anchor, to be independent of line endings.
  The diff is kept as provenance.
- `allowCustom.py`: logic re-expressed in `apply_tuk.py` (patch `allow-unsigned-custom`): removes the
  `const KEY ...` signature check block (that line + 8 following) in `src/common.rs` and renames
  `custom.txt` to `custom_.txt`, with a sanity check that the block contains `get_rs_pk` and `sign::verify`.
- `removeNewVersionNotif.diff`: does NOT apply cleanly to 1.5.3 (upstream changed the block). Replaced by
  the anchor patch `no-update-notif` (`updateUrl.isNotEmpty` becomes `false`). Not vendored.
- Product strings (`description`, `ProductName`, `FileDescription` in both `Cargo.toml`, `Runner.rc`, and
  `Info.plist` keys): same lines as the "change appname to custom" / "Update macOS Info.plist" steps, with
  anchors verified on 1.5.3. Executable names, `APP_PREFIX`, `InternalName` and `OriginalFilename` are left alone.
