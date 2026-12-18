"""Multi-source trend radar and per-channel idea queue."""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from meldcut.brain.service import BrainService, DEFAULT_BRAIN_ROOT
from meldcut.channels.registry import CHANNEL_ID_PATTERN
from meldcut.projects.service import ProjectError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".radar-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass(frozen=True)
class IdeaCandidate:
    """One discovered or imported topic idea scored against a Page Brain."""

    idea_id: str
    channel_id: str
    title: str
    source_type: str  # "youtube" | "google_news_rss" | "reddit" | "manual_import"
    source_urls: tuple[str, ...] = ()
    summary: str = ""
    trend_score: float = 5.0
    fit_score: float = 5.0
    combined_score: float = 5.0
    status: str = "queued"  # "queued" | "accepted" | "rejected" | "used"
    created_at: str = ""


def _score_idea(title: str, summary: str, *, base_trend: float, brain_keywords: set[str], avoid_keywords: set[str]) -> tuple[float, float, float]:
    tokens = {w.strip(".,!?:;\"'()[]").lower() for w in f"{title} {summary}".split() if len(w) > 2}
    overlap = len(tokens & brain_keywords)
    avoid_hits = len(tokens & avoid_keywords)
    fit = min(10.0, max(1.0, 5.0 + overlap * 1.2 - avoid_hits * 2.5))
    trend = min(10.0, max(1.0, base_trend))
    combined = round((trend * 0.45) + (fit * 0.55), 2)
    return (round(trend, 2), round(fit, 2), combined)


