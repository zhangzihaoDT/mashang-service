"""Refresh upstream projections or run a local preview."""

import argparse
import json
import sys
import tarfile
from pathlib import Path
from wsgiref.simple_server import make_server

from .snapshot import (
    SOURCES, build_insurance, build_miit, build_miit_photo_bundle,
    import_miit_photo_bundle, import_snapshot, installed_photo_ids,
    miit_file, miit_photo_dir, publish, read_snapshot, snapshot_dir,
    snapshot_lock,
)
from .static_site import build_static_site
from .web import create_app


def refresh(selected):
    directory = snapshot_dir()
    failed = False
    with snapshot_lock(directory):
        builders = {
            "insurance": build_insurance,
            "miit": lambda: build_miit(
                miit_file(), photo_dir=miit_photo_dir(),
                asset_dir=directory / "miit_photo_assets",
            ),
        }
        for source in (SOURCES if selected == "all" else (selected,)):
            try:
                snapshot = builders[source]()
                if source == "miit":
                    bundle = directory / "miit-photos.tar"
                    build_miit_photo_bundle(
                        snapshot, directory / "miit_photo_assets", bundle,
                        installed_photo_ids(directory),
                    )
                    with bundle.open("rb") as stream:
                        import_miit_photo_bundle(directory, stream)
                publish(directory, source, snapshot)
                if source == "miit":
                    print(
                        f"{source}: {snapshot['record_count']} 条 pilot 记录，"
                        f"{snapshot['photo_count']} 张左-右部照片"
                    )
                else:
                    print(f"{source}: {len(snapshot['months'])} 个月，最新 {snapshot['latest_month']}")
            except Exception as exc:
                print(f"{source}: 刷新失败，保留原快照。{exc}", file=sys.stderr)
                failed = True
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description="中国乘用车市场观察台")
    commands = parser.add_subparsers(dest="command", required=True)
    update = commands.add_parser("refresh", help="从现有上游数据生成看板快照")
    update.add_argument("--source", choices=("all", *SOURCES), default="all")
    ingest = commands.add_parser("import-snapshot", help="从标准输入安装应用快照")
    ingest.add_argument("--source", choices=SOURCES, required=True)
    photos = commands.add_parser("import-photos", help="从标准输入安装 MIIT 公告照片包")
    commands.add_parser("export-photo-index", help="输出已安装的 MIIT WebP 内容哈希")
    package = commands.add_parser("package-photos", help="按已安装哈希生成 MIIT 照片增量包")
    package.add_argument("--installed-index", required=True)
    static_build = commands.add_parser("static-build", help="从当前正式快照构建自包含静态站点")
    static_build.add_argument("--output", type=Path)
    serve = commands.add_parser("serve", help="在本机 127.0.0.1 预览")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--local", action="store_true", help="仅本机预览，关闭认证")
    args = parser.parse_args()
    if args.command in {"refresh", "import-snapshot", "import-photos", "static-build",
                        "export-photo-index", "package-photos"}:
        try:
            if args.command == "refresh":
                return refresh(args.source)
            if args.command == "import-photos":
                count = import_miit_photo_bundle(snapshot_dir(), sys.stdin.buffer)
                print(f"miit: 已安装 {count} 张公告照片")
                return 0
            if args.command == "export-photo-index":
                print(json.dumps(installed_photo_ids(snapshot_dir())))
                return 0
            if args.command == "package-photos":
                directory = snapshot_dir()
                snapshot = read_snapshot(directory, "miit")
                if snapshot is None:
                    raise ValueError("MIIT 快照不可用")
                installed = json.loads(Path(args.installed_index).read_text(encoding="utf-8"))
                if (not isinstance(installed, list)
                        or any(not isinstance(item, str) for item in installed)):
                    raise ValueError("已安装照片索引格式不符")
                count = build_miit_photo_bundle(
                    snapshot, directory / "miit_photo_assets",
                    directory / "miit-photos.tar", installed,
                )
                print(f"miit: 增量照片包 {count} 张")
                return 0
            if args.command == "static-build":
                output = build_static_site(args.output)
                print(f"静态站点已构建：{output}")
                return 0
            snapshot = json.load(sys.stdin)
            import_snapshot(snapshot_dir(), args.source, snapshot)
            if args.source == "miit":
                print(f"{args.source}: 已安装 {snapshot['record_count']} 条 pilot 记录")
            else:
                print(f"{args.source}: 已安装 {snapshot['latest_month']} 快照")
        except (OSError, ValueError, TypeError, KeyError, tarfile.TarError) as exc:
            print(f"快照操作失败：{exc}", file=sys.stderr)
            return 1
        return 0
    with make_server("127.0.0.1", args.port, create_app(local=args.local)) as server:
        print(f"Market Monitor · http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
