首次启动说明更正：固件会在 eFuse KEY3、KEY4 为空时自动写入设备密钥，并设置密钥及用途的写保护，不能通过擦除 Flash 撤销。未运行 eFuse 烧录命令不代表固件运行时不会写 eFuse。

ESP32-S3 Zero + TTP223 / 当前工作区固件

VCC→3.3V、GND→GND、SIG→GPIO7。模块需为非自锁、触摸高/松开低。
默认启动等待1000ms、轮询10ms、去抖30ms。已按住的输入需稳定松开后重新触摸，松开才确认。
BOOT确认/配对长按保留；TTP223不触发BOOT专属长按/OTP。

当前目录包含：pico_fido_ttp223.bin（应用）、bootloader.bin、partition-table.bin。
已有相同分区布局的Pico FIDO设备只更新应用0x20000。进入下载模式后执行：
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash 0x20000 pico_fido_ttp223.bin

空板首次安装，在此目录执行：
python -m esptool --chip esp32s3 --port PORT --before no_reset --after hard_reset write_flash --flash_mode dio --flash_freq 80m --flash_size 4MB 0x0 bootloader.bin 0x8000 partition-table.bin 0x20000 pico_fido_ttp223.bin

PORT替换为实际串口。按住BOOT，点按RESET，再松BOOT可进入下载模式。
命令不包含erase_flash，不写凭据区0x200000及NVS；已有设备须先确认分区布局一致。
当前构建4MB Flash、Secure Boot未启用，产物未附用户签名。

输入主机测试39项（含双有效电平38项+原生回归1项）ASan/UBSan通过；完整IDF5.5.1编译和映像校验通过。
BLE帧及4项Python单元测试通过。未执行设备烧录，未做真实TTP223触摸/FIDO登录实测。

配置可在源码pico-keys-sdk/src/button_config.h修改后重编译。BUTTON_USE_TTP223=0恢复原生后端，只保留实际接线电极。
ttp223_source_changes.patch仅包含本次TTP适配，依赖该工作区已有BLE/SDK修改；不是从干净上游复现所有改动的完整补丁。
manifest.json和build_source_hashes.json记录实际构建来源与二进制哈希。
