from typing import Optional
from support.ocr.schemas import OcrResult, OcrRequest


class BaseOcrProvider:
    name: str = "base"

    def process(self, request: OcrRequest, image_bytes: bytes) -> OcrResult:
        raise NotImplementedError


def get_provider(name: str) -> BaseOcrProvider:
    if name == "volcengine":
        from support.ocr.providers.volcengine_ocr_provider import VolcengineOcrProvider
        return VolcengineOcrProvider()
    elif name == "mock":
        from support.ocr.providers.mock_provider import MockOcrProvider
        return MockOcrProvider()
    else:
        raise ValueError(f"Unknown provider: {name}")
