"""Platform upload adapters for YouTube Shorts, Instagram Reels, and X (Twitter)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from ai_video_studio.projects.service import ProjectError


@dataclass(frozen=True)
class PublishPayload:
    """Normalized media + metadata payload for platform upload."""

    channel_id: str
    platform: str
    media_path: Path
    title: str
    description: str
    hashtags: tuple[str, ...]
    privacy: str = "private"
    bandwidth_cap_mbps: float = 6.0


@dataclass(frozen=True)
class PublishResult:
    """Result from a platform upload attempt."""

    platform: str
    channel_id: str
    remote_id: str
    remote_url: str
    privacy: str
    status: str  # "uploaded_private" | "draft" | "published"


class PlatformAdapter(Protocol):
    platform_name: str

    def check_credentials(self, channel_id: str) -> tuple[bool, str]: ...
    def upload(self, payload: PublishPayload) -> PublishResult: ...


class YouTubeShortsAdapter:
    """YouTube Data API v3 adapter (always PRIVATE first; detects 7-day Testing invalid_grant)."""

    platform_name = "youtube_shorts"

    def __init__(self, credentials_root: Path = Path("workspaces/credentials")) -> None:
        self.credentials_root = credentials_root

    def _token_path(self, channel_id: str) -> Path:
        return self.credentials_root / channel_id / "youtube_token.json"

    def check_credentials(self, channel_id: str) -> tuple[bool, str]:
        client_json = self.credentials_root / channel_id / "youtube_client.json"
        token_json = self._token_path(channel_id)
        if not client_json.is_file():
            return (False, f"Missing {client_json}. Download OAuth Desktop JSON from Google Cloud Console.")
        if not token_json.is_file():
            return (False, f"Not logged in for '{channel_id}'. Run YouTube OAuth login.")
        try:
            data = json.loads(token_json.read_text(encoding="utf-8"))
            if data.get("error") == "invalid_grant":
                return (False, "YouTube login expired (invalid_grant after 7 days in Testing mode). Re-authenticate.")
        except json.JSONDecodeError:
            return (False, f"Corrupted token file: {token_json}")
        return (True, "YouTube OAuth ready")

    def upload(self, payload: PublishPayload) -> PublishResult:
        ok, detail = self.check_credentials(payload.channel_id)
        if not ok:
            raise ProjectError(detail)
        if not payload.media_path.is_file():
            raise ProjectError(f"Media file missing: {payload.media_path}")
        try:
            from googleapiclient.discovery import build  # type: ignore[import-not-found]
            from googleapiclient.http import MediaFileUpload  # type: ignore[import-not-found]
            from google.oauth2.credentials import Credentials  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ProjectError(
                "google-api-python-client / google-auth-oauthlib not installed in .venv."
            ) from exc

        creds = Credentials.from_authorized_user_file(str(self._token_path(payload.channel_id)))
        youtube = build("youtube", "v3", credentials=creds)
        tags = [h.lstrip("#") for h in payload.hashtags]
        body = {
            "snippet": {
                "title": payload.title[:100],
                "description": payload.description,
                "tags": tags,
                "categoryId": "20",
            },
            "status": {
                "privacyStatus": "private" if payload.privacy not in {"private", "unlisted"} else payload.privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
        chunk_bytes = max(256 * 1024, int(payload.bandwidth_cap_mbps * 125_000))
        media = MediaFileUpload(str(payload.media_path), chunksize=chunk_bytes, resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            _, response = request.next_chunk()
        video_id = str(response.get("id", ""))
        return PublishResult(
            platform=self.platform_name,
            channel_id=payload.channel_id,
            remote_id=video_id,
            remote_url=f"https://studio.youtube.com/video/{video_id}/edit",
            privacy=body["status"]["privacyStatus"],
            status="uploaded_private",
        )


class InstagramReelsAdapter:
    """Instagram Graph API Reels adapter (uses per-channel env token)."""

    platform_name = "instagram_reels"

    def _env_key(self, channel_id: str) -> str:
        return f"IG_ACCESS_TOKEN_{channel_id.upper()}"

    def check_credentials(self, channel_id: str) -> tuple[bool, str]:
        env_name = self._env_key(channel_id)
        if not os.environ.get(env_name, "").strip() and not os.environ.get("IG_ACCESS_TOKEN", "").strip():
            return (False, f"Set {env_name} (or IG_ACCESS_TOKEN) in .env for Instagram Reels publishing.")
        return (True, "Instagram Graph token configured")

    def upload(self, payload: PublishPayload) -> PublishResult:
        ok, detail = self.check_credentials(payload.channel_id)
        if not ok:
            raise ProjectError(detail)
        if not payload.media_path.is_file():
            raise ProjectError(f"Media file missing: {payload.media_path}")
        raise ProjectError(
            "Instagram Graph API requires a publicly reachable HTTPS media_url container; configure a public staging URL or upload bridge."
        )


class XVideoAdapter:
    """X (Twitter) v2 chunked media upload + post adapter."""

    platform_name = "x"

    def check_credentials(self, channel_id: str) -> tuple[bool, str]:
        env_name = f"X_BEARER_TOKEN_{channel_id.upper()}"
        if not os.environ.get(env_name, "").strip() and not os.environ.get("X_BEARER_TOKEN", "").strip():
            return (False, f"Set {env_name} (or X_BEARER_TOKEN) in .env for X video publishing.")
        return (True, "X API credentials configured")

    def upload(self, payload: PublishPayload) -> PublishResult:
        ok, detail = self.check_credentials(payload.channel_id)
        if not ok:
            raise ProjectError(detail)
        if not payload.media_path.is_file():
            raise ProjectError(f"Media file missing: {payload.media_path}")
        raise ProjectError("X chunked media upload requires OAuth 1.0a user context (X_API_KEY / X_ACCESS_TOKEN) in .env.")


def get_adapter(platform: str) -> PlatformAdapter:
    adapters: dict[str, PlatformAdapter] = {
        "youtube_shorts": YouTubeShortsAdapter(),
        "youtube_long": YouTubeShortsAdapter(),
        "instagram_reels": InstagramReelsAdapter(),
        "x": XVideoAdapter(),
    }
    adapter = adapters.get(platform)
    if adapter is None:
        raise ProjectError(f"Unsupported publishing platform: {platform}")
    return adapter
