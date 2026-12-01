#!/usr/bin/env python3
"""Idempotent source patcher for the TUK Soporte RustDesk client.

Stdlib only. Every patch is made of exact anchors verified against upstream
RustDesk 1.5.3. All anchors are validated and every new file content is built
in memory before anything is written, so a missing anchor leaves the tree
untouched. Each patched file ends with a ``TUK-PATCH:<id>`` marker comment,
which makes a second run a no-op.

The allow-unsigned-custom patch is a re-expression of
rdgen/.github/patches/allowCustom.py (GPL-3.0), see tuk/patches/README.md.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from dataclasses import MISSING, dataclass, field, fields
from pathlib import Path
from typing import Callable
from xml.sax.saxutils import escape


@dataclass
class TukConfig:
    server: str
    key: str
    internal_app_name: str
    display_name: str
    bundle_id: str
    override_settings: dict[str, str] = field(default_factory=dict)
    default_settings: dict[str, str] = field(default_factory=dict)


class PatchAnchorMissing(Exception):
    def __init__(self, patch_id: str, file: str):
        super().__init__(f"patch '{patch_id}': anchor not found in {file}")
        self.patch_id = patch_id
        self.file = file


Edit = Callable[[str, TukConfig], str]


@dataclass
class Target:
    patch_id: str
    file: str
    comment: str  # format string with {m} for the marker text
    edit: Edit


def _sub_once(patch_id: str, file: str, text: str, pattern: str, repl: Callable) -> str:
    new, n = re.subn(pattern, repl, text, flags=re.M)
    if n != 1:
        raise PatchAnchorMissing(patch_id, file)
    return new


def _eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


# --- server-const -----------------------------------------------------------
def _server_const(text: str, cfg: TukConfig) -> str:
    f = "libs/hbb_common/src/config.rs"
    text = _sub_once(
        "server-const", f, text,
        r'^(pub const RENDEZVOUS_SERVERS: &\[&str\] = )&\["rs-ny\.rustdesk\.com"\];',
        lambda m: f'{m.group(1)}&["{cfg.server}"];',
    )
    return _sub_once(
        "server-const", f, text,
        r'^(pub const RS_PUB_KEY: &str = )"[^"]*";',
        lambda m: f'{m.group(1)}"{cfg.key}";',
    )


# --- allow-unsigned-custom (from rdgen allowCustom.py) ----------------------
def _allow_unsigned_custom(text: str, cfg: TukConfig) -> str:
    f = "src/common.rs"
    lines = text.splitlines(keepends=True)
    start_phrase = 'const KEY: &str = "5Qbwsde3unUcJBtrx9ZkvUmwFNoExHzpryHuPUdqlWM=";'
    idxs = [i for i, l in enumerate(lines) if l.strip() == start_phrase]
    if len(idxs) != 1:
        raise PatchAnchorMissing("allow-unsigned-custom", f)
    s = idxs[0]
    block = "".join(lines[s:s + 9])  # KEY line + the 8 following lines
    if "get_rs_pk" not in block or "sign::verify" not in block:
        raise PatchAnchorMissing("allow-unsigned-custom", f)
    return "".join(lines[:s] + lines[s + 9:])


# --- custom-txt-rename (rdgen renames in common.rs only; we do windows.rs too,
# whose staged-install path copies custom.txt and then calls load_custom_client)
def _rename_custom_txt(rel: str) -> Edit:
    def edit(text: str, cfg: TukConfig) -> str:
        if "custom.txt" not in text:
            raise PatchAnchorMissing("custom-txt-rename", rel)
        return text.replace("custom.txt", "custom_.txt")
    return edit


# --- no-update-notif --------------------------------------------------------
def _no_update_notif(text: str, cfg: TukConfig) -> str:
    return _sub_once(
        "no-update-notif", "flutter/lib/desktop/pages/desktop_home_page.dart", text,
        r"updateUrl\.isNotEmpty(?= &&)", lambda m: "false",
    )


# --- no-setup-server-tip (same change as removeSetupServerTip.diff) ---------
def _no_setup_server_tip(text: str, cfg: TukConfig) -> str:
    return _sub_once(
        "no-setup-server-tip", "flutter/lib/desktop/pages/connection_page.dart", text,
        r"^([ \t]*)(if \(!isIncomingOnly\) setupServerWidget\(\),)",
        lambda m: f"{m.group(1)}//{m.group(2)}",
    )


# --- product-strings --------------------------------------------------------
def _cargo(rel: str) -> Edit:
    def edit(text: str, cfg: TukConfig) -> str:
        for key, old in (
            ("description", "RustDesk Remote Desktop"),
            ("ProductName", "RustDesk"),
            ("FileDescription", "RustDesk Remote Desktop"),
        ):
            text = _sub_once(
                "product-strings", rel, text,
                rf'^({key} = )"{re.escape(old)}"',
                lambda m: f'{m.group(1)}"{cfg.display_name}"',
            )
        return text
    return edit


def _runner_rc(text: str, cfg: TukConfig) -> str:
    f = "flutter/windows/runner/Runner.rc"
    for key, old in (("FileDescription", "RustDesk Remote Desktop"), ("ProductName", "RustDesk")):
        text = _sub_once(
            "product-strings", f, text,
            rf'^(\s*VALUE "{key}", )"{re.escape(old)}"',
            lambda m: f'{m.group(1)}"{cfg.display_name}"',
        )
    return text


def _info_plist(text: str, cfg: TukConfig) -> str:
    f = "flutter/macos/Runner/Info.plist"
    eol = _eol(text)
    name = escape(cfg.display_name)
    text = _sub_once(
        "product-strings", f, text,
        r"(<key>CFBundleName</key>\s*)<string>[^<]*</string>",
        lambda m: (
            f"{m.group(1)}<string>{name}</string>{eol}"
            f"\t<key>CFBundleDisplayName</key>{eol}\t<string>{name}</string>"
        ),
    )
    return _sub_once(
        "product-strings", f, text,
        r"(<key>CFBundleIdentifier</key>\s*)<string>[^<]*</string>",
        lambda m: f"{m.group(1)}<string>{escape(cfg.bundle_id)}</string>",
    )


# --- window-title: user-visible name only; APP_NAME stays internal_app_name --
def _dart_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False).replace("$", "\\$")


def _rs_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def _window_title_common(text: str, cfg: TukConfig) -> str:
    return _sub_once(
        "window-title", "flutter/lib/common.dart", text,
        r"^(String getWindowName\(\{WindowType\? overrideType\}\) \{\s*final name = )bind\.mainGetAppNameSync\(\);",
        lambda m: f"{m.group(1)}{_dart_str(cfg.display_name)};",
    )


def _window_title_main(text: str, cfg: TukConfig) -> str:
    return _sub_once(
        "window-title", "flutter/lib/main.dart", text,
        r"(Web Client V2 \(Preview\)'\s*:\s*)bind\.mainGetAppNameSync\(\),",
        lambda m: f"{m.group(1)}{_dart_str(cfg.display_name)},",
    )


def _window_title_tabbar(text: str, cfg: TukConfig) -> str:
    return _sub_once(
        "window-title", "flutter/lib/desktop/widgets/tabbar_widget.dart", text,
        r'const Text\((\s*)"RustDesk",',
        lambda m: f"Text({m.group(1)}{_dart_str(cfg.display_name)},",
    )


def _window_title_tray(text: str, cfg: TukConfig) -> str:
    f = "src/tray.rs"
    start = text.find("let tooltip = |count: usize| {")
    end = text.find("};", start) if start >= 0 else -1
    if start < 0 or end < 0:
        raise PatchAnchorMissing("window-title", f)
    block = text[start:end]
    if block.count("crate::get_app_name(),") != 2:
        raise PatchAnchorMissing("window-title", f)
    block = block.replace("crate::get_app_name(),", _rs_str(cfg.display_name) + ",")
    return text[:start] + block + text[end:]


def _cpp_wstr(s: str) -> str:
    out = []
    for ch in s:
        if ch in '\\"':
            out.append("\\" + ch)
        elif 0x20 <= ord(ch) < 0x7F and ch != "?":
            out.append(ch)
        else:
            u = ch.encode("utf-16-le")
            out.extend(
                r"\u%04X" % int.from_bytes(u[i:i + 2], "little") for i in range(0, len(u), 2)
            )
    return 'L"' + "".join(out) + '"'


def _window_title_main_cpp(text: str, cfg: TukConfig) -> str:
    # The runner window is created with this title and found by it
    # (single-instance check, URI dispatch), so both must agree. Rust side:
    # core_main.rs send_message_to_hnwd.
    f = "flutter/windows/runner/main.cpp"
    eol = _eol(text)
    text = _sub_once(
        "window-title", f, text,
        r"^([ \t]*)// Uri links dispatch(?=\r?$)",
        lambda m: (
            f"{m.group(1)}const std::wstring window_app_name = {_cpp_wstr(cfg.display_name)};{eol}"
            f"{m.group(1)}// Uri links dispatch"
        ),
    )
    text = _sub_once(
        "window-title", f, text,
        r"(::FindWindowW\(getWindowClassName\(\), )app_name\.c_str\(\)\)",
        lambda m: f"{m.group(1)}window_app_name.c_str())",
    )
    text = _sub_once(
        "window-title", f, text,
        r'(window_title = )app_name( \+ L" - Connection Manager";)',
        lambda m: f"{m.group(1)}window_app_name{m.group(2)}",
    )
    text = _sub_once(
        "window-title", f, text,
        r'(window_title = )app_name( \+ L" - Install";)',
        lambda m: f"{m.group(1)}window_app_name{m.group(2)}",
    )
    return _sub_once(
        "window-title", f, text,
        r"(\} else \{\s*window_title = )app_name;",
        lambda m: f"{m.group(1)}window_app_name;",
    )


def _window_title_core_main(text: str, cfg: TukConfig) -> str:
    return _sub_once(
        "window-title", "src/core_main.rs", text,
        r"(send_message_to_hnwd\(\s*&crate::platform::FLUTTER_RUNNER_WIN32_WINDOW_CLASS,\s*)&crate::get_app_name\(\),",
        lambda m: f"{m.group(1)}{_rs_str(cfg.display_name)},",
    )


SLASH = "// {m}"
TARGETS = [
    Target("server-const", "libs/hbb_common/src/config.rs", SLASH, _server_const),
    Target("allow-unsigned-custom", "src/common.rs", SLASH, _allow_unsigned_custom),
    Target("custom-txt-rename", "src/common.rs", SLASH, _rename_custom_txt("src/common.rs")),
    Target("custom-txt-rename", "src/platform/windows.rs", SLASH, _rename_custom_txt("src/platform/windows.rs")),
    Target("no-update-notif", "flutter/lib/desktop/pages/desktop_home_page.dart", SLASH, _no_update_notif),
    Target("no-setup-server-tip", "flutter/lib/desktop/pages/connection_page.dart", SLASH, _no_setup_server_tip),
    Target("product-strings", "Cargo.toml", "# {m}", _cargo("Cargo.toml")),
    Target("product-strings", "libs/portable/Cargo.toml", "# {m}", _cargo("libs/portable/Cargo.toml")),
    Target("product-strings", "flutter/windows/runner/Runner.rc", SLASH, _runner_rc),
    Target("product-strings", "flutter/macos/Runner/Info.plist", "<!-- {m} -->", _info_plist),
    Target("window-title", "flutter/lib/common.dart", SLASH, _window_title_common),
    Target("window-title", "flutter/lib/main.dart", SLASH, _window_title_main),
    Target("window-title", "flutter/lib/desktop/widgets/tabbar_widget.dart", SLASH, _window_title_tabbar),
    Target("window-title", "src/tray.rs", SLASH, _window_title_tray),
    Target("window-title", "flutter/windows/runner/main.cpp", SLASH, _window_title_main_cpp),
    Target("window-title", "src/core_main.rs", SLASH, _window_title_core_main),
]


# --- icons ------------------------------------------------------------------
# upstream path -> (w, h) of the generated image, "ico" (multi-size) or "icns".
# For the svg the size is its viewBox. Sources live in tuk/icons/<same path>,
# produced by tuk/make_icons.py. Binary files bypass the text pipeline.
ICON_TARGETS: dict[str, tuple[int, int] | str] = {
    "res/icon.png": (1024, 1024),
    "res/mac-icon.png": (1024, 1024),
    "res/icon.ico": "ico",
    "res/tray-icon.ico": (32, 32),
    "flutter/windows/runner/resources/app_icon.ico": "ico",
    "flutter/macos/Runner/AppIcon.icns": "icns",
    "flutter/assets/icon.png": (48, 48),
    "flutter/assets/icon.ico": "ico",
    "flutter/assets/icon.svg": (256, 256),
    "flutter/assets/logo.png": (120, 120),
}
# targets that do not exist upstream at 1.5.3 (rdgen creates them too)
NEW_ICON_FILES = frozenset(
    {"flutter/assets/icon.png", "flutter/assets/icon.ico", "flutter/assets/logo.png"}
)
ICONS_DIR = Path(__file__).resolve().parent / "icons"


def _plan_icons(repo_root: Path) -> list[tuple[Path, bytes]]:
    """Check every source and destination; return the copies to perform."""
    plan = []
    for rel in ICON_TARGETS:
        src = ICONS_DIR / rel
        dest = repo_root / rel
        ok = dest.parent.is_dir() if rel in NEW_ICON_FILES else dest.is_file()
        if not ok or not src.is_file():
            raise PatchAnchorMissing("icons", rel)
        data = src.read_bytes()
        if not dest.is_file() or dest.read_bytes() != data:
            plan.append((dest, data))
    return plan


def apply(repo_root: Path, cfg: TukConfig) -> list[str]:
    """Apply all patches transactionally; return ids newly applied."""
    repo_root = Path(repo_root)
    icon_plan = _plan_icons(repo_root)
    pending: dict[str, str] = {}
    applied: list[str] = []
    for t in TARGETS:
        path = repo_root / t.file
        if not path.is_file():
            raise PatchAnchorMissing(t.patch_id, t.file)
        text = pending.get(t.file)
        if text is None:
            with open(path, "r", encoding="utf-8", newline="") as fh:
                text = fh.read()
        marker = f"TUK-PATCH:{t.patch_id}"
        if marker in text:
            continue
        text = t.edit(text, cfg)
        eol = _eol(text)
        if not text.endswith(("\n", "\r")):
            text += eol
        text += t.comment.format(m=marker) + eol
        pending[t.file] = text
        if t.patch_id not in applied:
            applied.append(t.patch_id)
    for rel, text in pending.items():
        with open(repo_root / rel, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    for dest, data in icon_plan:
        dest.write_bytes(data)
    if icon_plan:
        applied.append("icons")
    return applied


def load_config(path: Path) -> TukConfig:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FileNotFoundError(f"config file not found: {path}") from None
    except json.JSONDecodeError as e:
        raise ValueError(f"{path}: invalid JSON: {e}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    flds = fields(TukConfig)
    names = {f.name for f in flds}
    for k in data:
        if k not in names:
            raise ValueError(f"{path}: unknown config key '{k}'")
    for f in flds:
        if f.name not in data and f.default_factory is MISSING and f.default is MISSING:
            raise ValueError(f"{path}: missing config key '{f.name}'")
    cfg = TukConfig(**data)
    if cfg.internal_app_name == "CHANGE-ME":
        raise ValueError(f"{path}: internal_app_name is still the placeholder CHANGE-ME")
    return cfg


def build_custom_txt(cfg: TukConfig) -> str:
    """Content of custom_.txt: base64 (standard, padded) of compact JSON.

    Matches read_custom_client in src/common.rs once allow-unsigned-custom has
    removed the signature check: decode64 (base64::decode) then serde_json.
    """
    override = {
        "custom-rendezvous-server": cfg.server,
        "relay-server": cfg.server,
        "key": cfg.key,
        **cfg.override_settings,
    }
    data: dict = {
        "app-name": cfg.internal_app_name,
        "conn-type": "incoming",
        "override-settings": override,
    }
    if cfg.default_settings:
        data["default-settings"] = dict(cfg.default_settings)
    raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=str(here.parent))
    ap.add_argument("--config", default=str(here / "config.json"))
    ap.add_argument("--write-custom", metavar="PATH",
                    help="write custom_.txt to PATH and exit, without applying patches")
    args = ap.parse_args(argv)
    try:
        cfg = load_config(Path(args.config))
        if args.write_custom:
            with open(args.write_custom, "w", encoding="utf-8", newline="") as fh:
                fh.write(build_custom_txt(cfg))
            print(f"wrote {args.write_custom}")
            return 0
        applied = apply(Path(args.repo), cfg)
    except (PatchAnchorMissing, ValueError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print("applied: " + (", ".join(applied) if applied else "nothing (already patched)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
