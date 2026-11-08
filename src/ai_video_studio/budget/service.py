from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.projects.service import ProjectError

class BudgetService:
    def __init__(self, storage: ArtifactStorage | None = None) -> None: self.storage = storage or ArtifactStorage()
    def pricing(self, path: Path = Path("config/flow-pricing.json")) -> dict:
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc: raise ProjectError(f"Pricing registry does not exist: {path}") from exc
        except json.JSONDecodeError as exc: raise ProjectError(f"Invalid pricing registry: {exc.msg}") from exc
        if not isinstance(data, dict): raise ProjectError("Pricing registry must be a JSON object")
        return data
    def _budget_path(self, project: Path, root: Path) -> Path:
        p = self.storage.project_path(project, root); (p / "budget").mkdir(parents=True, exist_ok=True); return p
    def estimate(self, project: Path, root: Path = Path("workspaces/projects"), pricing_path: Path = Path("config/flow-pricing.json"), *, timing_basis: str = "estimated_script", duration_overrides: dict[str, float] | None = None, audio_sha256: str | None = None) -> dict:
        if timing_basis == "actual_audio" and not duration_overrides:
            raise ProjectError("Actual-audio budget estimates require verified audio timeline durations")
        p = self._budget_path(project, root)
        scene_candidates = [p / "scenes" / "scene-plan.json", *sorted((p / "scenes").glob("scene-plan-*.json"))]
        prompt_candidates = [p / "flow" / "prompts.json", *sorted((p / "flow").glob("prompts-*.json"))]
        scene_path = next((x for x in reversed(scene_candidates) if x.is_file()), scene_candidates[0])
        prompt_path = next((x for x in reversed(prompt_candidates) if x.is_file()), prompt_candidates[0])
        if not scene_path.is_file(): raise ProjectError("No scene plan found")
        scene = json.loads(scene_path.read_text(encoding="utf-8")); prompts = json.loads(prompt_path.read_text(encoding="utf-8")) if prompt_path.is_file() else {"prompts": []}
        entries = self.pricing(pricing_path).get("entries", []); strategy = self.pricing(pricing_path).get("quality_strategy", {})
        rows = []; base = 0.0; unavailable = False
        prompt_by_shot = {x.get("shot_id"): x for x in prompts.get("prompts", [])}
        for shot in scene.get("shots", []):
            if shot.get("asset_source") != "flow_generated": continue
            tier = shot.get("quality_tier"); defaults = strategy.get(tier, {})
            duration = (duration_overrides or {}).get(shot.get("shot_id"), shot.get("estimated_duration", 0))
            prompt = prompt_by_shot.get(shot.get("shot_id"), {}); model = prompt.get("model_or_generation_mode") or defaults.get("model"); resolution = prompt.get("requested_resolution") or defaults.get("resolution"); mode = defaults.get("generation_mode")
            entry = next((e for e in entries if e.get("model") == model and e.get("resolution") == resolution and (e.get("generation_mode") in (None, mode))), None)
            credits = None; status = "unavailable"
            if entry and entry.get("verification_status") == "verified":
                method = entry.get("pricing_model")
                if method == "per_second" and isinstance(entry.get("credits_per_second"), (int,float)):
                    credits = duration * entry["credits_per_second"] * entry.get("output_count", 1); status = "verified"
                elif method == "fixed_per_generation" and isinstance(entry.get("fixed_credits_per_generation"), (int,float)):
                    credits = entry["fixed_credits_per_generation"] * entry.get("output_count", 1); status = "verified"
                elif method == "duration_tier":
                    for tier_row in entry.get("duration_tiers", []):
                        if duration <= tier_row.get("max_seconds", 0): credits = tier_row.get("credits", 0) * entry.get("output_count", 1); status = "verified"; break
            if credits is None: unavailable = True
            else: base += credits
            rows.append({"shot_id": shot.get("shot_id"), "quality_tier": tier, "model": model, "resolution": resolution, "duration": duration, "estimated_credits": credits, "status": status})
        reserve_percent = float(self.pricing(pricing_path).get("retry_reserve_percent", 20)); reserve = base * reserve_percent / 100 if not unavailable else None
        return {"timing_basis":timing_basis, "estimate_status":"provisional_estimate" if timing_basis == "estimated_script" else "actual_audio_estimate", "audio_sha256":audio_sha256, "shots":rows, "generated_shot_count":len(rows), "base_generation_credits":base if not unavailable else None, "retry_reserve_percent":reserve_percent, "retry_reserve_credits":reserve, "total_estimated_credits":(base + reserve) if reserve is not None else None, "pricing_available":not unavailable}
    def show(self, project: Path, root: Path = Path("workspaces/projects")) -> dict: return self._read_json(self._budget_path(project, root) / "estimate.json", {})
    def report(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        estimate = self.estimate(project, root); p = self._budget_path(project, root)
        charges = self._read_json(p / "budget" / "charges.json", {"charges": []}).get("charges", [])
        actual = sum(float(row.get("actual_credits", 0)) for row in charges)
        estimate["actual_charged_credits"] = actual
        estimate["estimated_vs_actual"] = {"estimate": estimate.get("total_estimated_credits"), "actual": actual, "variance": (actual - estimate["total_estimated_credits"]) if estimate.get("total_estimated_credits") is not None else None}
        estimate["retry_reserve_used"] = sum(float(row.get("actual_credits", 0)) for row in charges if row.get("is_retry"))
        self._write(p / "estimate.json", estimate); return estimate
    def set_balance(self, alias: str, category: str, balance: float, *, balance_date: str | None = None, expiry_date: str | None = None, notes: str = "", path: Path = Path("workspaces/budget/accounts.json")) -> dict:
        if balance < 0 or not alias.strip(): raise ProjectError("Account alias and non-negative balance are required")
        data = self._read_json(path, {"accounts": []}); row = {"account_alias":alias,"credit_category":category,"current_balance":balance,"balance_date":balance_date or datetime.now(timezone.utc).date().isoformat(),"expiry_date":expiry_date,"notes":notes}
        accounts = data.setdefault("accounts", [])
        existing = next((item for item in accounts if item.get("account_alias") == alias and item.get("credit_category") == category), None)
        if existing is None:
            accounts.append(row)
        else:
            existing.setdefault("history", []).append({"balance": existing.get("current_balance"), "balance_date": existing.get("balance_date")})
            existing.update(row)
            row = existing
        self._write(path, data); return row
    def record_charge(self, project: Path, shot_id: str, actual: float, *, attempt_id: str | None = None, account_alias: str | None = None, source: str = "manual_flow_interface", notes: str = "", is_retry: bool = False, root: Path = Path("workspaces/projects")) -> dict:
        if actual < 0: raise ProjectError("actual credits must be non-negative")
        p = self._budget_path(project, root); path = p / "budget" / "charges.json"; data = self._read_json(path, {"charges": []})
        if attempt_id and any(x.get("attempt_id") == attempt_id and x.get("charge_confirmation_source") == source for x in data["charges"]): raise ProjectError("Duplicate charge entry for this attempt and confirmation source")
        row = {"charge_id":str(uuid4()),"shot_id":shot_id,"attempt_id":attempt_id,"account_alias":account_alias,"actual_credits":actual,"charge_confirmation_source":source,"generation_date":datetime.now(timezone.utc).isoformat(),"is_retry":is_retry,"notes":notes}; data["charges"].append(row); self._write(path,data); return row
    @staticmethod
    def _read_json(path: Path, default: dict) -> dict:
        if not path.is_file(): return default
        try: value = json.loads(path.read_text(encoding="utf-8")); return value if isinstance(value, dict) else default
        except json.JSONDecodeError as exc: raise ProjectError(f"Invalid JSON: {path}") from exc
    @staticmethod
    def _write(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8"); tmp.replace(path)
