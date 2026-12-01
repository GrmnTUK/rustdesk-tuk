import os
import re
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tuk"))

from apply_tuk import ICON_TARGETS, NEW_ICON_FILES, PatchAnchorMissing, TukConfig, apply  # noqa: E402

SRC = Path(os.environ.get("RUSTDESK_SRC", REPO))

TOUCHED = [
    "libs/hbb_common/src/config.rs",
    "src/common.rs",
    "src/platform/windows.rs",
    "flutter/lib/desktop/pages/desktop_home_page.dart",
    "flutter/lib/desktop/pages/connection_page.dart",
    "Cargo.toml",
    "libs/portable/Cargo.toml",
    "flutter/windows/runner/Runner.rc",
    "flutter/macos/Runner/Info.plist",
    "flutter/lib/common.dart",
    "flutter/lib/main.dart",
    "flutter/lib/desktop/widgets/tabbar_widget.dart",
    "src/tray.rs",
    "flutter/windows/runner/main.cpp",
    "src/core_main.rs",
]

KEY = "HoLv5k3b9z+Rgl2BdoD1Tcgl3dRu555krFE2SK7nsJk="


@pytest.fixture
def cfg():
    return TukConfig(
        server="116.203.142.108",
        key=KEY,
        internal_app_name="test-internal",
        display_name="TUK Soporte",
        bundle_id="com.test.app",
    )


@pytest.fixture
def upstream_tree(tmp_path):
    for rel in TOUCHED:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / rel, dst)
    for rel in ICON_TARGETS:  # icons patch needs its upstream destinations
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel not in NEW_ICON_FILES:
            dst.write_bytes(b"upstream")
    return tmp_path


