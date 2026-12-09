"""Тести працюють з тимчасовою базою, а не з data/ користувача."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="minescope-test-")
os.environ["MINESCOPE_DATA"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from minescope import config, db, niches  # noqa: E402

db.init()


@pytest.fixture
def niche():
    """Тимчасово перемикає активну нішу: `niche("roblox")`. Після тесту повертає Minecraft."""
    def use(key, custom=None):
        values = {"niche": key}
        if custom is not None:
            values["custom_niche"] = custom
        config.save_settings(values)
        return niches.active()
    yield use
    config.save_settings({"niche": niches.DEFAULT_NICHE, "custom_niche": {}})
