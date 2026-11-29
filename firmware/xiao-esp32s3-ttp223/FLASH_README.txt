首次启动说明更正：固件会在 eFuse KEY3、KEY4 为空时自动写入设备密钥，并设置密钥及用途的写保护，不能通过擦除 Flash 撤销。未运行 eFuse 烧录命令不代表固件运行时不会写 eFuse。

XIAO ESP32S3 (standard 8MB) + TTP223

接线：VCC→3V3、GND→GND、SIG→D8/GPIO7（不是D7）。模块为非自锁、高有效。
状态灯：GPIO21单色低有效。空闲灭，活动/等待可亮或闪烁；已保存亮度0时灭。
BOOT确认和原有长按保留。TTP触摸并松开才确认，启动等待1000ms、去抖30ms。

进入下载模式：按住BOOT，点按RESET后松BOOT，或按住BOOT再插入USB数据线。
在本目录执行，PORT替换为实际串口：

首次完整安装（先核对原有固件和需要保留的数据布局）：
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash --flash_mode dio --flash_freq 80m --flash_size 8MB 0x0 bootloader.bin 0x8000 partition-table.bin 0x20000 pico_fido_xiao_ttp223.bin

已有同分区布局、匹配8MB引导程序的Pico FIDO XIAO，仅更新应用：
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash 0x20000 pico_fido_xiao_ttp223.bin

本包8MB/DIO/80MHz、不启用PSRAM，未启用Secure Boot，未附用户签名。
分区沿用原布局：应用0x20000/1MiB，凭据区0x200000/1MiB，额外Flash未扩展。
不执行erase_flash，不直接写NVS或凭据区；若原来Arduino/MicroPython等不同布局，应先核对和备份数据。
勿混用ESP32-S3 Zero包中的引导程序、应用和配置。

烧录后重新启动，使用项目 tools/fido-local 本地验证网页：先注册、再登录，检查UP与签名。
测试TTP223时不要按BOOT。单色灯无法区分RGB颜色，按浏览器提示操作。
本包目标为标准XIAO，不使用Sense的SD/SPI扩展；D8占用冲突需先核对。

IDF5.5.1完整编译、映像校验、输入39项、LED5项、配置生成及BLE宿主测试通过。
未连接、烧录或实测实体开发板；触摸、状态灯、USB/FIDO及BLE实际行为仍需验证。
xiao_source_changes.patch仅表示相对先前本工作区Zero版本的XIAO适配，不含所有上游到当前工作区的先前修改。
manifest.json、源码哈希、实际sdkconfig、flasher_args和日志记录本次来源；SHA256SUMS.txt供校验。
