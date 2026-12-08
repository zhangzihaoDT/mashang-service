"""Feishu Miaoda adapter for the Static Web Publishing capability."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from capabilities.static_web_publishing.schemas import (
    StaticPublishRequest,
    StaticPublishResult,
)


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_IDENTITY_FILE = REPO_ROOT.parent / "mashang-data" / ".env"
DEFAULT_PROFILE = "miaoda-deployment"
APP_ID_PATTERN = re.compile(r"^app_[A-Za-z0-9_-]+$")


class MiaodaDeploymentAdapter:
    """Translate the generic publish contract to Feishu Miaoda's lark-cli."""

    name = "miaoda"
    adapter_name = "feishu_miaoda_deployment_adapter"

    def __init__(
        self,
        profile: str = DEFAULT_PROFILE,
        identity_file: str | Path = DEFAULT_IDENTITY_FILE,
        executable: str | None = None,
    ) -> None:
        self.profile = profile
        self.identity_file = Path(identity_file).expanduser()
        self.executable = executable or shutil.which("lark-cli")

    def _command(self, *args: str) -> list[str]:
        if not self.executable:
            raise RuntimeError("找不到 lark-cli；请先安装 Feishu CLI。")
        return [self.executable, "--profile", self.profile, *args]

    def publish(
        self, request: StaticPublishRequest, site_dir: Path, file_count: int
    ) -> StaticPublishResult:
        if not APP_ID_PATTERN.fullmatch(request.target_id):
            raise ValueError("目标 ID 格式无效，应为飞书妙搭 HTML 应用 ID（app_...）。")
        relative_site_path = f"./{site_dir.name}" if site_dir.name else "."
        command = self._command(
            "apps", "+html-publish", "--as", "user",
            "--app-id", request.target_id,
            "--path", relative_site_path,
            "--format", "json",
        )
        if request.dry_run:
            command.append("--dry-run")
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            env=os.environ.copy(),
            cwd=str(site_dir.parent),
        )
        if completed.returncode:
            detail = _safe_cli_error(completed.stdout, completed.stderr)
            return StaticPublishResult(
                capability="static_web_publishing",
                adapter=self.adapter_name,
                provider=self.name,
                status="failed",
                ok=False,
                target_id=request.target_id,
                site_dir=str(site_dir),
                file_count=file_count,
                message=(f"lark-cli 返回退出码 {completed.returncode}；{detail}"
                         if detail else f"lark-cli 返回退出码 {completed.returncode}；请检查本地 CLI 状态。"),
            )

        payload = _parse_json_output(completed.stdout)
        nested_data = payload.get("data")
        if isinstance(nested_data, dict):
            payload = {**payload, **nested_data}
        online_url = _first_string(payload, "url", "online_url", "onlineUrl")
        release_id = _first_string(payload, "release_id", "releaseId")
        state = _first_string(payload, "status")
        if request.dry_run:
            status = "dry_run"
        elif release_id:
            status = "submitted"
        elif online_url:
            status = "published"
        else:
            status = state or "accepted"
        return StaticPublishResult(
            capability="static_web_publishing",
            adapter=self.adapter_name,
            provider=self.name,
            status=status,
            ok=True,
            target_id=request.target_id,
            site_dir=str(site_dir),
            file_count=file_count,
            online_url=online_url,
            release_id=release_id,
            message="发布请求已完成；请以平台返回状态和 URL 为准。",
        )

    def setup_profile(self, *, acknowledge_rotated_secret: bool = False) -> None:
        if not acknowledge_rotated_secret:
            raise ValueError(
                "先轮换 App Secret 并更新身份文件，再传入 acknowledge_rotated_secret=True。"
            )
        credentials = parse_identity_file(self.identity_file)
        executable = self.executable
        if not executable:
            credentials.clear()
            raise RuntimeError("找不到 lark-cli；请先安装 Feishu CLI。")
        command = [
            executable, "profile", "add", "--name", self.profile,
            "--app-id", credentials["app_id"], "--app-secret-stdin",
        ]
        secret = credentials.pop("app_secret")
        credentials.clear()
        try:
            completed = subprocess.run(
                command,
                input=secret + "\n",
                capture_output=True,
                text=True,
                check=False,
            )
        finally:
            secret = ""
        if completed.returncode:
            raise RuntimeError(
                f"lark-cli profile add 失败（退出码 {completed.returncode}）；"
                "请检查 CLI 配置状态。"
            )


def parse_identity_file(path: Path) -> dict[str, str]:
    """Parse Feishu App ID/Secret labels without printing their values."""
    if not path.is_file():
        raise FileNotFoundError(f"飞书身份文件不存在：{path}")
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            key = key.strip().upper()
            value = value.strip().strip("\"'")
        elif ":" in line:
            key, value = line.split(":", 1)
            key = key.strip().upper().replace(" ", "_")
            value = value.strip()
        else:
            continue
        if key in {"APP_ID", "FEISHU_APP_ID", "LARK_APP_ID"}:
            values["app_id"] = value
        elif key in {"APP_SECRET", "FEISHU_APP_SECRET", "LARK_APP_SECRET"}:
            values["app_secret"] = value
    if not values.get("app_id") or not values.get("app_secret"):
        raise ValueError(
            "身份文件需要同时包含 App ID 与 App Secret（支持 `App ID: ...` / "
            "`App Secret: ...` 或 FEISHU_APP_ID=... / FEISHU_APP_SECRET=...）。"
        )
    return values


def _parse_json_output(raw: str) -> dict:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _safe_cli_error(stdout: str, stderr: str) -> str:
    """Expose a short structured CLI error without echoing raw output or credentials."""
    for raw in (stdout, stderr):
        payload = _parse_json_output(raw.strip())
        error = payload.get("error")
        if not isinstance(error, dict):
            continue
        parts = [str(error[key]) for key in ("type", "subtype", "message") if error.get(key)]
        if not parts:
            continue
        detail = ": ".join(parts)
        detail = re.sub(
            r"(?i)(app[-_ ]?secret|access[-_ ]?token|refresh[-_ ]?token|authorization|cookie)"
            r"\s*[:=]\s*[^\s,;]+",
            r"\1=[REDACTED]",
            detail,
        )
        return detail[:300]
    return ""


def _first_string(payload: dict, *keys: str) -> str | None:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return None
