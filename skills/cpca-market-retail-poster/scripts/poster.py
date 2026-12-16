#!/usr/bin/env python3
"""Render a candidate CPCA poster from a prepared Job briefing."""

import argparse
import hashlib
import json
import sys
from io import BytesIO
from pathlib import Path
from string import Template

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILL = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SKILL / "scripts") not in sys.path:
    sys.path.insert(0, str(SKILL / "scripts"))

import generation  # noqa: E402
from connectors.notify.notify_service import notify  # noqa: E402

POSTER_RECIPIENT = "cpca-market-retail-poster"  # recipient alias resolves through local allowlist


REFERENCE = SKILL / "assets/reference-poster.png"
PROMPT = SKILL / "references/poster-prompt.txt"
PROMPT_V1_2 = SKILL / "references/poster-prompt-v1.2.txt"
BASELINE = SKILL / "references/production-baseline.json"


def _build_completion_notification(result: dict) -> str:
    """Build a short status message; it never includes/pushes a file attachment."""
    return (
        "CPCA 零售简报候选海报已生成，等待人工视觉验收。\n"
        f"状态：{result.get('status', 'unknown')}\n"
        f"图片：{result.get('image_path', '未生成')}"
    )


def _notify_completion(
    result: dict, *, recipient: str = POSTER_RECIPIENT, send: bool = False,
    message_uuid: str | None = None,
):
    """Use shared Notify; dry-run by default, never sends image/files or bypasses allowlist."""
    return notify(
        provider_name="feishu_app",
        recipient=recipient,
        body=_build_completion_notification(result),
        content_type="text",
        dry_run=not send,
        send=send,
        uuid=message_uuid,
    )


def load_assets(prompt_version="V1.1"):
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    prompt_bytes = PROMPT.read_bytes()
    reference = REFERENCE.read_bytes()
    if hashlib.sha256(prompt_bytes).hexdigest() != baseline["prompt_sha256"]:
        raise ValueError(f"固定 Prompt 与 {baseline['version']} 生产基线不一致")
    if hashlib.sha256(reference).hexdigest() != baseline["reference_sha256"]:
        raise ValueError(f"参考图与 {baseline['version']} 生产基线不一致")
    if prompt_version == "V1.2":
        prompt_bytes = PROMPT_V1_2.read_bytes()
    elif prompt_version != baseline["version"]:
        raise ValueError(f"不支持的 Prompt 版本：{prompt_version}")
    with Image.open(BytesIO(reference)) as image:
        if image.format != "PNG":
            raise ValueError("参考图必须是 PNG")
        image.verify()
    return baseline, prompt_bytes.decode("utf-8"), reference


def build_prompt(briefing_path, template):
    layout = json.loads(briefing_path.read_text(encoding="utf-8"))["layout"]
    lines = [f'日期条「{layout["date_strip"]}」']
    for row in layout["sections"]:
        lines.extend(["", f'卡片「{row["label"]}」 日期「{row["period_text"]}」'])
        for metric in row["metrics"].values():
            fields = [f'指标「{metric["label"]}」']
            if metric["value_text"] is not None:
                fields.append(f'销量「{metric["value_text"]} 万辆」')
            if metric["yoy_text"] is not None:
                fields.append(f'同比「{metric["yoy_text"]}」 （{metric["trend"]}）')
            lines.append("  ".join(fields))
    lines.extend(["", *(f"页脚「{line}」" for line in layout["footer"])])
    return Template(template).substitute(poster_text="\n".join(lines))


def render(briefing_path, template, reference, output):
    return generation.generate(build_prompt(briefing_path, template), reference, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--briefing", type=Path, required=True, help="Job 生成的 briefing.json")
    parser.add_argument("--prompt-version", choices=("V1.1", "V1.2"), default="V1.1",
                        help="V1.1 正式版或 V1.2 实验版")
    parser.add_argument("--generate", action="store_true", help="显式授权一次候选图生成")
    parser.add_argument("--output", type=Path, help="候选图目录")
    parser.add_argument("--notify", action="store_true", help="候选生成后预览通知（默认 dry-run）")
    parser.add_argument("--send-notification", action="store_true", help="显式授权发送通知文本；仍受本地群别名白名单约束")
    parser.add_argument("--notification-uuid", help="发送通知时的稳定 UUID；unknown 不得用新 UUID 盲重发")
    parser.add_argument("--recipient-alias", default=POSTER_RECIPIENT,
                        help="本地飞书 allowlist 中的群聊别名，默认 cpca-market-retail-poster")
    args = parser.parse_args()
    if args.generate != (args.output is not None):
        parser.error("--generate 和 --output 必须同时指定")
    if args.send_notification and not args.notify:
        parser.error("--send-notification 必须与 --notify 同时指定")
    if args.send_notification and not args.notification_uuid:
        parser.error("真实通知必须提供 --notification-uuid，便于对账与防重复")
    if args.notification_uuid and not args.send_notification:
        parser.error("仅真实通知接受 --notification-uuid")
    try:
        _, template, reference = load_assets(args.prompt_version)
        if not args.generate:
            prompt = build_prompt(args.briefing, template)
            print(prompt)
            if args.notify:
                preview = _notify_completion(
                    {"status": "prompt_ready", "image_path": "未生成"},
                    recipient=args.recipient_alias,
                )
                print(preview.to_json())
                return 0 if preview.ok else 1
            return 0
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=True)
        result = render(args.briefing, template, reference, output)
        print(f"{result['status']} | {result.get('image_path', '')}")
        if args.notify and result["status"] == "pending_visual_review":
            notification = _notify_completion(
                result,
                recipient=args.recipient_alias,
                send=args.send_notification,
                message_uuid=args.notification_uuid,
            )
            print(notification.to_json())
            if not notification.ok:
                return 1
        return 0 if result["status"] == "pending_visual_review" else 1
    except (ValueError, TypeError, OSError, KeyError) as error:
        parser.exit(1, f"CPCA 海报失败：{error}\n")


if __name__ == "__main__":
    sys.exit(main())
