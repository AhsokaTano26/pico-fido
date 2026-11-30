# ESP32-S3 PIV 与 macOS 原生智能卡

## 当前实现与验证边界

原有源码只有 `CAP_PIV` 和 AID 探测，没有被禁用的 PIV 应用。标准
`SELECT A000000308000010000100` 因未注册应用而返回 `6A82`。
现在通过 `ENABLE_PIV_APP=ON`（默认开启）在现有 CCID 上注册 PIV。
支持 macOS 内置 PIV 驱动使用的标准协议。`v8.0.0-piv.2` 已在 ESP32-S3 Zero
与一台 Mac 上验证原生签名、ECDH、账户配对和 PIV PIN 锁屏解锁；
注销后的登录窗口、FileVault 及其他设备组合仍须单独验收。

本轮候选新增四槽、触摸、单用户模式和可配置灯效，见[设备模式与灯效](piv-device-controls.md)。下方旧版实物记录不代表新触摸策略已完成实测。

以下发现命令不尝试 PIN 或生成密钥。首次配置会写入 PIV；账户配对会修改
Mac 账户与钥匙串关联。设备更新前先核对板型、分区并备份 Flash。

| 项目 | 实现 |
|---|---|
| AID | `A000000308000010000100`；也接受 9 字节 PIX 和工具常用的 5 字节 RID SELECT |
| 标准指令 | SELECT、GET DATA、PUT DATA、VERIFY、CHANGE REFERENCE DATA、RESET RETRY COUNTER、GENERAL AUTHENTICATE、GENERATE ASYMMETRIC KEY PAIR |
| 9A / 算法 `11` | P-256，ECDSA，输入 SHA-256 摘要，返回 DER 签名 |
| 9C / 9E / 算法 `11` | P-256 ECDSA，分别用于专用签名和无 PIN 卡认证 |
| 9D / 算法 `11` | P-256 ECDH，输入 `85` 标签的有效未压缩公钥，返回 32 字节共享秘密 |
| PIN | 独立于 FIDO PIN，6–8 位数字，APDU 中补 `FF` 到 8 字节；默认 `123456` |
| PUK | 8 位数字；默认 `12345678`；可解锁/更换 PIN |
| 重试 | PIN、PUK 各 3 次，写入持久化记录；`63Cx` 表示剩余次数，锁定后 `6983` |
| 管理认证 | 3DES (`03`)、AES-192 (`0A`)、AES-256 (`0C`)，单向或双向挑战认证 |
| 默认管理密钥 | `010203040506070801020304050607080102030405060708`，初始算法 3DES |
| 公开对象 | Discovery `7E`、CHUID `5FC102`、CCC `5FC107`；9A `5FC105`，9C `5FC10A`，9D `5FC10B`，9E `5FC101` |
| 证书 | 完整 DER X.509，`70` 证书、`71 01 00` 未压缩标识，可带空 `FE`；对象上限 1800 字节 |
| 策略 | 9A/9D PIN once，9C PIN always，9E PIN never；日常 A/D 缓存触摸 15 秒，严格逐次，9C 始终逐次 |

支持短/扩展 APDU、命令链和 GET RESPONSE。只支持基本逻辑通道，不支持
SCP11/安全消息、RSA/P-384、退休槽位、私钥导入/导出、证明证书或 PIV reset。
GET VERSION、GET SERIAL、GET METADATA、SET MANAGEMENT KEY 提供配套工具所需的少量扩展。
不要给工具添加 `--enc`、`--scp11`、`--compress` 或 `reset`。

## 代码来源、存储和兼容性