def read(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def snapshot(root):
    return {rel: (root / rel).read_bytes() for rel in TOUCHED}


def test_server_const_patched(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    text = read(upstream_tree, "libs/hbb_common/src/config.rs")
    assert '&["116.203.142.108"]' in text
    assert f'"{KEY}"' in text
    assert "rs-ny.rustdesk.com" not in text
    assert "OeVuKk5nlHiXp+APNn0Y3pC1Iwpwn44JGqrQCsWqmBw=" not in text


def test_custom_signature_check_removed(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    text = read(upstream_tree, "src/common.rs")
    assert "5Qbwsde3unUcJBtrx9ZkvUmwFNoExHzpryHuPUdqlWM=" not in text
    assert "pub fn read_custom_client" in text
    assert "sign::verify(&data, &pk)" not in text


def test_update_notification_removed(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    text = read(upstream_tree, "flutter/lib/desktop/pages/desktop_home_page.dart")
    assert "updateUrl.isNotEmpty" not in text


def test_setup_server_tip_removed(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    text = read(upstream_tree, "flutter/lib/desktop/pages/connection_page.dart")
    assert not re.search(
        r"^\s*if \(!isIncomingOnly\) setupServerWidget\(\),", text, re.M
    )
    assert "startServiceWidget()" in text


def test_product_strings(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    plist = read(upstream_tree, "flutter/macos/Runner/Info.plist")
    assert re.search(
        r"<key>CFBundleDisplayName</key>\s*<string>TUK Soporte</string>", plist
    )
    assert re.search(
        r"<key>CFBundleName</key>\s*<string>TUK Soporte</string>", plist
    )
    assert re.search(
        r"<key>CFBundleIdentifier</key>\s*<string>com\.test\.app</string>", plist
    )
    rc = read(upstream_tree, "flutter/windows/runner/Runner.rc")
    assert 'VALUE "ProductName", "TUK Soporte"' in rc
    assert 'VALUE "FileDescription", "TUK Soporte"' in rc
    for rel in ("Cargo.toml", "libs/portable/Cargo.toml"):
        text = read(upstream_tree, rel)
        assert 'ProductName = "TUK Soporte"' in text
        assert 'FileDescription = "TUK Soporte"' in text
        assert 'description = "TUK Soporte"' in text
    # internal names untouched
    assert 'VALUE "InternalName", "rustdesk"' in rc
    assert 'OriginalFilename = "rustdesk.exe"' in read(upstream_tree, "Cargo.toml")


def test_patch_is_idempotent(upstream_tree, cfg):
    first_ids = apply(upstream_tree, cfg)
    assert first_ids
    first = snapshot(upstream_tree)
    assert apply(upstream_tree, cfg) == []
    assert snapshot(upstream_tree) == first


def test_patch_fails_loudly_when_anchor_missing(upstream_tree, cfg):
    cfg_rs = upstream_tree / "libs/hbb_common/src/config.rs"
    lines = cfg_rs.read_bytes().splitlines(keepends=True)
    cfg_rs.write_bytes(b"".join(l for l in lines if b"RS_PUB_KEY: &str" not in l))
    before = snapshot(upstream_tree)
    with pytest.raises(PatchAnchorMissing) as exc:
        apply(upstream_tree, cfg)
    assert exc.value.patch_id == "server-const"
    assert snapshot(upstream_tree) == before


def test_custom_txt_renamed_consistently(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    for rel in ("src/common.rs", "src/platform/windows.rs"):
        text = read(upstream_tree, rel)
        assert "custom.txt" not in text
        assert "custom_.txt" in text


def test_later_anchor_missing_leaves_all_files_untouched(upstream_tree, cfg):
    plist = upstream_tree / "flutter/macos/Runner/Info.plist"
    plist.write_bytes(plist.read_bytes().replace(b"CFBundleIdentifier", b"CFBundleIdentifierX"))
    before = snapshot(upstream_tree)
    with pytest.raises(PatchAnchorMissing) as exc:
        apply(upstream_tree, cfg)
    assert exc.value.patch_id == "product-strings"
    assert snapshot(upstream_tree) == before  # incl. config.rs from the earlier patch


def test_rename_anchor_missing_raises(upstream_tree, cfg):
    win = upstream_tree / "src/platform/windows.rs"
    win.write_bytes(win.read_bytes().replace(b"custom.txt", b"other.txt"))
    before = snapshot(upstream_tree)
    with pytest.raises(PatchAnchorMissing) as exc:
        apply(upstream_tree, cfg)
    assert exc.value.patch_id == "custom-txt-rename"
    assert snapshot(upstream_tree) == before


def test_window_title_uses_display_name(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    common = read(upstream_tree, "flutter/lib/common.dart")
    body = common.split("String getWindowName(", 1)[1].split("String getWindowNameWithId", 1)[0]
    assert 'final name = "TUK Soporte";' in body
    assert "mainGetAppNameSync" not in body
    main = read(upstream_tree, "flutter/lib/main.dart")
    assert ": \"TUK Soporte\"," in main
    tabbar = read(upstream_tree, "flutter/lib/desktop/widgets/tabbar_widget.dart")
    assert '"TUK Soporte"' in tabbar and '"RustDesk"' not in tabbar
    tray = read(upstream_tree, "src/tray.rs")
    assert tray.count('"TUK Soporte"') == 2
    assert ".with_id(crate::get_app_name().to_lowercase())" in tray
    # internal name must stay RustDesk
    cfgrs = (SRC / "libs/hbb_common/src/config.rs").read_text(encoding="utf-8")
    assert 'RwLock::new("RustDesk".to_owned())' in cfgrs
    assert 'APP_NAME: RwLock<String> = RwLock::new("RustDesk"' in cfgrs
    patched = read(upstream_tree, "libs/hbb_common/src/config.rs")
    assert 'APP_NAME: RwLock<String> = RwLock::new("RustDesk".to_owned())' in patched


def test_window_title_escapes_dart_dollar(upstream_tree, cfg):
    cfg.display_name = 'A$B"C'
    apply(upstream_tree, cfg)
    assert r'final name = "A\$B\"C";' in read(upstream_tree, "flutter/lib/common.dart")


def test_main_window_title_lookup_consistent(upstream_tree, cfg):
    apply(upstream_tree, cfg)
    cpp = read(upstream_tree, "flutter/windows/runner/main.cpp")
    assert 'window_app_name = L"TUK Soporte";' in cpp
    assert "FindWindowW(getWindowClassName(), window_app_name.c_str())" in cpp
    assert "FindWindowW(getWindowClassName(), app_name" not in cpp
    assert re.search(r"window_title = window_app_name;", cpp)
    assert not re.search(r"window_title = app_name", cpp)
    rs = read(upstream_tree, "src/core_main.rs")
    m = re.search(r"send_message_to_hnwd\(([^;]*?)\);", rs, re.S)
    assert m and '"TUK Soporte"' in m.group(1) and "get_app_name" not in m.group(1)
    # Flutter-side title set at runtime matches what the runner looks up
    common = read(upstream_tree, "flutter/lib/common.dart")
    assert 'final name = "TUK Soporte";' in common


def test_cpp_wstr_escapes():
    from apply_tuk import _cpp_wstr
    assert _cpp_wstr('A"B\\') == r'L"A\"B\\"'
    assert _cpp_wstr(chr(0xD1) + "?") == 'L"' + chr(92) + "u00D1" + chr(92) + 'u003F"'


