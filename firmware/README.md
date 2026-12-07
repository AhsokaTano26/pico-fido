# TTP223 固件包

| 主板 | 固件包 | SIG 接线 | Flash / 状态灯 | 说明 |
| --- | --- | --- | --- | --- |
| ESP32-S3 Zero | [esp32s3-ttp223.zip](esp32s3-ttp223.zip) | GPIO7 | 4MB / RGB | [接线和烧录](../docs/firmware/esp32s3-ttp223.md) |
| ESP32-S3 Zero，现有 PIV 安装 | [PIV Preview 4 应用更新](esp32s3-piv/README.md) | GPIO7 | 4MB / RGB | 修复任务内存分配与 USB 忙状态；原板实测通过 |
| 标准 XIAO ESP32S3 | [xiao-esp32s3-ttp223.zip](xiao-esp32s3-ttp223.zip) | D8 / GPIO7 | 8MB / GPIO21 单色低有效 | [接线和烧录](../docs/firmware/xiao-esp32s3-ttp223.md) |

每个 ZIP 包含匹配的应用、引导程序、分区表、配置和校验记录，请按主板选择完整的一套文件。均为 TTP223 非自锁、高有效、3.3V 模式。

首次在空 eFuse 密钥区启动时，固件会自动写入并锁定 KEY3、KEY4，详见两份烧录说明中的更正。此行为不能靠恢复 Flash 撤销。

两个版本均可使用 [本地 FIDO 验证工具](../tools/fido-local/README.md)。编译和宿主测试已通过；实体开发板触摸、状态灯和登录仍需按说明验证。
