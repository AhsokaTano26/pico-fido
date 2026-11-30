# ESP32-S3 Zero · TTP223 固件

此工作区已适配外接 TTP223，默认 **GPIO7 数字输入、高有效、非自锁**。ESP32 不再对 GPIO7/8/9/14 启动原生电容扫描。现有 USB FIDO 和 BLE 配置保留，BOOT 仍能确认，并保留其长按配对/OTP职责；TTP223只用于触摸确认。

## 接线与模块模式

| TTP223 丝印 | ESP32-S3 Zero |
|---|---|
| VCC | **3.3V** |
| GND | GND |
| SIG / OUT / I/O | **GPIO7** |

按模块实物丝印接线。模块应为 **direct / momentary（非自锁）**：空闲低电平，触摸高电平，松开低电平。照片不能确定模块的焊盘选项，装配前用实物验证。拆弯排针、从背面焊线的外壳方案不会改变电气接法。

输入每10ms轮询，触摸和松开均去抖30ms。TTP223上电稳定等待1000ms，随后至少一个去抖窗口后才可就绪。进入等待确认时，已经按住或还在去抖的输入不会被当成一次新触摸；短暂松开抖动不能重新就绪，须稳定松开后再次触摸、再稳定松开。启动脉冲、超时、取消不产生确认。

这沿用项目原有用户在场策略及短时确认复用机制，不修改FIDO协议、凭据格式、PIN或分区。黄色提示时触摸并松开；长按TTP223不会替代BOOT的配对操作。

PIV 候选另提供独立的日常/严格触摸策略及 RGB 灯效，见[单用户设备控制](piv-device-controls.md)。PIV 缓存不与 FIDO 共用。

## 配置位置

`pico-keys-sdk/src/button_config.h`：

```c
#define BUTTON_USE_TTP223 1
#define BUTTON_TTP223_GPIO 7
#define BUTTON_TTP223_ACTIVE_LEVEL 1
#define BUTTON_TTP223_STARTUP_MS 1000
```

默认下拉，未接模块时空闲。若所购模块确实为低有效，可把`BUTTON_TTP223_ACTIVE_LEVEL`改为0再编译，固件会改用上拉。**自锁模式需要先在模块上改成非自锁**，不能仅靠翻转有效电平适配。

换用原生电容顶盖时，将`BUTTON_USE_TTP223`改为0，并将`BUTTON_TOUCH_GPIOS`只保留实际连接的电极，例如`7`；重新编译。该列表在TTP模式下不会被初始化或扫描。

GPIO初始化失败或配置与BOOT/USB/已配置LED冲突时，TTP输入关闭，BOOT保留。改变GPIO前检查实际主板引脚及其他外设占用。

## 构建

使用 **ESP-IDF5.5.1** 和当前仓库`sdkconfig`，目标ESP32-S3、4MB Flash，BLE按现有配置启用。不要复用来自其他主机的旧`build`缓存：

```sh
. /path/to/esp-idf/export.sh
idf.py -B build-ttp223 -D IDF_TARGET=esp32s3 -D ENABLE_FIDO_BLE=ON build
```

主机输入测试（编译真实`button.c`，只替换GPIO、时钟和事件队列等硬件边界）：

```sh
bash tests/button/run.sh
bash tests/ble/run.sh
python3 -m unittest discover -s tests/ble -p 'test_*.py'
```

## 下载与烧录

**首次启动会自动写入 eFuse。** 固件的 `otp_platform_init()` 会在 KEY3、KEY4 为空时生成并写入设备密钥，并设置密钥及用途的写保护。这些 eFuse 变化不可由擦除 Flash 撤销。未运行 eFuse 命令行工具不代表固件运行时不写 eFuse；此前“不写 eFuse”的笼统说明不准确。2026-11-10 的 Zero 实物启动日志已确认此行为。

[本次固件包](../../firmware/esp32s3-ttp223.zip)包含应用、引导程序、分区表、实际构建配置、源码哈希和验证记录。[应用固件](../../firmware/esp32s3-ttp223/pico_fido_ttp223.bin)用于相同分区布局的应用更新。这里的构建未连接开发板、未烧录、未擦除闪存或写eFuse。

先在板上按住BOOT，点按RESET，再松开BOOT，进入下载模式；选择出现的USB串口。命令中的`PORT`替换为实际端口，macOS通常形如`/dev/cu.usbmodem…`，Windows通常为`COM…`。

**已经使用本项目相同分区表的设备：只更新应用**，地址由本次实际分区表确认是`0x20000`：

```sh
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash 0x20000 pico_fido_ttp223.bin
```

**首次在空板安装**，在解压后的固件目录执行：

```sh
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash --flash_mode dio --flash_freq 80m --flash_size 4MB 0x0 bootloader.bin 0x8000 partition-table.bin 0x20000 pico_fido_ttp223.bin
```

上述地址来自本次构建的`flasher_args.json`，不包含`erase_flash`，不写凭据分区`0x200000`或NVS。已有设备的升级前提是分区布局一致；若设备原来使用其他固件，应先核对其存储布局及需要保留的数据。当前`sdkconfig`未启用Secure Boot，产物未附用户签名。

## 验证范围

主机测试覆盖44个TTP223案例（高/低有效各22个）及1个原生电容回归；包含预按住后短松开抖动、请求在两次采样之间开始、启动结束边界、正常触摸/松开、超时/取消、输入独立性、BOOT专属长按和GPIO失败。均使用ASan/UBSan。

完整ESP-IDF编译、固件容量及映像校验结果在固件包内记录。BLE帧测试及4个Python单元测试通过。**尚未做真实TTP223模块/ESP32硬件触摸和FIDO登录实测**；烧录后应验证空闲、触摸、松开、预按住、超时及取消，并确认BOOT仍可操作。
