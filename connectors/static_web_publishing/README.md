# Static Web Publishing — Connector

## Capability identity

**静态数据产品发布能力（Static Web Publishing）**：校验已构建的静态站点，并通过可替换的 Provider 发布到静态托管目标。它不绑定汽车业务、数据源或托管厂商。

| 层 | 本项目名称 | 代码/配置标识 |
|---|---|---|
| Capability | 静态数据产品发布能力（Static Web Publishing） | `connectors.static_web_publishing` |
| Adapter | 飞书妙搭发布适配器（Miaoda Deployment Adapter） | `MiaodaDeploymentAdapter` |
| Provider | 飞书妙搭（Miaoda） | `provider_name="miaoda"` |

## Interface

- Python: `publish_static_site(StaticPublishRequest(...), provider_name="miaoda")`
- App-level Python: `deploy_static_app("apps/<name>")`
- CLI: `python -m connectors.static_web_publishing.cli [--provider miaoda|mock] check|deploy|publish|setup-provider ...`
- Request: built `site_dir`, provider-specific `target_id`, `dry_run`, and optional release polling.
- Result: common `capability`, `adapter`, `provider`, `status`, `ok`, target, site path, file count, optional URL/release ID and safe message.

`check` requires `index.html` and a versioned `static-site-manifest.json`; it verifies the exact file set, file sizes and SHA-256 digests, plus generic JSON array-count contracts declared by the build. It also rejects symlinks and common credential files/directories. The provider-neutral manifest lets each project declare its own data requirements without adding project-specific rules to the publishing capability. The Miaoda adapter calls `lark-cli apps +html-publish` as the user identity and returns a normalized result without echoing raw CLI output. When the platform returns a `release_id`, `deploy` polls `+release-get` until the release finishes, fails, or reaches the timeout.

## App-level deployment

Repository candidates under `apps/` can declare a small `deploy.json` next to their build output:

```json
{
  "version": 1,
  "app_id": "app_17kjkr61zr9",
  "dist": "static-dist"
}
```

`dist` is relative to the app directory and defaults to `static-dist`. Then one command validates and deploys the built site:

```sh
# Local validation only
.venv/bin/python -m connectors.static_web_publishing.cli check --app apps/MIIT_Monitor

# Remote write: publish and wait for the release to finish
.venv/bin/python -m connectors.static_web_publishing.cli deploy --app apps/MIIT_Monitor

# Preview the provider request without uploading
.venv/bin/python -m connectors.static_web_publishing.cli deploy --app apps/MIIT_Monitor --dry-run
```

`--app-id` and `--path` override the manifest. `--no-wait` returns immediately after the provider accepts the release. The capability remains **static HTML only**: it does not build projects, create apps, deploy full-stack or database applications, or configure access scope.

## Providers

- `miaoda`: Feishu Miaoda HTML static hosting, through `lark-cli`; requires a configured profile and user OAuth login.
- `mock`: offline provider for tests and integration development; never contacts a hosting platform.

Provider-specific authentication remains inside the adapter. The default identity file is the sibling `mashang-data/.env`, overridable with `--identity-file` or `MIAODA_IDENTITY_FILE`. App Secret is sent to `lark-cli profile add` through stdin. Rotate that secret before using the setup command because a prior inspection accidentally exposed it in tool output.

**Publication gate (2026-12-16): the user confirmed the App Secret was rotated and the identity file updated; the gate is lifted. If the lark-cli profile predates the rotation, re-run `setup-provider --acknowledge-rotated-secret` to refresh the stored credential.**

## Side effects and publication gate

- `check`: local read-only validation.
- `deploy --dry-run` / `publish --dry-run`: invokes the provider CLI's dry-run mode; no upload.
- `deploy` / `publish` without dry-run: remote write. `deploy` polls the release to a terminal state unless `--no-wait` is set. Access scope is managed by the provider; users inspect and configure it in the platform UI. The capability does not query or gate publication on access scope. Sensitive-data release requirements belong to each consuming business workflow.
- `setup-provider`: writes an isolated lark-cli profile and requires explicit acknowledgement that App Secret was rotated.

### mashang-service project registration

Before publishing a project maintained in this repository, register it under `apps/<project>/` and add it to [`apps/README.md`](../../apps/README.md). Keep the project README, build entry point, generated `static-dist/`, and optional `deploy.json` together. This is the repository's project organization and release workflow; the provider-neutral Capability continues to validate and publish the supplied static package without owning an app registry.

## Not for

- Building source projects or deploying server-side apps, private APIs, databases, full-stack applications, or runtime services.
- Application creation, access policy changes, public sharing configuration, or business-specific publication approval.
- Packaging business logic or silently copying source repositories into static publish artifacts.

## Tests

Offline contract tests live in `connectors/static_web_publishing/tests/` and are included in `make test` and `make ci`.

## Consumer record

| Consumer | Purpose | State |
|---|---|---|
| mashang-service market monitor static-hosting POC | Validate static output can be hosted by Feishu Miaoda | POC; no production integration |
| Other local Coding Agent projects | Reuse static publishing contract for dashboards, analysis tools and lifecycle monitors | Available; target app and business-side release requirements are per-project |
