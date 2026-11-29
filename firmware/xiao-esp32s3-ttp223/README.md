# XIAO ESP32S3 · TTP223 固件

本包用于 **标准 Seeed Studio XIAO ESP32S3，8MB Flash**。TTP223 连接 D8/GPIO7，板载 GPIO21 单色灯按低电平点亮驱动；BOOT 保留确认和原有长按功能。USB FIDO、本工作区已有 BLE 和确认策略继续沿用。

[下载 XIAO 固件包](../../firmware/xiao-esp32s3-ttp223.zip) · [单独的应用文件](../../firmware/xiao-esp32s3-ttp223/pico_fido_xiao_ttp223.bin)

## 接线

| TTP223 丝印 | XIAO ESP32S3 丝印 | 芯片引脚 |
| --- | --- | --- |
| VCC | **3V3** | 3.3V 电源 |
| GND | **GND** | 共地 |
| SIG / OUT / I/O | **D8** | **GPIO7** |

注意 **D8 对应 GPIO7**，不是 D7。按两块板的实物丝印焊接三根软线；TTP223 板尺寸或正反面走线不改变以上电气连接。使用非自锁 / direct / momentary 模式，空闲低、触摸高、松开低。请先确认模块输出状态。

参考：[Seeed 官方引脚表和内存规格](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/)、[官方 Arduino 引脚定义](https://github.com/espressif/arduino-esp32/blob/master/variants/XIAO_ESP32S3/pins_arduino.h)。GPIO21 用户灯为低有效，和充电指示灯是不同电路。

本次按无扩展板的标准 XIAO 使用。D8 同时是 SPI 时钟；Sense 的 SD 扩展可能占用这些引脚。Sense/Plus 或已接其他外设时，应先按实际硬件核对。

## 行为

- TTP223 启动等待 1000ms，每 10ms 轮询，触摸/松开均去抖 30ms。进入确认等待前已按住的输入，需稳定松开后重新触摸，再松开才确认。
- BOOT/GPIO0 可确认，TTP223 不触发 BOOT 专属的配对或 OTP 长按动作。固件原有短时确认复用仍保留。
- 状态灯是 **单色灯**，不能显示 Zero 版本的不同颜色；空闲熄灭，等待触摸和其他活动可点亮或闪烁，以浏览器提示为准。XIAO 板型会固定选择 GPIO21 普通灯驱动，覆盖内存中旧的 LED 驱动/引脚配置。已保存的亮度设为 0 时也保持熄灭；大于 0 时为开关控制，不做 PWM 调光。
- Flash 配置为 **8MB / DIO / 80MHz**，不启用 PSRAM。沿用现有分区：应用 `0x20000`、容量 1MiB，凭据区 `0x200000`、容量 1MiB；额外 Flash 不扩展分区。

## 烧录

**首次启动会自动写入 eFuse。** 这份固件的 `otp_platform_init()` 会在 KEY3、KEY4 为空时写入设备密钥，并设置密钥及用途的写保护，不能通过擦除 Flash 撤销。该路径与 Zero 相同。此前“不写 eFuse”的笼统说明不准确；实际 Zero 首次启动日志已确认这一行为，XIAO 当时未采集相应启动日志。

解压固件包，在包含三个 `.bin` 文件的目录打开终端。使用 USB 数据线，按住 BOOT 后点按 RESET，再松开 BOOT，或按住 BOOT 再插 USB，进入下载模式。把命令中的 `PORT` 换成实际串口，macOS 通常为 `/dev/cu.usbmodem…`，Windows 通常为 `COM…`。

**首次完整安装**（需确认板上原有数据不依赖其他分区布局）：

```sh
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash --flash_mode dio --flash_freq 80m --flash_size 8MB 0x0 bootloader.bin 0x8000 partition-table.bin 0x20000 pico_fido_xiao_ttp223.bin
```

**已经使用本项目相同分区布局及匹配 8MB 引导程序的 XIAO，只更新应用**：

```sh
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash 0x20000 pico_fido_xiao_ttp223.bin
```

如原来是 Arduino / MicroPython 等其他固件，先核对、备份需要保留的数据，再完整安装；不要仅凭“ESP32S3”就只写应用地址。本包命令不执行 `erase_flash`，不写凭据分区和 NVS，但不同布局的数据不能据此保证可保留。当前构建未启用 Secure Boot，未附用户签名。

烧录结束后重新插拔 USB，或按 RESET 正常启动；验证 FIDO 时不按住 BOOT，也不需要打开串口监视器。

## 本地验证

直接使用已有 [FIDO 本地工具](../../tools/fido-local/README.md)。在项目根目录执行：

```sh
cd tools/fido-local
npm ci
npm start
```

打开启动终端显示的 `http://localhost:3000`，选择浏览器的 USB 安全密钥，先注册，再验证登录。页面的协议校验与主板型号无关。

测试 TTP223 时只触摸模块，不按 BOOT。确认 UP、登录签名通过；再检查取消和不触摸时超时、重新插拔后仍能登录。PIN/UV 模式需设备已配置 PIN；PIN 由浏览器处理，本工具不设置或保存 PIN。

## 自行构建

在项目根目录，先生成独立配置，不修改原 `sdkconfig`：

```sh
python3 tools/firmware/prepare_xiao_sdkconfig.py
```

已安装 ESP-IDF 5.5.1 时：

```sh
. /path/to/esp-idf/export.sh
idf.py -B build-xiao -D SDKCONFIG="$PWD/build-xiao/sdkconfig" -D IDF_TARGET=esp32s3 -D FIDO_ESP_BOARD=xiao_esp32s3 -D ENABLE_FIDO_BLE=ON build
```

或使用官方 Docker 镜像（首次拉取需要联网）：

```sh
docker run --rm -v "$PWD":/project -w /project espressif/idf:v5.5.1 idf.py -B build-xiao -D SDKCONFIG=/project/build-xiao/sdkconfig -D IDF_TARGET=esp32s3 -D FIDO_ESP_BOARD=xiao_esp32s3 -D ENABLE_FIDO_BLE=ON build
```

默认 `FIDO_ESP_BOARD=generic` 保持原路径，现有 ESP32-S3 Zero 固件包单独保留。XIAO 构建参数中显式指定触摸 GPIO7 和高有效；修改接线需同步调整板型的编译定义。

## 验证记录

ESP-IDF 5.5.1 完整编译通过；实际编译命令中的 LED/触摸宏、8MB Flash 设置、映像校验及分区地址已检查，详情见包内 `manifest.json`、构建日志和哈希。

宿主测试覆盖 GPIO LED 双极性、新/旧持久配置、OFF/零亮度/等待/闪烁，以及 generic NeoPixel 回归；TTP223 双极性 38 案例 + 原生触摸回归 1 项通过，BLE 分帧及 Python 测试通过。可复跑：

```sh
bash tests/led/run.sh
python3 -m unittest discover -s tests/firmware -p 'test_*.py'
bash tests/button/run.sh
bash tests/ble/run.sh
python3 -m unittest discover -s tests/ble -p 'test_*.py'
```

固件包生成时完成了编译和宿主测试；后续实物烧录记录见下方。触摸、状态灯与完整注册/登录需各自验证，不能仅由编译通过推断。

## 实物烧录记录 · 2026-11-09

应用户要求，已烧录到本机连接的 ESP32-S3 rev0.2 / 8MB Flash。烧录前保存了完整 8MB Flash 备份，位于本机 Git 忽略目录 `build-device-backups/xiao-esp32s3-20261109-010846/`，备份文件权限为 600。

按本包地址写入引导程序、分区表、应用，写入哈希及独立 `verify_flash` 三处均通过。重启后设备以 `Pico Key`、VID:PID `2e8a:10fe` 枚举，实际 CTAP GetInfo 和 USB HID ping 均通过。未执行整片擦除、独立 eFuse 烧录命令或凭据注册；固件自动 eFuse 初始化见上方更正。此后本地工具已记录成功注册及签名登录，用户表示用过 TTP223 和 BOOT，但是否分别完成确认未独立测量。以上实物记录晚于固件包生成时间，包内“未实测”字段记录的是生成时状态。
