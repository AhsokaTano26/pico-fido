# 单用户 PIV、触摸与灯效

本轮候选面向 ESP32-S3 Zero（4 MB、GPIO7 TTP223、GPIO21 RGB）。升级沿用原有 9A/9D 密钥、证书、Mac 配对及 FIDO 凭据，不自动生成 9C/9E 密钥。实机验收以发布包的 `validation.txt` 为准。

| 槽位 | P-256 用途 | PIN | 日常触摸 | 严格触摸 |
|---|---|---|---|---|
| 9A | ECDSA 身份认证 | 会话验证一次 | 与 9D 共享 15 秒 | 每次 |
| 9C | ECDSA 数字签名 | 每次签名前重新验证 | 每次 | 每次 |
| 9D | ECDH 密钥管理 | 会话验证一次 | 与 9A 共享 15 秒 | 每次 |
| 9E | ECDSA 卡认证 | 无 PIN | 无触摸 | 每次 |

默认 `daily`。触摸须新按下并稳定松开，预先按住不算，最长等待 30 秒。窗口从真实触摸完成时起算，重复使用不延长；9C、9E 和管理设置触摸不产生窗口。重新 SELECT、切换应用、拔插、reset、错误 PIN、取消/超时、换密钥及改设置都会清除窗口。Mac 重建会话后可能再次要求触摸。

PIV 和 FIDO 的 PIN、在场状态分别管理。设备只有一份 PIV PIN、PUK 和管理密钥，不设用户档案。BOOT 多击 OTP、长按 BLE 配对以及 TTP223 接线保留。

## 配置工具

在仓库根目录使用安装了 `pyscard` 和 `cryptography>=43` 的 Python 环境：

```sh
python3 tools/piv/device_settings.py --list
python3 tools/piv/device_settings.py --reader '完整读卡器名称' show
python3 tools/piv/device_settings.py --reader '完整读卡器名称' set --mode strict
python3 tools/piv/device_settings.py --reader '完整读卡器名称' set --mode daily --led-profile quiet
```

`show` 只读。每次 `set` 需要管理密钥相互认证和一次新触摸，不复用窗口；成功后清除旧 PIN/管理授权。默认管理算法 `aes256`；出厂 3DES 对应 `--management-algorithm tdes`，AES-192 对应 `aes192`。

密钥从隐藏提示输入，或以 `--management-key-file /本地/密钥文件` 指定只含十六进制密钥的文件。工具不接受命令行密钥值。不要把密钥文件提交 Git。查看设置不需要 PIN，写设置也不尝试 PIN。

## 灯效

| 事件 | normal 默认 |
|---|---|
| 待机 | 熄灯 |
| 等待触摸 | 黄色呼吸，1 秒周期 |
| 执行中 | 蓝色 |
| 成功 | 绿色短亮 150 ms |
| 失败 | 红色闪 3 次，亮/灭各 100 ms |
| PIV 触摸缓存有效 | 低亮紫色呼吸，1.5 秒周期 |
| BLE 配对 | 青色闪烁，亮/灭各 400 ms |

`quiet` 隐藏待机、执行中、成功及 PIV 缓存提示，保留低亮触摸、失败与 BLE 配对窗口提示。`custom` 设置七项 RGB、亮度、常亮/闪烁/呼吸及周期，触摸和失败提示必须可见。单色 LED 按亮灭降级；灯效不改变认证策略。

```sh
python3 tools/piv/device_settings.py --reader '完整读卡器名称' show --effects-only > effects.json
# 编辑 effects.json 后写回：
python3 tools/piv/device_settings.py --reader '完整读卡器名称' set --effects effects.json
```

JSON 必须完整包含 `idle`、`touch`、`processing`、`success`、`failure`、`cache`、`pairing`。每项例如：

```json
{"color":"#FFFF00","brightness":64,"style":"breathe","period_ms":1000}
```

颜色为 `#RRGGBB`；亮度 0–255；样式为 `steady`、`blink`、`breathe`；周期 100–5000 ms。重复/未知字段、缺项、越界及使触摸/失败提示完全变黑的组合均拒绝，整次写入不部分生效。

## 设置故障修复

缺少新设置记录的旧设备使用默认值。已有配置损坏或留下不能完整验证的事务时，PIV 私钥操作返回 `6581`；管理认证和显式修复仍可用：

```sh
python3 tools/piv/device_settings.py --reader '完整读卡器名称' set \
  --mode daily --led-profile normal --repair
```

修复同样需要管理密钥和新触摸，只修复设置，保留 PIN、私钥、证书、FIDO 和 Mac 配对。不通过擦除或工厂重置修复。

## 协议与测试

`00 E0 00 00` 查询，`00 E0 01 00` 写入 52 字节：版本、安全模式、灯效配置和七项效果；每项依次为 RGB 三字节、亮度、样式、大端周期两字节。`00 F7 00 <slot>` 返回四槽公开元数据。GENERATE 只接受默认或与当前实际策略匹配的参数。证书对象为 9A `5FC105`、9C `5FC10A`、9D `5FC10B`、9E `5FC101`。

本轮不提供私钥导入/导出、退休槽、RSA/P-384 或 PIV reset。自动测试使用临时 Flash、本机 TCP，以及直接链接生产 USB 驱动和工作线程的主机夹具；独立 host 夹具必须显式提供批准/取消/超时/reset，生产仿真不会自动批准。ESP 构建拒绝启用夹具。

```sh
cmake -S . -B build-piv-host -DENABLE_EMULATION=ON -DENABLE_EDDSA=OFF \
  -DFORCE_BUTTON_WAIT=OFF -DPIV_BUILD_TEST_HARNESS=ON
cmake --build build-piv-host -j
python3 -m unittest discover -s tests/piv -v
bash tests/piv_controls/run.sh
bash tests/button/run.sh
bash tests/led/run.sh
# CCID 字节 FIFO、分段、复位、ABORT、拥塞与所有权回归
for scenario in default owner stale exit reset pressure abort; do
  bash tests/ccid/run.sh "$scenario"
done
ctest --test-dir build-piv-host --output-on-failure
```

上面的 `FORCE_BUTTON_WAIT=OFF` 仅供原有 host FIDO 回归，不绕过 PIV 确认。固件构建不启用 `PIV_BUILD_TEST_HARNESS`。
