# Local FIDO Validator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 本地浏览器验证 ESP32-S3 安全密钥的注册、UP、签名登录与可选 UV。

**Architecture:** Node HTTP 服务使用 SimpleWebAuthn 进行协议验证。会话保存一次性挑战；原子 JSON 存储保存公钥，原生页面调用浏览器 WebAuthn。

**Tech Stack:** Node >=22, SimpleWebAuthn 14.1, node:test, HTML/CSS/JS。

**Spec:** `docs/superpowers/specs/2026-11-09-local-fido-design.md`

## Global Constraints

- 独立新增 tools/fido-local，不改动既有固件和用户修改。
- 只监听 127.0.0.1，RP ID localhost；离线运行不依赖 CDN。
- 默认触摸 UP，可选 PIN UV；公钥持久化，不保存 PIN 或私钥。
- 挑战绑定会话、用户名、操作、模式，120 秒且一次性。
- 无提交、烧录、重置或设备擦除。

## Review Focus

- 错误签名、origin、RP ID、UP、UV 不得显示通过。
- 重放、跨会话、过期及并行验证不得绕过挑战和计数器。
- 服务重启后凭据可用；损坏 JSON 不得静默覆盖。
- 浏览器取消、超时及未连接设备均可恢复操作。
- 手机窄屏不溢出；明确模拟验证与实物验证边界。

### Task 1: 协议与本地服务

**Files:** tools/fido-local/{package.json,service.mjs,store.mjs,server.mjs,test/*}

**Interfaces:** createService({origin,store,now}) 提供 begin/finish/status；createLocalServer({port,dataFile}) 提供 HTTP API。

- [x] 先写真实 ES256 响应测试，运行并观察缺少实现导致失败。
- [x] 实现注册/登录、挑战生命周期、JSON 原子存储及 HTTP 边界。
- [x] 运行 npm test；错误签名、错来源、错 RP、缺 UP、缺 UV、重放、过期、跨会话、计数器倒退、重启与坏数据均覆盖。

### Task 2: 页面、文档和浏览器验证

**Files:** tools/fido-local/public/{index.html,app.js,style.css}, README.md, test/browser.mjs；tests/README.md

**Interfaces:** /api/status；POST /api/{register,authenticate}/{options,verify}；POST /api/cancel。

- [x] 页面包含环境检查、账户、模式、注册/登录/取消、可信验证详情及诊断导出。
- [x] 通过虚拟 USB CTAP2 完成注册→登录，取消/UV 和桌面/窄屏验证；测试数据隔离于真实记录。
- [x] 编写中文启动及实物验收文档，运行全部工具测试和相邻宿主测试。
- [x] 独立审阅并修复重要问题，记录验证结果。

## Progress

- 实现者直接执行用户已授权的本地验证工具；不引入额外设计确认或提交。
- Browser plugin not available：未列出 Browser skill，使用现有 Playwright Core + 本地 Chromium，避免新装浏览器。
- 依赖实际版本：server 14.1.0 / browser 14.0.0，两包发布版本不同，package-lock 已固定；Node >=22。
- npm test 最终 21/21；新增功能初次 RED 为缺少 service/server；审阅回归 3 条 RED（Missing expected rejection）→ GREEN。
- 独立审阅 local_fido_review：2 Important（多实例覆盖、公钥曲线错标）、1 Minor（外层/内部 ID 不一致）。三个问题均复现后补测修复：服务生命周期独占数据文件锁、COSE + P-256 点验证、严格 ID 一致性。ID 一致性按验证工具不得误报通过的要求一并修复，无遗留项。
- 浏览器：Chromium 虚拟 USB CTAP2 注册→签名登录→刷新后登录→UV→诊断导出→取消全部通过；测试使用临时目录和隔离浏览器，不接触实体安全密钥。
- 浏览器初始虚拟 UV 设置为失败导致 NotAllowedError，修正为允许 UV 成功后，通过 discouraged 模式 UV=false 与 required 模式 UV=true 的真实断言。仅协商 ES256 带来 Chrome 预期兼容性 warning，测试明确白名单并记录数量，未修改实际浏览器警告；其余应用错误为 0。
- QA：1440×1000、1280×800、768×1024、390×844、320×640 均检查无页面横向溢出；截图 /tmp/fido-local-screenshots。复查后改善手机凭据表排版、窄屏模式说明字号/布局，以及结果区域 live announcement。静态审计脚本未运行，使用浏览器实际交互/DOM/截图加语义代码检查。评分 15/16，辅助技术专项检查未执行。
- 回归：TTP223 输入 38 + 原生输入 1 全通过；BLE C 分帧和 100000 fuzz 通过；BLE Python 4/4 通过；npm audit 0 已知漏洞；git diff --check 通过。
- 未执行实物 TTP223 / ESP32-S3 登录、PIN 配置、BLE 浏览器兼容性、完整硬件一致性测试；README 已明确边界。注册 none attestation 不证明厂商身份。
- 保留用户已有工作区与所有固件修改；无提交、烧录、设备重置。服务为用户留在 http://localhost:3000，仅回环监听，默认真实数据初始为空。
