"""OBS Studio WebSocket v5 adapter for Replay Buffer, mic levels, and facecam geometry."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from ai_video_studio.channels.registry import FacecamCrop
from ai_video_studio.projects.service import ProjectError


@dataclass(frozen=True)
class OBSConnectionConfig:
    """Connection settings for OBS WebSocket (password read from env)."""

    host: str = "127.0.0.1"
    port: int = 4455
    password_env: str = "OBS_PASSWORD"

    @classmethod
    def from_env(cls) -> "OBSConnectionConfig":
        return cls(
            host=os.environ.get("OBS_HOST", "127.0.0.1").strip() or "127.0.0.1",
            port=int(os.environ.get("OBS_PORT", "4455")),
            password_env="OBS_PASSWORD",
        )


class OBSClient:
    """Lightweight wrapper around obsws-python ReqClient."""

    def __init__(self, config: OBSConnectionConfig | None = None) -> None:
        self.config = config or OBSConnectionConfig.from_env()
        self._client: Any = None

    @property
    def connected(self) -> bool:
        return self._client is not None

    def connect(self) -> None:
        try:
            import obsws_python as obs  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ProjectError(
                "obsws-python is not installed. Run `.\\.venv\\Scripts\\pip.exe install obsws-python`."
            ) from exc
        password = os.environ.get(self.config.password_env, "")
        try:
            self._client = obs.ReqClient(
                host=self.config.host,
                port=self.config.port,
                password=password,
                timeout=5,
            )
        except Exception as exc:
            self._client = None
            raise ProjectError(
                f"Could not connect to OBS WebSocket at {self.config.host}:{self.config.port}: {exc}"
            ) from exc

    def ensure_replay_buffer(self) -> bool:
        """Start OBS Replay Buffer if it is not currently active. Returns True if restarted."""
        if not self._client:
            raise ProjectError("OBS is not connected.")
        status = self._client.get_replay_buffer_status()
        if not getattr(status, "output_active", False):
            self._client.start_replay_buffer()
            return True
        return False

    def save_replay_buffer(self) -> None:
        if not self._client:
            raise ProjectError("OBS is not connected.")
        self._client.save_replay_buffer()

    def list_inputs(self) -> list[str]:
        if not self._client:
            raise ProjectError("OBS is not connected.")
        resp = self._client.get_input_list()
        return [str(item.get("inputName", "")) for item in getattr(resp, "inputs", []) if item.get("inputName")]

    def get_facecam_geometry(self, scene_name: str, source_name: str) -> FacecamCrop:
        """Read the current [x, y, width, height] transform of a facecam source in OBS."""
        if not self._client:
            raise ProjectError("OBS is not connected.")
        item_resp = self._client.get_scene_item_id(scene_name, source_name)
        item_id = getattr(item_resp, "scene_item_id", None)
        if item_id is None:
            raise ProjectError(f"Facecam source '{source_name}' not found in OBS scene '{scene_name}'.")
        tf = self._client.get_scene_item_transform(scene_name, item_id).scene_item_transform
        return FacecamCrop(
            x=max(0, int(tf.get("positionX", 0))),
            y=max(0, int(tf.get("positionY", 0))),
            width=max(1, int(tf.get("width", tf.get("sourceWidth", 320)) * tf.get("scaleX", 1.0))),
            height=max(1, int(tf.get("height", tf.get("sourceHeight", 240)) * tf.get("scaleY", 1.0))),
        )
