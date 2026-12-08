# Static Web Publishing — Base Capability

## Capability identity

**静态数据产品发布能力（Static Web Publishing）**：校验已构建的静态站点，并通过可替换的 Provider 发布到静态托管目标。它不绑定汽车业务、数据源或托管厂商。

| 层 | 本项目名称 | 代码/配置标识 |
|---|---|---|
| Capability | 静态数据产品发布能力（Static Web Publishing） | `capabilities.static_web_publishing` |
| Adapter | 飞书妙搭发布适配器（Miaoda Deployment Adapter） | `MiaodaDeploymentAdapter` |
| Provider | 飞书妙搭（Miaoda） | `provider_name="miaoda"` |

## Interface

- Python: `publish_static_site(StaticPublishRequest(...), provider_name="miaoda")`
- CLI: `python -m capabilities.static_web_publishing.cli [--provider miaoda|mock] check|publish|setup-provider ...`
- Request: built `site_dir`, provider-specific `target_id`, and `dry_run`.
- Result: common `capability`, `adapter`, `provider`, `status`, `ok`, target, site path, file count, optional URL/release ID and safe message.

`check` requires `index.html` and a versioned `static-site-manifest.json`; it verifies the exact file set, file sizes and SHA-256 digests, plus generic JSON array-count contracts declared by the build. It also rejects symlinks and common credential files/directories. The provider-neutral manifest lets each project declare its own data requirements without adding project-specific rules to the publishing capability. The Miaoda adapter calls `lark-cli apps +html-publish` as the user identity and returns a normalized result without echoing raw CLI output.

## Providers

- `miaoda`: Feishu Miaoda HTML static hosting, through `lark-cli`; requires a configured profile and user OAuth login.
- `mock`: offline provider for tests and integration development; never contacts a hosting platform.

Provider-specific authentication remains inside the adapter. The default identity file is the sibling `mashang-data/.env`, overridable with `--identity-file` or `MIAODA_IDENTITY_FILE`. App Secret is sent to `lark-cli profile add` through stdin. Rotate that secret before using the setup command because a prior inspection accidentally exposed it in tool output.

## Side effects and publication gate

- `check`: local read-only validation.
- `publish --dry-run`: invokes the provider CLI's dry-run mode.
- `publish` without dry-run: remote write. Access scope is managed by the provider; users inspect and configure it in the platform UI. The capability does not query or gate publication on access scope. Sensitive-data release requirements belong to each consuming business workflow.
- `setup-provider`: writes an isolated lark-cli profile and requires explicit acknowledgement that App Secret was rotated.

### mashang-service project registration

Before publishing a project maintained in this repository, register it under `apps/<project>/` and add it to [`apps/README.md`](../../apps/README.md). Keep the project README, build entry point, and generated `static-dist/` together; run `check` against that project's `static-dist/` before `publish`. This is the repository's project organization and release workflow; the provider-neutral Capability continues to validate and publish the supplied static package without owning an app registry.

## Not for

- Building source projects or deploying server-side apps, private APIs, databases, or runtime services.
- Application creation, access policy changes, public sharing configuration, or business-specific publication approval.
- Packaging business logic or silently copying source repositories into static publish artifacts.

## Tests

Offline contract tests live in `capabilities/static_web_publishing/tests/` and are included in `make test` and `make ci`.

## Consumer record

| Consumer | Purpose | State |
|---|---|---|
| mashang-service market monitor static-hosting POC | Validate static output can be hosted by Feishu Miaoda | POC; no production integration |
| Other local Coding Agent projects | Reuse static publishing contract for dashboards, analysis tools and lifecycle monitors | Available; target app and business-side release requirements are per-project |
