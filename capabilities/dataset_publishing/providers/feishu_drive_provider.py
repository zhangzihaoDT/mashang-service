"""Upload Parquet files to Feishu Drive using the application identity."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from capabilities.dataset_publishing.schemas import (
    DatasetPublishRequest,
    DatasetPublishResult,
)
from capabilities.feishu.auth import FeishuAPIError, api_base, tenant_access_token

SINGLE_UPLOAD_LIMIT_BYTES = 20 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 120.0


class FeishuDriveProvider:
    """Feishu Drive upload provider; `http` may be injected for offline tests."""

    name = "feishu"

    def __init__(
        self,
        app_id: str | None = None,
        app_secret: str | None = None,
        base: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        http=None,
    ):
        self.app_id = app_id
        self.app_secret = app_secret
        self.base = api_base(base)
        self.timeout = timeout
        self._http = http or httpx

    def _headers(self) -> dict[str, str]:
        token = tenant_access_token(
            self.app_id,
            self.app_secret,
            http=self._http,
            base=self.base,
            timeout=self.timeout,
        )
        return {"Authorization": f"Bearer {token}"}

    @staticmethod
    def _read_response(response: Any, endpoint: str) -> dict:
        try:
            body = response.json() if response.content else {}
        except Exception as exc:
            text = (getattr(response, "text", "") or "")[:300]
            raise FeishuAPIError(
                response.status_code, text, endpoint, response.status_code
            ) from exc

        code = int(body.get("code", 0) or 0)
        if code != 0:
            raise FeishuAPIError(
                code, body.get("msg", ""), endpoint, response.status_code
            )
        data = body.get("data") or {}
        if not isinstance(data, dict):
            raise FeishuAPIError(-1, "飞书响应 data 格式无效", endpoint)
        return data

    def _request_json(self, path: str, payload: dict) -> dict:
        response = self._http.request(
            "POST",
            f"{self.base}{path}",
            headers={
                **self._headers(),
                "Content-Type": "application/json; charset=utf-8",
            },
            json=payload,
            timeout=self.timeout,
        )
        return self._read_response(response, path)

    def _request_multipart(self, path: str, data: dict, files: dict) -> dict:
        response = self._http.request(
            "POST",
            f"{self.base}{path}",
            headers=self._headers(),
            data=data,
            files=files,
            timeout=self.timeout,
        )
        return self._read_response(response, path)

    @staticmethod
    def _file_token(data: dict, endpoint: str) -> str:
        token = data.get("file_token")
        if not token and isinstance(data.get("file"), dict):
            token = data["file"].get("token") or data["file"].get("file_token")
        if not token:
            raise FeishuAPIError(-1, "上传响应缺少 file_token", endpoint)
        return str(token)

    def _upload_small(self, request: DatasetPublishRequest, file_path: Path, size: int) -> str:
        endpoint = "/drive/v1/files/upload_all"
        with file_path.open("rb") as file_obj:
            data = self._request_multipart(
                endpoint,
                {
                    "file_name": file_path.name,
                    "parent_type": "explorer",
                    "parent_node": request.folder_token,
                    "size": str(size),
                },
                {
                    "file": (
                        file_path.name,
                        file_obj,
                        "application/octet-stream",
                    )
                },
            )
        return self._file_token(data, endpoint)

    def _upload_multipart(
        self, request: DatasetPublishRequest, file_path: Path, size: int
    ) -> str:
        prepare_endpoint = "/drive/v1/files/upload_prepare"
        prepared = self._request_json(
            prepare_endpoint,
            {
                "parent_node": request.folder_token,
                "file_name": file_path.name,
                "size": size,
            },
        )
        upload_id = prepared.get("upload_id")
        block_size = int(prepared.get("block_size") or 0)
        block_num = int(prepared.get("block_num") or 0)
        if not upload_id or block_size <= 0 or block_num <= 0:
            raise FeishuAPIError(-1, "分片上传预检响应缺少有效 upload_id/block_size/block_num", prepare_endpoint)
        expected_blocks = (size + block_size - 1) // block_size
        if block_num != expected_blocks:
            raise FeishuAPIError(
                -1,
                f"分片上传预检 block_num 不匹配：期望 {expected_blocks}，收到 {block_num}",
                prepare_endpoint,
            )

        part_endpoint = "/drive/v1/files/upload_part"
        with file_path.open("rb") as file_obj:
            for seq in range(block_num):
                part = file_obj.read(block_size)
                expected_size = min(block_size, size - seq * block_size)
                if len(part) != expected_size:
                    raise FeishuAPIError(-1, "读取文件分片时文件大小发生变化", part_endpoint)
                self._request_multipart(
                    part_endpoint,
                    {
                        "upload_id": str(upload_id),
                        "seq": str(seq),
                        "size": str(len(part)),
                    },
                    {
                        "file": (
                            file_path.name,
                            part,
                            "application/octet-stream",
                        )
                    },
                )
            if file_obj.read(1):
                raise FeishuAPIError(-1, "上传期间文件大小发生变化", part_endpoint)

        finish_endpoint = "/drive/v1/files/upload_finish"
        finished = self._request_json(
            finish_endpoint,
            {"upload_id": str(upload_id), "block_num": block_num},
        )
        return self._file_token(finished, finish_endpoint)

    def publish(
        self,
        request: DatasetPublishRequest,
        file_path: Path,
        file_size_bytes: int,
    ) -> DatasetPublishResult:
        if request.dry_run:
            return DatasetPublishResult(
                capability="dataset_publishing",
                provider=self.name,
                status="dry_run",
                ok=True,
                file_path=str(file_path),
                file_name=file_path.name,
                file_size_bytes=file_size_bytes,
                folder_token=request.folder_token,
                dry_run=True,
                message="本地校验通过；未请求飞书、未上传文件。",
            )

        before = file_path.stat()
        if before.st_size != file_size_bytes:
            raise ValueError("文件大小在校验后发生变化，请重新运行。")

        if file_size_bytes <= SINGLE_UPLOAD_LIMIT_BYTES:
            file_token = self._upload_small(request, file_path, file_size_bytes)
        else:
            file_token = self._upload_multipart(request, file_path, file_size_bytes)

        after = file_path.stat()
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise ValueError("上传期间文件发生变化；请核对飞书结果后再重试，避免重复上传。")

        return DatasetPublishResult(
            capability="dataset_publishing",
            provider=self.name,
            status="published",
            ok=True,
            file_path=str(file_path),
            file_name=file_path.name,
            file_size_bytes=file_size_bytes,
            folder_token=request.folder_token,
            dry_run=False,
            file_token=file_token,
            message="Parquet 文件已上传到目标飞书文件夹；未更改分享权限。",
        )
