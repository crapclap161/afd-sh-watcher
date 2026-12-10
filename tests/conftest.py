import shutil
from pathlib import Path

import pytest

from monitor.config import AIConfig, Settings, SourceCfg, load_settings

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings() -> Settings:
    return load_settings(REPO)


@pytest.fixture
def root(tmp_path):
    shutil.copytree(REPO / "site", tmp_path / "site")
    return tmp_path


def src(id="s_off", kind="official", regional=True, adapter="rss") -> SourceCfg:
    return SourceCfg(id=id, name="Fiktive Quelle", kind=kind, discovery_url="https://quelle.test/", endpoint="https://quelle.test/f",
                     adapter=adapter, enabled=True, allowed_hosts=["quelle.test"], regional=regional)


def ai(**kw) -> AIConfig:
    return AIConfig(**kw)
