# XIAO ESP32S3 + TTP223 固件

用户要求单独准备 TTP223 固件和接线说明；本地验证工具直接复用，不调整外壳。

目标标准 XIAO ESP32S3、8MB Flash、PSRAM 不启用。TTP223 VCC→3V3、GND→GND、SIG→D8/GPIO7，非自锁高有效，BOOT/GPIO0 保留。D8 与 Sense SD/SPI 冲突，本次按无扩展板使用。

显式 CMake 板型 xiao_esp32s3 选择 GPIO21 单色低有效状态灯；OFF、亮度零必须灭，硬件配置优先于旧 NVS 的 RGB 设置。默认 generic 及其他主板行为保留。触摸状态机、协议和分区布局不改。

配置生成器从当前 sdkconfig 生成单独的 8MB DIO/80MHz 配置，不改根配置。在 /tmp 隔离源码快照用已有 IDF 5.5.1 Docker 完整编译，检查宏、分区、镜像，交付独立 ZIP。无提交、实体烧录、擦除或 eFuse 操作。

硬件依据 Seeed 官方 Getting Started 与 ESP32 Arduino variant。宿主测试不能替代真实触摸、状态灯与 USB/FIDO 测试。
