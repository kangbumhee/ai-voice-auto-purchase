"""
플러그인 자동 디스커버리 및 로드.
plugins/ 폴더의 모든 .py 파일을 자동으로 import.
"""
import importlib
import sys
from pathlib import Path

from config import ts

_loaded: dict[str, object] = {}


def load_all() -> dict[str, object]:
    """plugins/ 폴더의 모든 플러그인 로드."""
    plugin_dir = Path(__file__).parent
    for f in sorted(plugin_dir.glob("*.py")):
        if f.name.startswith("_"):
            continue
        name = f.stem
        if name not in _loaded:
            try:
                mod = importlib.import_module(f"plugins.{name}")
                _loaded[name] = mod
                print(f"  [{ts()}] [plugin] '{name}' 로드됨")
            except Exception as e:
                print(f"  [{ts()}] [plugin] '{name}' 로드 실패: {e}")
    return _loaded


def reload_plugin(name: str) -> object | None:
    """특정 플러그인 리로드."""
    try:
        mod_name = f"plugins.{name}"
        if mod_name in sys.modules:
            mod = importlib.reload(sys.modules[mod_name])
        else:
            mod = importlib.import_module(mod_name)
        _loaded[name] = mod
        print(f"  [{ts()}] [plugin] '{name}' 리로드됨")
        return mod
    except Exception as e:
        print(f"  [{ts()}] [plugin] '{name}' 리로드 실패: {e}")
        return None


def get_all() -> dict[str, object]:
    return _loaded


def get(name: str) -> object | None:
    return _loaded.get(name)
