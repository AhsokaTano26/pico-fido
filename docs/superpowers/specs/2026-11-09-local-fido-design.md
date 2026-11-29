# 本地 FIDO 功能验证工具

用户希望本地启动程序，验证已烧录的 ESP32-S3 + TTP223 能否完成 FIDO 注册和登录。实现作为独立目录 `tools/fido-local`，不改动固件、已有 BLE 工具和外壳。

采用 Node.js >=22、SimpleWebAuthn 14.1、原生 HTML/CSS/JS。相比调用外部网站，本地服务能保存测试凭据并输出校验细节；相比 CTAP 命令行，浏览器流程更接近日常网站登录。技术选择由实现者决定，用户未指定语言。

仅监听 127.0.0.1，使用 http://localhost:3000，RP ID 固定 localhost。默认 cross-platform、USB、ES256、非驻留凭据、userVerification discouraged，另有 required 模式验证 PIN/UV。必须验证 UP、随机挑战、origin、RP ID 和登录签名，挑战绑定浏览器会话、用户名、模式和操作，120 秒到期且只能使用一次。

公钥、凭据 ID、计数器保存在本地 JSON；不保存私钥或 PIN。页面包括环境检查、账户、两步验证按钮、取消、结果详情、记录列表和诊断导出。操作等待期间锁定配置。明确区分 UP 与 UV，不能声称网页识别了板型或 TTP223 电路；硬件身份需要用户在浏览器选择 USB 密钥并观察触摸行为。

用真实 ES256 签名的协议测试，以及 Chromium 虚拟 USB CTAP2 认证器覆盖完整页面。实物登录、触摸电气、BLE 兼容性和 FIDO 认证测试不在自动验证范围内。文档给出启动、接线、手工验收与故障定位。
