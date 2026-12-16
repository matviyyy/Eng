"""Automatic update engine supporting GitHub Releases, Manifest URL, Shared Folder, and Git."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.database import Database, utc_now_iso

USER_AGENT = "LexiQuest-Updater/1.0"
PROTECTED_DIRS = {"data", ".git", "__pycache__", ".venv", "venv"}
UPDATABLE_ITEMS = ["backend", "frontend", "extension", "run.py", "version.json", "LexiQuest.bat", "LexiQuest.vbs", "README.md", "PUBLISH_GUIDE.md"]


def parse_semver(ver: str) -> tuple[int, ...]:
    cleaned = (ver or "0.0.0").strip().lstrip("vV")
    nums = []
    for part in cleaned.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        nums.append(int(digits) if digits else 0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:4])


def is_newer_version(remote_ver: str, local_ver: str) -> bool:
    return parse_semver(remote_ver) > parse_semver(local_ver)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class UpdateManager:
    """Safe, backup-first automatic updater for LexiQuest."""

    def __init__(self, app_root: Path, db: Database):
        self.app_root = Path(app_root).resolve()
        self.db = db

    def get_local_manifest(self) -> dict[str, Any]:
        vf = self.app_root / "version.json"
        if vf.exists():
            try:
                return json.loads(vf.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"app_name": "LexiQuest", "version": "1.0.0", "build_date": "", "changelog": []}

    def get_config(self) -> dict[str, Any]:
        s = self.db.get_app_settings()
        local = self.get_local_manifest()
        return {
            "current_version": local.get("version", "1.0.0"),
            "build_date": local.get("build_date", ""),
            "changelog": local.get("changelog", []),
            "auto_update_enabled": s.get("auto_update_enabled", "true") == "true",
            "auto_install_updates": s.get("auto_install_updates", "false") == "true",
            "source_type": s.get("update_source_type", "github"),
            "source_value": s.get("update_source_value", ""),
            "last_update_check": s.get("last_update_check", ""),
            "is_git_repo": (self.app_root / ".git").exists(),
        }

    def save_config(self, cfg: dict[str, Any]) -> dict[str, Any]:
        if "auto_update_enabled" in cfg:
            self.db.set_app_setting("auto_update_enabled", bool(cfg["auto_update_enabled"]))
        if "auto_install_updates" in cfg:
            self.db.set_app_setting("auto_install_updates", bool(cfg["auto_install_updates"]))
        if "source_type" in cfg and cfg["source_type"] in ("github", "url", "folder", "git"):
            self.db.set_app_setting("update_source_type", cfg["source_type"])
        if "source_value" in cfg:
            self.db.set_app_setting("update_source_value", str(cfg["source_value"]).strip())
        return self.get_config()

    def _fetch_json(self, url: str, timeout: float = 8.0) -> dict[str, Any]:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    def check_for_updates(self, source_type: str | None = None, source_value: str | None = None) -> dict[str, Any]:
        cfg = self.get_config()
        s_type = (source_type or cfg["source_type"] or "github").strip()
        s_val = (source_value if source_value is not None else cfg["source_value"]).strip()
        local_ver = cfg["current_version"]

        self.db.set_app_setting("last_update_check", utc_now_iso())

        if s_type != "git" and not s_val:
            return {
                "status": "not_configured",
                "update_available": False,
                "current_version": local_ver,
                "message": "Вкажіть джерело оновлень у Налаштуваннях (GitHub репозиторій, URL або спільну папку OneDrive/Google Drive).",
            }

        try:
            if s_type == "github":
                return self._check_github(s_val, local_ver)
            if s_type == "url":
                return self._check_url_manifest(s_val, local_ver)
            if s_type == "folder":
                return self._check_folder(s_val, local_ver)
            if s_type == "git":
                return self._check_git(local_ver)
            return {"status": "error", "update_available": False, "current_version": local_ver, "message": "Невідомий тип джерела оновлень."}
        except Exception as exc:
            return {
                "status": "error",
                "update_available": False,
                "current_version": local_ver,
                "message": f"Не вдалося перевірити оновлення: {exc}",
            }

    def _check_github(self, repo: str, local_ver: str) -> dict[str, Any]:
        clean_repo = repo.replace("https://github.com/", "").replace("http://github.com/", "").strip("/")
        # Try GitHub Releases API first
        try:
            rel = self._fetch_json(f"https://api.github.com/repos/{clean_repo}/releases/latest")
            remote_ver = (rel.get("tag_name") or rel.get("name") or "0.0.0").lstrip("vV")
            zip_url = rel.get("zipball_url", "")
            for asset in rel.get("assets", []):
                if str(asset.get("name", "")).lower().endswith(".zip") and asset.get("browser_download_url"):
                    zip_url = asset["browser_download_url"]
                    break
            body = (rel.get("body") or "").strip()
            changelog = [line.strip("-*• ").strip() for line in body.splitlines() if line.strip()][:8]
            avail = is_newer_version(remote_ver, local_ver)
            return {
                "status": "ok",
                "update_available": avail,
                "current_version": local_ver,
                "latest_version": remote_ver,
                "download_url": zip_url,
                "changelog": changelog,
                "source_type": "github",
                "message": f"Доступна нова версія {remote_ver}!" if avail else f"У вас найновіша версія ({local_ver}).",
            }
        except Exception:
            # Fallback to raw main branch version.json + main zip archive
            manifest = self._fetch_json(f"https://raw.githubusercontent.com/{clean_repo}/main/version.json")
            remote_ver = manifest.get("version", "0.0.0")
            zip_url = manifest.get("download_url") or f"https://github.com/{clean_repo}/archive/refs/heads/main.zip"
            avail = is_newer_version(remote_ver, local_ver)
            return {
                "status": "ok",
                "update_available": avail,
                "current_version": local_ver,
                "latest_version": remote_ver,
                "download_url": zip_url,
                "changelog": manifest.get("changelog", []),
                "sha256": manifest.get("sha256", ""),
                "source_type": "github",
                "message": f"Доступна нова версія {remote_ver}!" if avail else f"У вас найновіша версія ({local_ver}).",
            }

    def _check_url_manifest(self, url: str, local_ver: str) -> dict[str, Any]:
        manifest = self._fetch_json(url)
        remote_ver = manifest.get("version", "0.0.0")
        avail = is_newer_version(remote_ver, local_ver)
        return {
            "status": "ok",
            "update_available": avail,
            "current_version": local_ver,
            "latest_version": remote_ver,
            "download_url": manifest.get("download_url", ""),
            "changelog": manifest.get("changelog", []),
            "sha256": manifest.get("sha256", ""),
            "source_type": "url",
            "message": f"Доступна нова версія {remote_ver}!" if avail else f"У вас найновіша версія ({local_ver}).",
        }

    def _check_folder(self, folder_path: str, local_ver: str) -> dict[str, Any]:
        folder = Path(folder_path).expanduser().resolve()
        if not folder.exists():
            return {"status": "error", "update_available": False, "current_version": local_ver, "message": f"Папку не знайдено: {folder}"}
        vf = folder / "version.json"
        if not vf.exists():
            return {"status": "error", "update_available": False, "current_version": local_ver, "message": "У вказаній папці немає файлу version.json."}
        manifest = json.loads(vf.read_text(encoding="utf-8"))
        remote_ver = manifest.get("version", "0.0.0")
        zip_name = manifest.get("zip_filename") or f"LexiQuest-v{remote_ver}.zip"
        zip_path = folder / zip_name
        download_src = str(zip_path) if zip_path.exists() else str(folder)
        avail = is_newer_version(remote_ver, local_ver)
        return {
            "status": "ok",
            "update_available": avail,
            "current_version": local_ver,
            "latest_version": remote_ver,
            "download_url": download_src,
            "changelog": manifest.get("changelog", []),
            "sha256": manifest.get("sha256", ""),
            "source_type": "folder",
            "message": f"Знайдено нову версію {remote_ver} у спільній папці!" if avail else f"У вас найновіша версія ({local_ver}).",
        }

    def _check_git(self, local_ver: str) -> dict[str, Any]:
        if not (self.app_root / ".git").exists():
            return {"status": "error", "update_available": False, "current_version": local_ver, "message": "Ця папка не є Git-репозиторієм."}
        subprocess.run(["git", "fetch"], cwd=str(self.app_root), capture_output=True, text=True, timeout=15, check=True)
        res = subprocess.run(["git", "rev-list", "HEAD..@{u}", "--count"], cwd=str(self.app_root), capture_output=True, text=True, timeout=10)
        behind = int((res.stdout or "0").strip() or "0") if res.returncode == 0 else 0
        avail = behind > 0
        return {
            "status": "ok",
            "update_available": avail,
            "current_version": local_ver,
            "latest_version": f"{local_ver} (+{behind} commits)" if avail else local_ver,
            "source_type": "git",
            "changelog": [f"Нових комітів у репозиторії: {behind}"] if avail else [],
            "message": f"Доступно {behind} нових оновлень у Git!" if avail else "Репозиторій актуальний.",
        }

    def apply_update(self, download_url: str = "", source_type: str = "", expected_sha256: str = "") -> dict[str, Any]:
        """Safely back up user data & code, then apply update without touching data/."""
        check = self.check_for_updates() if not download_url and source_type != "git" else {
            "status": "ok",
            "update_available": True,
            "download_url": download_url,
            "source_type": source_type or self.get_config()["source_type"],
            "sha256": expected_sha256,
        }
        if check.get("status") != "ok":
            return {"ok": False, "message": check.get("message", "Не вдалося отримати оновлення")}
        if not check.get("update_available") and not download_url:
            return {"ok": True, "updated": False, "message": check.get("message", "Вже найновіша версія.")}

        # 1. Always create safety backup of DB and current version first!
        db_backup = self.db.create_db_backup(tag=f"pre_update_v{self.get_local_manifest().get('version', '1.0.0')}")
        s_type = check.get("source_type", "url")

        try:
            if s_type == "git":
                r = subprocess.run(["git", "pull", "--ff-only"], cwd=str(self.app_root), capture_output=True, text=True, timeout=30)
                if r.returncode != 0:
                    return {"ok": False, "message": f"Помилка git pull: {r.stderr.strip()}"}
                new_ver = self.get_local_manifest().get("version", "1.0.0")
                return {
                    "ok": True,
                    "updated": True,
                    "new_version": new_ver,
                    "backup_path": db_backup,
                    "needs_restart": True,
                    "message": f"Оновлення успішно встановлено (версія {new_ver})! Резервна копія збережена.",
                }

            src = check.get("download_url", "")
            if not src:
                return {"ok": False, "message": "Не знайдено архів або папку з оновленням."}

            with tempfile.TemporaryDirectory(prefix="lexiquest_upd_") as tmpdir:
                tmp_path = Path(tmpdir)
                src_root: Path

                if src.startswith(("http://", "https://")):
                    zip_file = tmp_path / "update.zip"
                    req = urllib.request.Request(src, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=45) as resp, open(zip_file, "wb") as out:
                        shutil.copyfileobj(resp, out)
                    if check.get("sha256"):
                        actual = sha256_file(zip_file)
                        if actual.lower() != check["sha256"].lower():
                            return {"ok": False, "message": "Контрольна сума SHA-256 не збігається! Оновлення скасовано."}
                    extract_dir = tmp_path / "extracted"
                    with zipfile.ZipFile(zip_file, "r") as zf:
                        zf.extractall(extract_dir)
                    src_root = self._locate_package_root(extract_dir)
                else:
                    local_src = Path(src)
                    if local_src.is_file() and local_src.suffix.lower() == ".zip":
                        if check.get("sha256"):
                            actual = sha256_file(local_src)
                            if actual.lower() != check["sha256"].lower():
                                return {"ok": False, "message": "Контрольна сума SHA-256 не збігається!"}
                        extract_dir = tmp_path / "extracted"
                        with zipfile.ZipFile(local_src, "r") as zf:
                            zf.extractall(extract_dir)
                        src_root = self._locate_package_root(extract_dir)
                    elif local_src.is_dir():
                        src_root = local_src
                    else:
                        return {"ok": False, "message": f"Непідтримуване джерело оновлення: {src}"}

                # Copy only updatable app files — NEVER touch data/!
                copied_items = []
                for item_name in UPDATABLE_ITEMS:
                    if item_name in PROTECTED_DIRS:
                        continue
                    s_item = src_root / item_name
                    d_item = self.app_root / item_name
                    if not s_item.exists():
                        continue
                    if s_item.is_dir():
                        if d_item.exists():
                            shutil.rmtree(d_item, ignore_errors=True)
                        shutil.copytree(s_item, d_item, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "data"))
                    else:
                        shutil.copy2(s_item, d_item)
                    copied_items.append(item_name)

                if not copied_items:
                    return {"ok": False, "message": "У пакеті оновлення не знайдено файлів програми."}

            new_ver = self.get_local_manifest().get("version", "1.0.0")
            return {
                "ok": True,
                "updated": True,
                "new_version": new_ver,
                "copied_items": copied_items,
                "backup_path": db_backup,
                "needs_restart": True,
                "message": f"Успішно оновлено до версії {new_ver}! Всі слова та прогрес обох профілів збережено.",
            }
        except Exception as exc:
            return {"ok": False, "message": f"Помилка встановлення оновлення: {exc}", "backup_path": db_backup}

    def _locate_package_root(self, extract_dir: Path) -> Path:
        if (extract_dir / "version.json").exists() or (extract_dir / "backend").exists():
            return extract_dir
        children = [p for p in extract_dir.iterdir() if p.is_dir()]
        if len(children) == 1 and ((children[0] / "version.json").exists() or (children[0] / "backend").exists()):
            return children[0]
        return extract_dir

    def build_release_bundle(self, output_dir: str | Path | None = None, new_version: str = "", changelog_note: str = "") -> dict[str, Any]:
        """
        Package the current LexiQuest app into a clean release .zip + version.json
        ready to upload to GitHub Releases or drop into a shared OneDrive/Google Drive folder!
        """
        manifest = self.get_local_manifest()
        ver = (new_version or manifest.get("version", "1.0.0")).strip()
        if new_version:
            manifest["version"] = ver
            manifest["build_date"] = datetime.now().strftime("%Y-%m-%d")
            if changelog_note.strip():
                manifest["changelog"] = [changelog_note.strip()] + manifest.get("changelog", [])[:6]
            (self.app_root / "version.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        out_path = Path(output_dir).expanduser().resolve() if output_dir else (self.app_root / "releases")
        out_path.mkdir(parents=True, exist_ok=True)
        zip_name = f"LexiQuest-v{ver}.zip"
        zip_path = out_path / zip_name

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for item_name in UPDATABLE_ITEMS:
                target = self.app_root / item_name
                if not target.exists():
                    continue
                if target.is_file():
                    zf.write(target, arcname=item_name)
                elif target.is_dir():
                    for root, dirs, files in os.walk(target):
                        dirs[:] = [d for d in dirs if d not in PROTECTED_DIRS]
                        for fn in files:
                            if fn.endswith(".pyc"):
                                continue
                            fp = Path(root) / fn
                            rel = fp.relative_to(self.app_root)
                            zf.write(fp, arcname=str(rel))

        digest = sha256_file(zip_path)
        release_manifest = {
            **manifest,
            "zip_filename": zip_name,
            "sha256": digest,
        }
        manifest_path = out_path / "version.json"
        manifest_path.write_text(json.dumps(release_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        return {
            "ok": True,
            "version": ver,
            "zip_path": str(zip_path),
            "manifest_path": str(manifest_path),
            "sha256": digest,
            "size_kb": round(zip_path.stat().st_size / 1024, 1),
        }
