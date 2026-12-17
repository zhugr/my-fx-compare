# Cloud Run Beta 操作与回滚

当前阶段使用本地或 CI 构建。云资源、计费、镜像上传、Production 调用和部署均须 owner 单独批准。

## 本地和 CI 验证

```powershell
python -m pip install -r requirements.txt -r production_backend/requirements.txt httpx==0.28.1
python -m unittest discover -s tests -v
node tests/v02-smoke.cjs
node --check app.js

$betaOutput = Join-Path $env:TEMP ('my-fx-beta-' + [guid]::NewGuid())
python scripts/build_pages.py --output $betaOutput
python scripts/build_pages.py --output $betaOutput --verify-only

python -m uvicorn production_backend.app:from_env --factory --host 127.0.0.1 --port 8080 --no-access-log --no-proxy-headers
```

访问 `GET /healthz` 应得 HTTP 200 和 `{"status":"ok"}`。停用状态下，来自获准 origin 的合法 `POST /v1/quotes` 返回 HTTP 503。配置之外的 origin 返回 HTTP 403。检查环境配置和 CI 时使用模拟数据。

如有本地 Linux 容器工具，可进一步执行以下命令。镜像构建上下文必须指向 `production_backend`。

```sh
docker build -t my-fx-compare-backend:beta production_backend
docker run --rm -p 127.0.0.1:8080:8080 my-fx-compare-backend:beta
```

## 获批后的分阶段执行

1. 将已验收的 commit 同步到非 `main` 审核分支。原 V0.9.1 的 Pages workflow 会随 `main` push 自动发布。Beta workflow 只允许手动运行。在 Beta workflow 进入 `main` 前，请通过审核分支同步。批准发布时，向 Pages workflow 的 `release_sha` 输入已验收的完整 `main` commit SHA。workflow 仅在输入与运行 SHA 一致时构建六文件 artifact。
2. 若批准独立后端试点，先确认单独的 Production 项目、IAM、账单、区域、费用告警和出站限制。使用新加坡 `asia-southeast1`，从已验收的构建推送镜像至获准的 registry，保留不可变 digest。首版为私有 Cloud Run 修订，保持生产开关关闭。平台在 HTTPS 边界终止 TLS，容器监听其注入的 `PORT`。[Cloud Run 区域与部署](https://docs.cloud.google.com/run/docs/deploying) · [容器约定](https://docs.cloud.google.com/run/docs/container-contract)

```sh
# 仅供 owner 批准后运行。变量均由已批准的环境提供。
gcloud run deploy my-fx-beta-api --project "$PROJECT_ID" --region asia-southeast1 \
  --image "$IMAGE_WITH_DIGEST" --service-account "$RUN_SERVICE_ACCOUNT" \
  --no-allow-unauthenticated --cpu 1 --memory 256Mi --concurrency 8 \
  --min-instances 0 --max-instances 1 --timeout 15s \
  --set-env-vars FX_ENV=production,FX_ENABLE_PRODUCTION=false,FX_ALLOWED_ORIGINS=https://zhugr.github.io \
  --startup-probe httpGet.path=/healthz,httpGet.port=8080,timeoutSeconds=2,periodSeconds=3,failureThreshold=3
```

3. 私有验证使用获准的调用者身份检查健康、HTTP 503、CORS、超限响应和日志。检查服务不包含 Dashboard、Sandbox 或旧数据库文件。记录当前修订和上一已验证修订。[部署参数](https://docs.cloud.google.com/sdk/gcloud/reference/run/deploy) · [健康检查](https://docs.cloud.google.com/run/docs/configuring/instances/healthchecks)
4. 只有拿到具体产品的书面许可、通过受控实测并再次获得 Production 启用批准后，才加入对应真实 connector、验证 Firestore 数据库和额度、经 Secret Manager 注入它需要的服务器端密钥，并批准公开入口。限制 egress 为已许可服务，connector 使用可取消的异步 HTTP、显式短超时、关闭跨主机重定向，供应商尝试计量前置。凭据由服务账号按需访问。配置编辑保留独立 owner 审批与审计，运行账户使用专用项目和最小权限。前端的 Pages origin 精确为 `https://zhugr.github.io`，CORS 不等同 IAM 或防滥用。公开进入前另设边缘流量预算。

## Firestore 持久配置

使用专用 Production 项目内的 `fx_public_v1` collection。未授权时不下发凭据，不创建 grant，也不需要 Firestore。未来获批的单个产品可由 owner 写入 `grant_wise_transfer_preview`。允许字段为 `environment=production`、`enabled`、`public_display`、`comparison`、`revision`、内部权利记录 `rights_ref`、带时区的 `valid_until`、`scopes`、十进制字符串 `max_amount`、`per_minute`、`per_day`、`max_quote_age`。示例 scope 键为 `MYR:JPY:send:fpx:bank_transfer`，仅供描述数据形状。真实条目须填写经批准的范围和较低的额度。

`budget_global` 和 `budget_wise` 是运行时事务更新的计数文档。项目共享上限为 UTC 每分钟 12 次及每日 100 次，还要满足供应商 grant 的更低上限。管理员应通过 grant 撤销许可，无须修改计数。独立运行身份拥有配置读和额度写能力所需的 Firestore 项目权限。Firestore 服务端 IAM 不能用客户端安全规则限制 SDK 的集合访问，应保持专用 Production 数据范围并审计管理员写入。当前也不保存报价和历史记录，私有 SQLite 仍在本机。[Firestore 服务端 IAM](https://cloud.google.com/firestore/docs/security/iam)

## 回滚

- **发卡方问题、错误结果、权限撤销或成本异常**。先停用或撤销受影响 grant，再停止公开 API 流量。必要时将 `FX_ENABLE_PRODUCTION` 改回 `false` 并让 100% 流量进入已审查的关闭修订，同时检查各旧修订没有残余流量。确认供应商尝试停止，健康检查可用。按情况撤销或轮换密钥。
- **后端发布失败**。将流量切回最近已验证且合规的 revision。若唯一可用修订不安全，则保持服务私有，由 Pages 继续提供参考和手动工具。恢复前核对故障、失败预算和批准状态。[Cloud Run 流量回滚](https://cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration)
- **前端发布失败**。从最近通过验收的 commit 取回五份公开源文件，在回滚分支形成前向 commit。保留仅手动触发的 Pages workflow，避免回滚时重新打开自动部署。使用相同的六文件 allowlist 复验回滚分支。经批准合入 `main` 后手动发布，再检查公开页面、自动报价不可用提示及私有路径。

任何步骤都不需要重启现有本机 Dashboard。
