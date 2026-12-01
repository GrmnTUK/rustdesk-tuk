import base64
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tuk"))

from apply_tuk import (  # noqa: E402
    ICON_TARGETS,
    NEW_ICON_FILES,
    PatchAnchorMissing,
    TukConfig,
    apply,
)

ICONS = REPO / "tuk" / "icons"
SRC = Path(os.environ.get("RUSTDESK_SRC", REPO))
ICO_SIZES = {16, 32, 48, 256}


def ico_sizes(path):
    with Image.open(path) as im:
        return set(w for w, _ in im.info["sizes"])


def test_every_target_generated():
    assert ICON_TARGETS
    for rel, spec in ICON_TARGETS.items():
        f = ICONS / rel
        assert f.is_file(), f"missing generated icon {rel}"
        if spec == "ico":
            assert ICO_SIZES <= ico_sizes(f), rel
        elif spec == "icns":
            with Image.open(f) as im:
                assert im.format == "ICNS"
                assert {16, 32, 128, 256, 512} <= {s[0] for s in im.info["sizes"]}
        elif rel.endswith(".svg"):
            text = f.read_text(encoding="utf-8")
            m = re.search(r'viewBox="0 0 (\d+) (\d+)"', text)
            assert m and (int(m.group(1)), int(m.group(2))) == spec, rel
            b64 = re.search(r'href="data:image/png;base64,([^"]+)"', text)
            assert b64, f"{rel} must embed the png"
            assert base64.b64decode(b64.group(1)).startswith(b"\x89PNG")
        else:
            with Image.open(f) as im:
                assert im.size == spec, rel
                if rel.endswith(".ico"):
                    assert max(w for w, _ in im.info["sizes"]) == spec[0]


def test_targets_exist_upstream():
    for rel in ICON_TARGETS:
        dest = SRC / rel
        if rel in NEW_ICON_FILES:
            assert dest.parent.is_dir(), f"parent of new file missing: {rel}"
        else:
            assert dest.is_file(), f"upstream file missing: {rel}"
    assert NEW_ICON_FILES <= set(ICON_TARGETS)


def test_icons_not_gitignored():
    out = subprocess.run(
        ["git", "check-ignore", "-q", "tuk/icons/res/icon.png"],
        cwd=REPO, capture_output=True, text=True,
    )
    assert out.returncode == 1  # 1 = not ignored


@pytest.fixture
def cfg():
    return TukConfig("1.2.3.4", "k", "i", "TUK Soporte", "com.test.app")


@pytest.fixture
def tree(tmp_path):
    from test_apply_tuk import TOUCHED

    for rel in TOUCHED:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / rel, dst)
    for rel in ICON_TARGETS:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel not in NEW_ICON_FILES:
            dst.write_bytes(b"upstream")
    return tmp_path


def test_icons_patch_copies_bytes_and_is_idempotent(tree, cfg):
    assert "icons" in apply(tree, cfg)
    for rel in ICON_TARGETS:
        assert (tree / rel).read_bytes() == (ICONS / rel).read_bytes(), rel
    assert apply(tree, cfg) == []


def test_icons_patch_missing_destination_leaves_tree_untouched(tree, cfg):
    victim = next(r for r in ICON_TARGETS if r not in NEW_ICON_FILES)
    (tree / victim).unlink()
    before = {p: p.read_bytes() for p in tree.rglob("*") if p.is_file()}
    with pytest.raises(PatchAnchorMissing) as exc:
        apply(tree, cfg)
    assert (exc.value.patch_id, exc.value.file) == ("icons", victim)
    assert {p: p.read_bytes() for p in tree.rglob("*") if p.is_file()} == before
