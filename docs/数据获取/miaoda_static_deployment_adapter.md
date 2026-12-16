# Static Web Publishing：飞书妙搭发布适配器

本发布通道在 `mashang-service` 中作为公共 Base Capability 维护，Capability、Adapter 和 Provider 分层如下：

| 层 | 名称 | Service 位置 | 职责 |
|---|---|---|---|
| Capability | 静态数据产品发布能力（Static Web Publishing） | `connectors/static_web_publishing/` | 定义与发布平台无关的静态站点校验、发布请求和结果契约 |
| Adapter | 飞书妙搭发布适配器（Miaoda Deployment Adapter） | `connectors/static_web_publishing/providers/miaoda_deployment_adapter.py` | 将通用发布契约转换为 Feishu CLI 命令并归一化结果 |
| Provider | 飞书妙搭（Miaoda） | provider key `miaoda` | 接收静态目录并托管为妙搭 HTML 应用 |

妙搭是当前 provider 实现，不是 Capability 本身。后续可为同一 Capability 增加其他静态托管 provider，而不改变调用方接口。

## 接口与 CLI

```python
from connectors.static_web_publishing import (
    StaticPublishRequest,
    publish_static_site,
)

result = publish_static_site(
    StaticPublishRequest(
        site_dir="/absolute/path/to/dist",
        target_id="app_xxxxxxxxxxxx",
        dry_run=True,
    ),
    provider_name="miaoda",
)
```

统一 CLI：

```sh
python -m connectors.static_web_publishing.cli check \
  --path /absolute/path/to/dist

python -m connectors.static_web_publishing.cli \
  --provider miaoda \
  --identity-file ../mashang-data/.env \
  publish --target-id app_xxxxxxxxxxxx \
  --path /absolute/path/to/dist --dry-run
```

`check` 本地检查入口 `index.html`、符号链接和常见凭证文件。所有 provider 都通过同一请求/结果契约；`mock` provider 用于离线调用和测试。

## 候选应用一键部署

`apps/` 下的静态 HTML 候选可以在应用目录放一个 `deploy.json`，避免每次重复 app_id 和发布路径：

```json
{
  "version": 1,
  "app_id": "app_17kjkr61zr9",
  "dist": "static-dist"
}
```

`dist` 相对应用目录，默认 `static-dist`。随后：

```sh
# 本地校验
python -m connectors.static_web_publishing.cli check --app apps/MIIT_Monitor

# 远端发布，并轮询 release 直到完成
python -m connectors.static_web_publishing.cli deploy --app apps/MIIT_Monitor

# 预览发布请求，不上传
python -m connectors.static_web_publishing.cli deploy --app apps/MIIT_Monitor --dry-run
```

`--app-id` / `--path` 可覆盖清单；`--no-wait` 表示提交后立即返回。平台返回 `release_id` 时，`deploy` 会调用 `+release-get` 轮询到 `finished` / `failed` / 超时。

**边界**：本适配器只做静态 HTML 部署。它不构建项目、不创建妙搭应用、不部署全栈或数据库应用，也不配置访问范围。

## 飞书妙搭 Provider 配置

默认身份文件是相邻仓库 `/Users/zihao_/Documents/github/mashang-data/.env`；可用 `--identity-file` 或 `MIAODA_IDENTITY_FILE` 覆盖。支持 `App ID: ...` / `App Secret: ...` 和 `FEISHU_APP_ID=...` / `FEISHU_APP_SECRET=...` 格式。凭证只用于配置 lark-cli 独立 profile，App Secret 通过 stdin 传递，不写入项目源码或命令行参数。

此前身份文件检查时，App Secret 曾意外出现在终端工具结果中。**使用前先在飞书开放平台轮换 App Secret 并更新身份文件。**

**2026-12-16 收口检查：用户确认 App Secret 已更换并更新身份文件，发布门禁解除。** 如果 lark-cli 独立 profile 是在轮换前创建的，需要重新执行 `setup-provider --acknowledge-rotated-secret` 以刷新 profile 中保存的凭据。

完成轮换后可初始化独立配置档：

```sh
python -m connectors.static_web_publishing.cli \
  --provider miaoda \
  --profile miaoda-deployment \
  --identity-file ../mashang-data/.env \
  setup-provider --acknowledge-rotated-secret
```

Profile 初始化后，需由用户完成 lark-cli OAuth 登录。发布使用 `lark-cli --profile miaoda-deployment ... --as user`，不会自动切换全局 profile。

## 发布边界

先在妙搭准备 HTML 类型应用。访问范围由妙搭 Provider 管理，用户可通过平台页面自行检查和配置；发布适配器不查询访问范围，也不以访问权限核验作为技术发布门禁。Provider 不支持访问范围查询不影响发布。

在 mashang-service 中发布静态项目时，先将项目整理到 `apps/<project>/` 并登记到 [`apps/README.md`](../../apps/README.md)，将构建包放在该项目的 `static-dist/`，通过本地完整性校验后再执行发布。Capability 保持通用，只校验并发布传入的静态包，不额外维护应用注册表。

```sh
python -m connectors.static_web_publishing.cli \
  --provider miaoda \
  --profile miaoda-deployment \
  publish --target-id app_xxxxxxxxxxxx \
  --path /absolute/path/to/dist
```

发布是远端写操作，只有显式运行 `publish` 才会调用平台。预览时增加 `--dry-run`。公共 Capability 负责静态包校验、发布契约、dry-run、发布执行及结果返回；涉及敏感数据的发布要求由消费该能力的业务侧独立治理，不耦合到公共发布门禁。以 CLI 返回的 URL / release 状态为准，发布后再检查线上页面与交互。

适用于能构建成静态网站的交互式看板、数据分析工具、车型生命周期监测系统等。该 Capability 只发布已构建的静态目录，不负责构建项目、复制业务源码、处理私有运行时 API 或配置访问范围；不自动创建妙搭应用、不自动打开公开访问。

## 消费方记录

| 消费方 | 用途 | 状态 |
|---|---|---|
| `mashang-service` MIIT Monitor | 工信部拟上市车型 × TIPMIX 联合观察；源码、快照构建及发布包由 `apps/MIIT_Monitor/` 维护 | 已发布旧版，改名及页面范围更新待后续发布；线上应用沿用妙搭既有访问策略 |
| 其他本地 Coding Agent 项目 | 将构建后的静态站点复用同一发布契约 | 可接入；需逐应用配置目标 ID，访问范围由用户在 Provider 平台管理 |

## 官方参考

- [飞书妙搭 Lark Apps Skill](https://github.com/larksuite/cli/blob/main/skills/lark-apps/SKILL.md)
- [飞书妙搭本地开发与发布规范](https://github.com/larksuite/cli/blob/main/skills/lark-apps/references/lark-apps-local-dev.md)
- [Service 静态托管 POC 记录](../../../mashang-data/docs/miaoda-static-hosting-poc.md)
