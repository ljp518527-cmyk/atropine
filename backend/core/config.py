"""OS-aware configuration and user data directory manager."""
from __future__ import annotations

import copy
import os
import platform
import threading
from pathlib import Path
from typing import Any, Dict, Optional
import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def resolve_user_data_dir() -> Path:
    """Return OS-standard user data directory (overrideable via ATROPINE_DATA_DIR)."""
    env_override = os.environ.get("ATROPINE_DATA_DIR")
    if env_override:
        base = Path(env_override).expanduser().resolve()
    else:
        system = platform.system()
        if system == "Darwin":
            base = Path.home() / "Library" / "Application Support" / "Atropine"
        elif system == "Windows":
            local_appdata = os.environ.get("LOCALAPPDATA")
            base = (Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local") / "Atropine"
        else:
            xdg = os.environ.get("XDG_DATA_HOME")
            base = (Path(xdg) if xdg else Path.home() / ".local" / "share") / "atropine"

    for sub in ("db", "logs", "reports", "artifacts", "run", "datasets"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class AppConfig:
    """Thread-safe configuration singleton."""

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self._lock = threading.RLock()
        self.data_dir: Path = data_dir or resolve_user_data_dir()
        self.default_config_path: Path = PROJECT_ROOT / "config" / "default.yaml"
        self.user_config_path: Path = self.data_dir / "user_config.yaml"
        self.scoring_default_path: Path = PROJECT_ROOT / "config" / "scoring_v1.yaml"
        self._data: Dict[str, Any] = {}
        self._demo_mode: bool = False
        self.reload()

    def reload(self) -> Dict[str, Any]:
        with self._lock:
            defaults: Dict[str, Any] = {}
            if self.default_config_path.exists():
                with open(self.default_config_path, "r", encoding="utf-8") as fh:
                    defaults = yaml.safe_load(fh) or {}

            user_cfg: Dict[str, Any] = {}
            if self.user_config_path.exists():
                with open(self.user_config_path, "r", encoding="utf-8") as fh:
                    user_cfg = yaml.safe_load(fh) or {}

            self._data = _deep_merge(defaults, user_cfg)
            if os.environ.get("OLLAMA_HOST"):
                self._data.setdefault("ollama", {})["host"] = os.environ["OLLAMA_HOST"]
            self._demo_mode = bool(self._data.get("demo", {}).get("enabled_by_default", False))
            return copy.deepcopy(self._data)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "db" / "atropine.db"

    @property
    def demo_mode(self) -> bool:
        with self._lock:
            return self._demo_mode

    def set_demo_mode(self, enabled: bool) -> None:
        with self._lock:
            self._demo_mode = bool(enabled)

    def get(self, section: str, key: Optional[str] = None, default: Any = None) -> Any:
        with self._lock:
            sec = self._data.get(section, {})
            if key is None:
                return copy.deepcopy(sec) if isinstance(sec, dict) else (sec if sec is not None else default)
            if isinstance(sec, dict):
                return sec.get(key, default)
            return default

    def update_user_settings(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            existing: Dict[str, Any] = {}
            if self.user_config_path.exists():
                with open(self.user_config_path, "r", encoding="utf-8") as fh:
                    existing = yaml.safe_load(fh) or {}
            merged_user = _deep_merge(existing, patch)
            with open(self.user_config_path, "w", encoding="utf-8") as fh:
                yaml.safe_dump(merged_user, fh, allow_unicode=True, sort_keys=False)
            self._data = _deep_merge(self._data, merged_user)
            return copy.deepcopy(self._data)

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            out = copy.deepcopy(self._data)
            out["data_dir"] = str(self.data_dir)
            out["db_path"] = str(self.db_path)
            out["demo_mode"] = self._demo_mode
            return out


_global_config: Optional[AppConfig] = None
_cfg_lock = threading.Lock()


def get_config() -> AppConfig:
    global _global_config
    with _cfg_lock:
        if _global_config is None:
            _global_config = AppConfig()
        return _global_config


def reset_config_for_tests(data_dir: Optional[Path] = None) -> AppConfig:
    global _global_config
    with _cfg_lock:
        _global_config = AppConfig(data_dir=data_dir)
        return _global_config
