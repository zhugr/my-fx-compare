# MY FX Compare 开发路线图

更新于 2026-12-17（马来西亚时间）。

## V0.7 交接基线（历史记录）

- V0.7 交接时的基线为 `47ff39d0de736fe42fe84c027b12f32c36be889c`。当时工作树已有 V0.7-A 的三处修改和三个未跟踪文件。
- 实际发现 129 项 Python 测试。初次执行为 126 通过、2 项 Windows HTTP 错误、1 项 symlink 权限跳过。两项错误都发生在 POST 拒绝路径，处理程序关闭连接时尚有请求体未读。修复后原 129 项测试中 128 项通过，1 项 symlink 跳过。
- Pages artifact 包含 `index.html`、`app.js`、`style.css`、`favicon.svg`、`docs/data-sources.md` 和 `.nojekyll`。线上首页、JS、数据源说明的 HEAD 返回 200。本地服务端、诊断脚本及所抽查凭据路径返回 404。Git 未跟踪常用凭据文件。

## V0.7 发卡方费用政策

| 供应商 | 已核实并实施的范围 | 实际汇率和历史可用性 |
| --- | --- | --- |
| YouTrip Malaysia | 马来西亚 PDS 列出 18 种钱包货币、钱包兑换免手续费，以及 Mastercard 消费覆盖逾 150 种货币。钱包费以已核实快照日期展示。具体直接兑换的货币对和实时报价以 App 为准。通用帮助页面列出的是另一组货币，未用其替换当地 PDS。 | 公开实际报价 API、历史保留范围和数据再利用授权待核实。[马来西亚 PDS](https://www.you.co/my/wp-content/uploads/sites/16/2026/12/PDS-EN-updated-30-Nov-2026.pdf) · [通用帮助页面](https://support.you.co/hc/en-us/articles/360000605494-How-do-I-exchange-currencies-in-the-YouTrip-app) |
| TNG Visa Card | 分别显示 Everyday Card 和 Travel Card。两款跨境刷卡手续费均豁免至另行通知。外币卡交易由 Visa 换算至 MYR。QR、ATM、返现和 DCC 按各自条款处理。 | 可在接受 Visa 的渠道使用。逐币种及历史实际报价覆盖范围、公开 API 和数据再利用授权待核实。[英文 PDS](https://www.tngdigital.com.my/assets/images/PDS_EN.pdf#page=1) · [马来文 PDS](https://www.tngdigital.com.my/assets/images/PDS_BM.pdf#page=1) · [卡条款第 13.20 节](https://www.tngdigital.com.my/assets/images/TNC_EN.pdf#page=14) |
| GXBank Debit Card | 外币卡消费按 Mastercard 换算。标准跨境交易手续费为 1.2%。保留 10 月版快照，12 月 10 日起应用新版，豁免计划延至 2027 年 3 月 31 日，银行可另行通知调整。数值仅覆盖核实日期。 | Mastercard 消费范围适用。逐币种与历史实际报价覆盖范围、公开 API 和数据再利用授权待核实。[10 月版 PDS](https://www.gxbank.my/docs/terms/GX%20Card%20PDS%20-%20ENG%20and%20BM%20-%20Oct%202026.pdf) · [12 月版 PDS](https://gxbank.my/docs/terms/GX%20Card%20PDS%20-%20ENG%20and%20BM%20-%20Dec%202026.pdf) · [GXBank 公告](https://www.gxbank.my/notices) |

三家在 Auto Quotes 显示 `UNAVAILABLE` 以及日期适用的披露信息。官方 Visa 与 Mastercard 计算器可供个人查阅指示性汇率，实际授权或处理时间可能改变结算价格。Mastercard 公共站点条款限制自动访问。Visa Enhanced FX 文档说明有最长 365 天的网络汇率，生产 onboarding 和数据用途仍须核实。启用估算前需取得对应数据权限，确认产品、货币方向、观察及结算时间、支付场景和完整费用。 [Visa 计算器](https://www.visa.com/en-us/personal/travel/exchange-rate-calculator) · [Visa 开发文档](https://developer.visa.com/docs/foreign_exchange) · [Visa 数据条款](https://developer.visa.com/docs/foreign_exchange/product-terms) · [Mastercard 计算器](https://www.mastercard.com/content/mccom/us/en/personal/get-support/currency-exchange-rate-converter.html) · [Mastercard 条款](https://preview.mastercard.com/global/en/terms-of-use.html)

Wise 提供无认证的转账预览文档，其公开说明将用途限定为预览，并提示避免长期存储。Wise 马来西亚卡的实际换算仍需对应产品数据。现用 Visa PUSH 和 Mastercard Enhanced Sandbox 接口保留现有产品边界。 [Wise Quotes](https://docs.wise.com/guides/product/send-money/quotes) · [Mastercard Enhanced 开发文档](https://developer.mastercard.com/enhanced-currency-conversion-calculator/documentation/)

## V0.8 本地历史和 Fee Engine

- 在本地 Auto Quotes 的 Provider history 录入真实 App 观察或已结算记录。通过 SQLite schema version 1 初始化和迁移。数据路径为 `.fx-data/provider-history.sqlite3`，由 Git 忽略。备份时先停止本地 Dashboard，再复制此文件。旧 Manual Quotes 仍可从同一浏览器读取，待使用者补充来源并明确录入历史。
- 记录产品、日期、货币方向、金额、模式、支付方式、来源类型、另计手续费和录入时间。比较只匹配相同情景，按消费实际扣款升序或兑换实际到账降序排列。重复提交同一观察值不会重复写入。显示最近 50 条匹配记录。
- 使用 Decimal 核算已知百分比手续费和同结果币种的固定费用。历史录入使用观察金额及用户明确提供的另计手续费。使用已含费金额时，将另计手续费留空。Fee Policy 按产品、支付方式、生效日、来源核实截止和可选到期日取值。
- 暂无授权网络历史数据回填。Visa 和 Mastercard 网络测试样本不能作为零售卡记录。Frankfurter 仍由参考图独立显示。历史观察是指定日期的本地记录，保存时无需访问供应商接口。

## V0.9 本地加固与上线条件

- Loopback 服务使用 Host、Origin 和 session token 验证、显式路由、CSP 和 `no-store` 响应。历史接口沿用同一边界。Dashboard 供应商请求共用 12 次每 60 秒的滚动限额。独立 CLI 验证有各自限额。
- Sandbox 报价可见时间最多 60 秒，并受实际有效期和适用的 MYT 日期切换约束。缓存复检到期，刷新失败保留错误状态。发卡方政策、Sandbox 样本和本地观察无自动公示排名资格。
- GitHub Actions 检查完整 Python 套件、JS 及 Pages artifact。现有 Pages 保持纯静态，Python 服务面向本机使用。当前实现依赖单进程请求预算和缓存。公开后端需要独立部署及生产凭据管理、跨进程限流、共享缓存、可观测性和审计。
- 本地验收执行 137 项 Python 测试，136 通过，1 项 Windows symlink 权限跳过。Node smoke、JS 语法及六文件 Pages allowlist 均通过。使用 Sandbox Gateway 预留 4 次调用，Visa PUSH 和 Wise 当日预览通过，Mastercard 2026-12-04 通过、当日请求被供应商拒绝。浏览器核对三语、明暗主题、移动断点、历史记录保存和排序、Manual Quotes、参考图和 API Management。
- 下一个里程碑是获取至少一个产品的书面数据用途许可，确认允许的渠道、历史深度、缓存期限、再分发和自动比较规则。优先以 Wise 转账预览评估单产品，并在同一产品、币对、金额和支付方式下与 App 做人工核对。生产激活、付费和部署需要 owner 明确批准。

## V0.9.1 至 V1.0

| 版本 | 进度与进入条件 |
| --- | --- |
| V0.9.1 本地闭环 | 保留原功能和工作树交接内容。确认原两项 Windows HTTP 安全断言，进一步严格校验请求与历史来源，并修正 TNG/GX 账单币种。139 项测试中 138 通过，1 项因 Windows symlink 权限跳过。离线隔离浏览器和 Pages allowlist 均通过。 |
| V0.9.2 Wise 可行性 | 文档核验和 App/API 同条件矩阵完成。待 Wise 指定接入模式并书面确认 MYR 渠道、并排展示、费用、配额、缓存和历史权利。经 owner 单独批准后进行有限 Production 验证。 |
| V0.9.3 其他供应商 | 已记录 Mastercard Enhanced 客户地区限制及费用、Visa Enhanced 产品范围和各发卡方估算依赖。分别争取适用于马来西亚零售卡的网络许可及发行方确认。公开报价继续显示 `UNAVAILABLE`。 |
| V0.9.4 部署设计 | 已确定 GitHub Pages 与独立 HTTPS API 的职责，并完成默认停用的后端基础。云项目、预算与部署仍须 owner 单独批准。 |
| V1.0 Static Beta | 公开静态版本已发布。首个自动报价产品进入 V1.1 授权与验证阶段。 |

详见 [V0.9.1 验收及生产可行性报告](v0.9-closure.md)。

## V1.0 Static Beta 发布记录

**STATIC BETA RELEASED · Production API LOCKED。** 2026 年 12 月 17 日发布，标签为 [`v1.0.0-beta.1`](https://github.com/zhugr/my-fx-compare/tree/v1.0.0-beta.1)，发布提交为 `d10d96bb34cb5282688c37a698f9d747631b9cbc`。[公开站点](https://zhugr.github.io/my-fx-compare/)

- **发布证据**。经 [PR #1](https://github.com/zhugr/my-fx-compare/pull/1) 审核合并。[审核 CI](https://github.com/zhugr/my-fx-compare/actions/runs/49950964907) 与 [main CI](https://github.com/zhugr/my-fx-compare/actions/runs/49951357348) 通过。Linux Python 测试 149 项全部通过，Windows 148 项通过，唯一跳过为已接受的 symlink 权限问题（WinError 1314）。Node smoke、JS 语法、Git diff、凭证扫描和六文件白名单检查通过。
- **Pages 证据**。[手动发布运行](https://github.com/zhugr/my-fx-compare/actions/runs/49951727836) 的构建与部署均成功。线上六文件与发布产物逐字节一致，抽查的 9 个凭证、数据库与后端路径均返回 404。当前工作流只允许手动发布已验收的 `main` SHA，文档收尾无需再发布。
- **公开静态功能**。Frankfurter 参考换算、刷卡参考模式、历史参考图、Manual Quotes、三语、明暗主题和移动布局已验收。六家供应商均标记自动报价不可用。
- **本地 Sandbox**。5050 Dashboard 保留 Auto Quotes、发卡方费率披露、本地 SQLite 历史与 API Management。Sandbox 样本留在本地测试流程，与真实历史比较和公开产物隔离。
- **停用的 Production 后端**。Uvicorn 容器提供健康检查、停用报价接口及可选 Firestore 共享预算。Linux CI 完成 Docker 构建，并在禁用外部网络的容器内验证启动、健康 200、报价停用 503、未获准来源 403 和停止。Windows 本机缺少 Docker。Firestore Emulator 1.23.0 使用 Java 25 在本机验证了两客户端共享额度、超限拒绝及撤销授权，仿真器已停止。Production 供应商调用为零，Cloud Run 保持未部署。

## V1.1 与后续供应商接入

1. **V1.1 首个获准产品**。优先评估 Wise 马来西亚个人转账预览。[英文询问草稿](wise-authorization-inquiry.md) 尚未发送。待 owner 批准发送并取得书面确认，包括端点和身份验证、MYR 渠道、费用和配额、公开展示与比较、缓存、历史保存及再分发范围。获准后再审批有限的同条件 App/API 验证，Wise Card 另行核实。
2. **私有后端与上线门槛**。如需云试点，先审批项目、IAM、预算、计费及部署。首个产品须通过同条件样本对照、来源和有效期校验、共享额度、撤权及回滚验收，并取得 owner 的 Production 启用批准。[部署和回滚步骤](cloud-run-beta.md)
3. **后续逐产品开放**。Mastercard 与 Visa 需确认马来西亚场景的生产访问、网络数据使用和派生展示权。YouTrip Malaysia、TNG Visa Everyday/Travel 和 GXBank 需验证各产品的实际换算、结算时点及费用，并取得相应的数据与比较许可。未达到门槛的产品继续显示不可用。公开历史存储须另行批准。

[供应商数据来源与验证矩阵](v1.0-beta-preparation.md)