复用 [Pico OpenPGP 固定提交 9b232765](https://github.com/polhenarejos/pico-openpgp/tree/9b232765dc32859ff5ba59856aa13562be18e51c)
中的 PIV SELECT/发现约定、管理挑战认证及 mbedTLS ECDSA/ECDH 路径，保留上游版权。
具体来源为 `src/openpgp/piv.c`、`src/piv/cmd_authenticate.c`、
`cmd_asym_keygen.c`、`cmd_verify.c`、`cmd_get_data.c` 和 `cmd_put_data.c`。
没有引入 OpenPGP 的 PIN/DEK 初始化。SDK 基于已固定的 ESP32-S3 提交，
仅追加 PIV 所需的 APDU 会话清理及 SELECT 错误传播修正。

PIV 独占动态 FID `A100–A133`、命名空间 `5049`。原八个记录编号不变，
追加 9C/9E 私钥及证书、设备设置，共十三个记录。
沿用 SDK 的双槽认证事务，另用设备根密钥经 PIV 专用 HKDF 域分离后做
AES-GCM 加密。FIDO 的文件编号、PIN、keydev、凭据容器及 OTP/OATH 格式不变。
不更改静态文件表、USB VID/PID、ATR、USB 描述符或分区布局。

认证状态、管理密钥、私钥记录损坏或写入中断时会拒绝使用，避免恢复旧的
PIN 次数或旧管理密钥。首次初始化只允许整个 PIV 命名空间为空时执行，
损坏后不会恢复默认 PIN。此选择可能使断电期间更新的 PIV 状态需要专门恢复；
不要通过擦除整个设备解决，否则会损失其他应用凭据。软件事务不提供抵抗
攻击者恢复完整旧 Flash 快照的硬件单调计数保证。

证书导入时必须与槽内公钥匹配；更换私钥后，旧证书对 GET DATA 隐藏，
直到导入匹配证书。不会自动创建私钥或信任证书。
管理挑战 30 秒过期，失败认证/无关 APDU/重新 SELECT 会清除待验证挑战。
重新 SELECT、断电和 USB reset 清除会话授权；传输 epoch 还会丢弃未读响应及命令链。

## 构建（只编译）

使用 ESP-IDF **5.5.1**。保留当前根目录 `sdkconfig`，构建使用副本：

```sh
. /path/to/esp-idf/export.sh
mkdir -p build-piv-esp32s3
cp sdkconfig build-piv-esp32s3/sdkconfig
idf.py -B build-piv-esp32s3 \
  -D IDF_TARGET=esp32s3 \
  -D SDKCONFIG="$PWD/build-piv-esp32s3/sdkconfig" \
  -D ENABLE_PIV_APP=ON build
```

本发布使用 generic ESP32-S3、4 MB Flash 配置，保留现有 TTP223 GPIO7 和
BLE 功能。XIAO 需要独立的 8 MB 板型配置，不能直接使用此镜像。
`ENABLE_PIV_APP=OFF` 可以编译原功能组合。

产物位于 `build-piv-esp32s3/pico_fido.bin`。现有分区保持：
应用 `0x20000 / 0x100000`，PicoKeys 数据分区 `0x200000 / 0x100000`。
更新应用前核对设备真实分区并备份当前 Flash。
不能对持有凭据的设备运行 `erase-flash`、完整安装、FIDO reset 或恢复出厂。

主机验证：

```sh
cmake -S . -B build-piv-host -DENABLE_EMULATION=ON -DENABLE_PIV_APP=ON -DPIV_BUILD_TEST_HARNESS=ON -DFORCE_BUTTON_WAIT=OFF
cmake --build build-piv-host -j
python3 -m pip install -r tests/piv/requirements.txt
python3 -m unittest discover -s tests/piv -v
ctest --test-dir build-piv-host --output-on-failure
```

测试使用临时仿真 Flash 和本机 TCP，绝不搜索真实卡。支持用
`PIV_EMULATOR=build-piv-sanitize/pico_fido_piv_test` 测试 ASan/UBSan 构建。

## macOS 发现与可选启用

Apple 原生支持 CCID/PIV，运行时使用 `com.apple.pivtoken`，无需 OpenSC
作为登录驱动。OpenSC/Yubico 工具仅用于配置及诊断。
参考 [Apple 智能卡集成](https://support.apple.com/guide/deployment/depd0b888248/web)
和 [本地账户配对](https://support.apple.com/en-bw/guide/deployment/depc705651a9/1/web/1.0)。

```sh
brew install yubico-piv-tool opensc openssl
system_profiler SPSmartCardsDataType
security list-smartcards
sc_auth identities
yubico-piv-tool -a list-readers
```

需要查看准确的 SELECT 状态时，先在独立 Python 环境安装 `pyscard`：

```sh
python3 -m venv .venv-piv
.venv-piv/bin/pip install pyscard
.venv-piv/bin/python tools/piv/inspect_card.py --list
.venv-piv/bin/python tools/piv/inspect_card.py --reader '完整读卡器名称'
```

成功时 SELECT 返回 `9000` 并包含 `61` 应用属性模板。首次 SELECT 会在固件端
初始化独立 PIV PIN/管理记录。默认检查不尝试 PIN，不生成密钥。
若支持位有 `0x0010` 而启用位没有，旧设备曾保存过应用能力掩码。固件不会
自动扩大这个掩码。用户确认后可手动运行：

```sh
.venv-piv/bin/python tools/piv/inspect_card.py --reader '完整读卡器名称' --enable-piv
```

此操作只向原配置添加 PIV 位，保留其他启用位及可写配置，并要求设备触摸确认。
`6A82` 也可能表示 PIV 未编入/未启用或认证记录初始化失败；`6581` 表示存储
拒绝读取/写入，不应靠反复试 PIN 或 reset 绕过。

## 配置 9A/9D（会写入 PIV）

以下是**首次配置**示例。重复 `generate` 会替换相应 PIV 私钥；如果已经
配对，必须先规划重新签发证书及重新配对。先保存新的 PIN、PUK、管理密钥，
不要继续使用出厂默认值。工具默认只查找 YubiKey，必须指定实际读卡器。
命令语法见 [Yubico 工具手册](https://developers.yubico.com/yubico-piv-tool/Manuals/yubico-piv-tool.1.html)。

```sh
READER='完整读卡器名称'
yubico-piv-tool -r "$READER" -a change-pin
yubico-piv-tool -r "$READER" -a change-puk
yubico-piv-tool -r "$READER" -a set-mgm-key -k -m TDES
# 上一条交互输入当前管理密钥和新的 24 字节随机十六进制密钥。

umask 077
mkdir piv-enrollment
cd piv-enrollment
yubico-piv-tool -r "$READER" -k -a generate -s 9a -A ECCP256 -o 9a-public.pem
yubico-piv-tool -r "$READER" -k -a generate -s 9d -A ECCP256 -o 9d-public.pem
```

组织环境应交给实际 CA 签发。以下用本地测试 CA 按槽内公钥签发两张证书，
不导出设备私钥，也不要求 9D 做不符合用途的签名：

```sh
OPENSSL="$(brew --prefix openssl)/bin/openssl"
"$OPENSSL" genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -aes-256-cbc -out ca-key.pem
"$OPENSSL" req -new -x509 -sha256 -key ca-key.pem -days 365 \
  -subj '/CN=Pico FIDO Test CA/' -out ca.pem \
  -addext 'basicConstraints=critical,CA:TRUE' -addext 'keyUsage=critical,keyCertSign,cRLSign'
cat > 9a.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=clientAuth
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
EOF
cat > 9d.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,keyAgreement
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid,issuer
EOF
"$OPENSSL" x509 -new -force_pubkey 9a-public.pem -subj '/CN=Pico FIDO Login 9A/' \
  -CA ca.pem -CAkey ca-key.pem -set_serial 0x9A01 -days 365 -sha256 -extfile 9a.ext -out 9a-cert.pem
"$OPENSSL" x509 -new -force_pubkey 9d-public.pem -subj '/CN=Pico FIDO Key Management 9D/' \
  -CA ca.pem -CAkey ca-key.pem -set_serial 0x9D01 -days 365 -sha256 -extfile 9d.ext -out 9d-cert.pem
yubico-piv-tool -r "$READER" -k -a import-certificate -s 9a -i 9a-cert.pem
yubico-piv-tool -r "$READER" -k -a import-certificate -s 9d -i 9d-cert.pem
yubico-piv-tool -r "$READER" -a read-certificate -s 9a -o 9a-readback.pem
yubico-piv-tool -r "$READER" -a read-certificate -s 9d -o 9d-readback.pem
yubico-piv-tool -r "$READER" -a verify-pin -a test-signature -s 9a -A ECCP256
```

CA 私钥只存在于 Mac，需保存其密码。PIV 默认提供稳定 CHUID/CCC，普通配置
无需重写 CHUID。四槽公开密钥 metadata 已实现；设备证明功能不在本轮范围内。

## 原生 CryptoTokenKit 验证、配对与锁屏

默认本地账户配对可以使用测试证书；本次实机配对和锁屏解锁未新增系统 CA
信任。若部署策略启用了证书信任检查，再按组织策略部署 CA，或使用下方的
显式信任命令。参见 [Yubico 的本地配对与可选证书信任检查说明](https://developers.yubico.com/PIV/Guides/Smart_card-only_authentication_on_macOS.html)。
不要通过全局关闭证书验证或强制 smart-card-only 来排障。

```sh
# 可选：策略要求信任此测试 CA 时才执行；会修改系统信任：
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain ca.pem
security list-smartcards
sc_auth identities

# 回到仓库根目录；编译不会访问卡，运行会请求卡的 PIN：
xcrun swiftc tools/piv/macos_smoke.swift -o build-piv-host/macos-piv-smoke
build-piv-host/macos-piv-smoke 'Pico FIDO Login 9A' 'Pico FIDO Key Management 9D'
```

原生程序仅接受 `com.apple.pivtoken` 的身份，分别验证 9A 签名和 9D ECDH。
它不修改账户配对。两条 PASS 后，再从 `sc_auth identities` 中选择 **9A**
身份对应的公钥 hash，手动配对（会修改账户/钥匙串关联）：

```sh
sudo sc_auth pair -u "$USER" -h '9A身份的公钥HASH'
sc_auth list -u "$USER"
```

也可使用系统弹出的配对通知，按提示输入管理员凭据及 PIV PIN。
保留账户密码登录能力。按 `Control-Command-Q` 锁屏，确认插卡后可用 PIN 解锁；
注销后再测登录窗口。不要在未保存工作时用脚本自动注销或锁屏。
移除卡后，先前已验证的 PIN 不应授权下一次会话。

可在“隐私与安全性”的高级设置启用移除登录令牌后启动屏幕保护程序，
并设置睡眠/屏保后立即要求密码。MDM 对应 `tokenRemovalAction=1`。
FileVault/预启动认证受 Mac 机型、系统版本及系统策略影响，需单独验收，
本任务不声称已验证该路径。

诊断命令：

```sh
log stream --style compact --predicate 'process == "ctkd" OR process == "securityd"'
security find-identity -v -p basic
sc_auth identities
sc_auth list -u "$USER"
```

撤销本次配对（不会清除设备凭据）：

```sh
sudo sc_auth unpair -u "$USER" -h '本次配对的9A公钥HASH'
```

若撤销测试 CA 信任，在钥匙串访问中按指纹准确选中本次导入的 CA 后处理，
不要批量删除系统证书。不要运行固件管理应用的工厂重置 APDU。

## 实物验收记录

2026-11-29，`v8.0.0-piv.2` 在 ESP32-S3 Zero（4 MB）与 macOS 27.2.1
（26B131，Mac16,8）上完成以下检查：

- 新增 9D 标准对象编号回归先失败、修正后通过；PIV 主机测试 26/26、原有 CTest 5/5 通过。
- 应用镜像 SHA-256 为 `4377b6a05487bf6e5985af3ba2436846d5b0d7202b15a78a202331418453820d`。
- 更新前保存完整 Flash；仅写应用后，镜像及应用擦写范围外的数据均通过设备摘要校验。
- 原 9A/9D 证书 DER 保持一致；9D 从标准 `5FC10B` 读取，未实现的 9C 对象 `5FC10A` 返回 `6A82`。
- `com.apple.pivtoken` 9A P-256 签名、9D P-256 ECDH 两项均 PASS。
- 系统确认 9A 账户配对，用户确认使用 PIV PIN 成功解锁锁屏；保留密码登录，未启用强制智能卡策略。

已知问题：普通 macOS PC/SC 客户端的短 APDU 证书分段回读（`61xx` /
GET RESPONSE）在此次配置中出现传输错误。扩展 APDU 回读和 Apple 原生
CryptoTokenKit 测试通过；该普通 PC/SC 兼容问题仍待修复。

以下为其他设备和后续验证应继续记录的项目：

- 更新前后，原有 FIDO2 resident credential 和 U2F 登录仍能签名验证；OTP/OATH 原项仍可用。
- CCID/ATR 正常，SELECT PIV 为 `9000`；原 USB 接口数量及 VID/PID 一致。
- 原生驱动显示 `com.apple.pivtoken`；原生测试的 9A/9D 两项均 PASS。
- 正确 PIN 可登录/解锁；错误 PIN 次数在拔插后保留。不要在日用卡上故意试到锁死。
- 拔插后必须重新验证 PIN；9A/9D 证书与槽内公钥相符。
- 记录 macOS 版本、Mac 机型、固件哈希、证书指纹、配对 hash 及实际测试结果。