def fetch_google_news_rss(query: str, *, limit: int = 10, timeout: int = 10) -> list[dict[str, Any]]:
    """Fetch public Google News RSS items for a search query."""
    encoded = urllib.parse.quote_plus(query.strip() or "AI technology")
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    req = urllib.request.Request(url, headers={"User-Agent": "MeldCut/0.2"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    items: list[dict[str, Any]] = []
    for item in root.findall("./channel/item")[:limit]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if title:
            items.append({"title": title, "url": link, "source_type": "google_news_rss", "trend_score": 7.0})
    return items


def fetch_reddit_feed(subreddit: str, *, limit: int = 10, timeout: int = 10) -> list[dict[str, Any]]:
    """Fetch hot posts from a public subreddit JSON feed."""
    clean_sub = subreddit.strip().lstrip("r/")
    if not clean_sub or "/" in clean_sub:
        raise ProjectError(f"Invalid subreddit name: {subreddit}")
    url = f"https://www.reddit.com/r/{urllib.parse.quote(clean_sub)}/hot.json?limit={int(limit)}"
    req = urllib.request.Request(url, headers={"User-Agent": "MeldCut/0.2"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    items: list[dict[str, Any]] = []
    for child in data.get("data", {}).get("children", []):
        post = child.get("data", {})
        title = str(post.get("title", "")).strip()
        permalink = str(post.get("permalink", "")).strip()
        score = float(post.get("score", 0))
        if title:
            items.append(
                {
                    "title": title,
                    "url": f"https://www.reddit.com{permalink}" if permalink else "",
                    "source_type": "reddit",
                    "trend_score": min(10.0, 5.5 + (score / 1000.0)),
                }
            )
    return items


def fetch_youtube_search(query: str, *, channel_id: str = "default", limit: int = 10, credentials_root: Path = Path("workspaces/credentials")) -> list[dict[str, Any]]:
    """Search YouTube Data API v3 using an authorized channel's OAuth token."""
    token_path = credentials_root / channel_id / "youtube_token.json"
    if not token_path.is_file():
        return []
    from google.oauth2.credentials import Credentials  # type: ignore[import-not-found]
    from googleapiclient.discovery import build  # type: ignore[import-not-found]

    creds = Credentials.from_authorized_user_file(str(token_path))
    yt = build("youtube", "v3", credentials=creds)
    resp = yt.search().list(part="snippet", q=query, type="video", order="viewCount", maxResults=limit).execute()
    items: list[dict[str, Any]] = []
    for entry in resp.get("items", []):
        vid = entry.get("id", {}).get("videoId", "")
        snippet = entry.get("snippet", {})
        title = str(snippet.get("title", "")).strip()
        if title and vid:
            items.append(
                {
                    "title": title,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "summary": str(snippet.get("description", ""))[:200],
                    "source_type": "youtube",
                    "trend_score": 7.5,
                }
            )
    return items


class TrendRadarService:
    """Collects, deduplicates, scores, and persists per-channel idea candidates."""

    def __init__(self, brain_root: Path = DEFAULT_BRAIN_ROOT) -> None:
        self.brain = BrainService(brain_root)
        self.ideas_dir = self.brain.root / "ideas"

    def _ideas_path(self, channel_id: str) -> Path:
        cid = channel_id.strip()
        if not CHANNEL_ID_PATTERN.match(cid):
            raise ProjectError(f"Invalid channel_id '{channel_id}'.")
        return self.ideas_dir / f"{cid}.json"

    def list_ideas(self, channel_id: str) -> list[IdeaCandidate]:
        path = self._ideas_path(channel_id)
        if not path.is_file():
            return []
        raw = json.loads(path.read_text(encoding="utf-8"))
        out: list[IdeaCandidate] = []
        for item in raw.get("ideas", []):
            out.append(
                IdeaCandidate(
                    idea_id=str(item["idea_id"]),
                    channel_id=str(item["channel_id"]),
                    title=str(item["title"]),
                    source_type=str(item.get("source_type", "manual_import")),
                    source_urls=tuple(item.get("source_urls", ())),
                    summary=str(item.get("summary", "")),
                    trend_score=float(item.get("trend_score", 5.0)),
                    fit_score=float(item.get("fit_score", 5.0)),
                    combined_score=float(item.get("combined_score", 5.0)),
                    status=str(item.get("status", "queued")),
                    created_at=str(item.get("created_at", "")),
                )
            )
        return sorted(out, key=lambda i: i.combined_score, reverse=True)

    def _save_ideas(self, channel_id: str, ideas: list[IdeaCandidate]) -> None:
        payload = {
            "channel_id": channel_id,
            "updated_at": _now(),
            "ideas": [{**asdict(i), "source_urls": list(i.source_urls)} for i in ideas],
        }
        _atomic_write_json(self._ideas_path(channel_id), payload)

    def ingest_items(self, channel_id: str, raw_items: list[dict[str, Any]]) -> list[IdeaCandidate]:
        """Deduplicate, score against PageBrain, and persist new idea candidates."""
        page = self.brain.load_page(channel_id)
        existing = self.list_ideas(channel_id)
        seen_titles = {t.strip().lower() for t in page.covered_topics} | {i.title.strip().lower() for i in existing}

        brain_words = {
            w.strip(".,!?:;").lower()
            for text in (page.niche, page.target_audience, *page.do_rules, *page.winning_hooks)
            for w in text.split()
            if len(w) > 2
        }
        avoid_words = {
            w.strip(".,!?:;").lower()
            for text in page.avoid_rules
            for w in text.split()
            if len(w) > 2
        }

        added: list[IdeaCandidate] = []
        for raw in raw_items:
            title = str(raw.get("title", "")).strip()
            if not title or title.lower() in seen_titles:
                continue
            seen_titles.add(title.lower())
            summary = str(raw.get("summary", "")).strip()
            url = str(raw.get("url", "")).strip()
            urls = tuple(raw.get("source_urls") or ([url] if url else []))
            trend, fit, combined = _score_idea(
                title,
                summary,
                base_trend=float(raw.get("trend_score", 6.0)),
                brain_keywords=brain_words,
                avoid_keywords=avoid_words,
            )
            added.append(
                IdeaCandidate(
                    idea_id=f"idea-{uuid4().hex[:8]}",
                    channel_id=page.channel_id,
                    title=title,
                    source_type=str(raw.get("source_type", "manual_import")),
                    source_urls=urls,
                    summary=summary,
                    trend_score=trend,
                    fit_score=fit,
                    combined_score=combined,
                    status="queued",
                    created_at=_now(),
                )
            )
        combined_list = sorted([*existing, *added], key=lambda i: i.combined_score, reverse=True)
        self._save_ideas(page.channel_id, combined_list)
        return added

    def import_csv_or_links(self, channel_id: str, *, csv_text: str = "", links: list[str] | None = None) -> list[IdeaCandidate]:
        """Import competitor Reel/X links or CSV rows (title,url,summary) into the idea queue."""
        raw_items: list[dict[str, Any]] = []
        if csv_text.strip():
            reader = csv.DictReader(io.StringIO(csv_text.strip()))
            for row in reader:
                if row.get("title"):
                    raw_items.append(
                        {
                            "title": row["title"],
                            "url": row.get("url", ""),
                            "summary": row.get("summary", ""),
                            "source_type": "manual_import",
                            "trend_score": 6.5,
                        }
                    )
        for link in links or []:
            clean = link.strip()
            if clean:
                raw_items.append({"title": clean, "url": clean, "source_type": "manual_import", "trend_score": 6.0})
        return self.ingest_items(channel_id, raw_items)

    def collect(
        self,
        channel_id: str,
        *,
        query: str = "",
        subreddit: str = "",
        include_youtube: bool = False,
        include_news: bool = True,
        limit: int = 10,
    ) -> list[IdeaCandidate]:
        """Run enabled collectors for a channel and persist scored ideas."""
        page = self.brain.load_page(channel_id)
        effective_query = query.strip() or page.niche or "AI video tools"
        raw: list[dict[str, Any]] = []
        if include_news:
            raw.extend(fetch_google_news_rss(effective_query, limit=limit))
        if subreddit.strip():
            raw.extend(fetch_reddit_feed(subreddit, limit=limit))
        if include_youtube:
            raw.extend(fetch_youtube_search(effective_query, channel_id=page.channel_id, limit=limit))
        return self.ingest_items(page.channel_id, raw)
