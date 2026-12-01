import base64
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tuk"))

from apply_tuk import TukConfig, build_custom_txt, load_config, main  # noqa: E402

SRC = Path(os.environ.get("RUSTDESK_SRC", REPO))
CONFIG = REPO / "tuk" / "config.json"


@pytest.fixture
def cfg():
    return load_config(CONFIG)


def decoded(cfg):
    return json.loads(base64.b64decode(build_custom_txt(cfg)))


def test_real_config_values(cfg):
    assert cfg.server == "116.203.142.108"
    assert cfg.internal_app_name == "RustDesk"
    assert cfg.display_name == "TUK Soporte"
    assert cfg.bundle_id == "com.carriez.rustdesk"


def test_custom_txt_roundtrip(cfg):
    d = decoded(cfg)
    assert d["app-name"] == cfg.internal_app_name
    assert d["conn-type"] == "incoming"
    assert d["override-settings"]["key"] == cfg.key
    assert d["override-settings"]["custom-rendezvous-server"] == cfg.server
    assert "disable-installation" not in d


def test_custom_txt_is_compact_and_unpadded_newline(cfg):
    raw = build_custom_txt(cfg)
    assert raw == raw.strip() and "\n" not in raw
    inner = base64.b64decode(raw).decode()
    assert " " not in inner.replace("TUK Soporte", "")


def test_custom_txt_has_no_password(cfg):
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)

    bad = [k for k in keys(decoded(cfg)) if "password" in k.lower() and k != "verification-method"]
    assert bad == []


def test_override_keys_exist_upstream(cfg):
    corpus = ""
    for rel in ("libs/hbb_common/src/config.rs", "flutter/lib/consts.dart"):
        corpus += (SRC / rel).read_text(encoding="utf-8")
    for p in (SRC / "src").rglob("*.rs"):
        corpus += p.read_text(encoding="utf-8", errors="ignore")
    for k in cfg.override_settings:
        assert f'"{k}"' in corpus, k


def test_config_rejects_placeholder(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"server": "s", "key": "k", "internal_app_name": "CHANGE-ME",
                             "display_name": "d", "bundle_id": "b"}))
    with pytest.raises(ValueError, match="internal_app_name"):
        load_config(p)


def test_config_missing_key_names_it(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"server": "s"}))
    with pytest.raises(ValueError, match="key"):
        load_config(p)


def test_config_unknown_key_names_it(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"server": "s", "key": "k", "internal_app_name": "a",
                             "display_name": "d", "bundle_id": "b", "bogus": 1}))
    with pytest.raises(ValueError, match="bogus"):
        load_config(p)


def test_main_missing_config_exit_1(tmp_path, capsys):
    assert main(["--config", str(tmp_path / "nope.json"), "--repo", str(tmp_path)]) == 1
    assert "nope.json" in capsys.readouterr().err


def test_write_custom_cli(tmp_path, cfg):
    out = tmp_path / "custom_.txt"
    assert main(["--write-custom", str(out), "--repo", str(tmp_path / "empty")]) == 0
    assert out.read_bytes() == build_custom_txt(cfg).encode()
