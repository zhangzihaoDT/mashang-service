# Dataset Publishing — Connector

## 能力定位

**将单个本地 Parquet 文件上传到飞书云空间指定文件夹**。不负责生成数据集、业务口径校验或决定数据是否可以对外分享。

## namespace 与入口

```python
from connectors.dataset_publishing import DatasetPublishRequest, publish_dataset

result = publish_dataset(
    DatasetPublishRequest(
        file_path="data/production/example.parquet",
        folder_token="KScufNbL5lvIzUdYholct2SlnEg",
        dry_run=True,
    )
)
```

CLI 默认只做本地校验，不触网：

```bash
python -m connectors.dataset_publishing.cli data/production/example.parquet
python -m connectors.dataset_publishing.cli data/production/example.parquet --provider mock
```

只有显式添加 `--publish` 才会上传：

```bash
python -m connectors.dataset_publishing.cli data/production/example.parquet --publish
```

目标文件夹可通过 `--folder-token` 覆盖，或设置 `FEISHU_DATASET_PUBLISH_FOLDER_TOKEN`。默认目标是本项目指定的飞书文件夹。

## Providers 与上传行为

- `feishu`：使用仓库共享的 `tenant_access_token` 鉴权。
- `mock`：离线模拟，不连接飞书。
- 不超过 20 MiB 的文件使用 `drive/v1/files/upload_all`；更大的文件使用 Drive 分片上传（prepare → part → finish）。
- 支持单个 `.parquet` 文件；不递归上传目录、不打包多个文件。
- 返回文件名、字节数、目标 folder token 与飞书 `file_token`。只创建云空间文件，不创建公开链接或修改分享权限。

## 环境与权限

| 变量 | 说明 |
|---|---|
| `FEISHU_APP_ID` | 飞书自建应用 App ID |
| `FEISHU_APP_SECRET` | 飞书自建应用 App Secret |
| `FEISHU_API_BASE` | 可选 Open API base，默认 `https://open.feishu.cn/open-apis` |
| `FEISHU_DATASET_PUBLISH_FOLDER_TOKEN` | 可选默认目标文件夹 token |

应用需有 Drive 上传权限（`drive:drive`、`drive:file` 或 `drive:file:upload` 中满足适用权限要求），并对目标文件夹有编辑权限。tenant 身份无法仅凭文件夹链接绕过访问控制；如无权限，需由文件夹所有者授权应用协作访问。

**当前状态（2026-12-10）**：本次真实上传尝试因应用未开通上述任一 Drive 上传 scope（`99991672`）被飞书拒绝，文件未上传。需在飞书开放平台开通并发布应用权限后，才能执行真实发布。

## 副作用与发布前检查

- 默认 dry-run 只确认本地普通文件、`.parquet` 后缀和非空文件，不检查数据内容。
- `--publish` 会把文件写入飞书目标文件夹；文件可能包含敏感字段，调用者应在发布前自行核对数据授权、字段与接收范围。
- 上传失败会返回飞书 API 错误；若请求超时，先检查目标文件夹是否已出现文件，再重试以免重复发布。

## Not for

- 生成或转换 Parquet、验证业务 schema/数据质量、清洗敏感数据。
- 上传目录、分发多个文件、创建分享链接或设置文件访问权限。
- 替代调用方对数据发布的审批和授权。

## 测试与消费方

- 离线契约测试：`connectors/dataset_publishing/tests/`，使用 mock HTTP，不触网。
- 当前消费方：OpenCode / 本地数据发布流程；没有自动调度或生产数据发布调用。
