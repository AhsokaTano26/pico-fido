# ESP32-S3 Zero 亚克力外壳设计稿

用户已于 2026-11-08 确认继续建模。

## 目标与约束

- 用于现有 FIDO 固件，主板按微雪 ESP32-S3 Zero 未焊排针版本设计。
- 真正的 PMMA 亚克力板，经立创面板定制加工，再叠层螺丝组装。
- 外形目标 48 × 30 × 12 mm，圆角矩形；六层，每层名义厚度 2 mm。
- 四颗 M2 贯穿螺丝；板边定位和绝缘软垫固定主板，主板不钻孔。
- USB-C 接线使用；保留 BOOT、RESET 操作空间和 LED 可视性。
- 用官方 STEP 校核元件位置、板厚和高度；允许为避免干涉作小幅内部调整。
- 用户最终要求：先做模型，同一底壳提供两块不同顶盖，一块外贴 TTP223，一块使用原有原生电容检测。
- 顶盖 A：TTP223 粘贴在亚克力外侧，感应面外露，带穿线孔；按约 15 × 11 mm 小板包络预留定位空间，焊线连接，不安装高排针。外壳本体 12 mm，模块另增加高度；实际模块尺寸下单前核对。
- 顶盖 B：原生电容检测，约 10 mm 圆形触摸窗口，内侧约 14 mm 铜片覆盖，16 mm 绝缘托片支撑，留接线通路。托片是附加件，不计入六层本体。
- A 接线 3.3V、GND、OUT→GPIO7，非自锁、触摸高电平、松开低电平。现有原生电容读取不能直接读取模块 OUT，交付说明中明确数字输入适配要求，本任务不修改现有固件。
- B 接线 电极→510 Ω→GPIO7，复用现有原生电容检测；仅接一个电极时应同步关闭未接电极的通道。装壳后需实测触摸与松开。
- 模块、电极、导线和紧固件避让天线；安装区不假定所有 TTP223 板型和感应区相同。
- 不更改现有固件文件，不下单、不付款、不发送供应商消息。

## 已比较的结构

1. 真实亚克力叠层：用户选定，符合材质要求，零件可拆换，需多层装配。
2. 透明树脂上下壳：可整体打印，但材料不属于 PMMA。
3. 打印底壳加亚克力顶盖：减少叠层，但混合材料和工艺。

## 交付与验证

逐层 DXF、STEP 装配与单件、装配预览、参数化生成源文件、物料及装配说明。校核封闭轮廓、零件实体有效性、孔位对齐、装配干涉、板边间隙、USB/按钮通路及天线避让。标明未做实物装配和电容触摸验证，不能用模型检查代替首次样件测试。

后续用户明确要求一次上传的「多款拼版」：将全部 8 片（两种顶盖均含）放入一张 DXF，图形净间距不少于 2 mm。实现采用 3 mm 净距，最大包络宽 129 × 高 99 mm，数量填 1 套拼版。单件几何不变，图纸内不放预览编号、尺寸线或额外外围切割框。

## 依据

- https://docs.waveshare.com/ESP32-S3-Zero/Resources-And-Documents
- https://files.waveshare.com/wiki/ESP32-S3-Zero/ESP32-S3-Zero-2D-size.jpg
- https://files.waveshare.com/wiki/ESP32-S3-Zero/ESP32-S3-Zero_v2-138eb3753cf14afa3252058c380ca416.stp
- https://www.szlcmb.com/productIntroduce/ykl.html
- https://www.szlcmb.com/serviceGuidelines.html
- https://documentation.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html
- https://www.touchkey-china.com/product/customized-capacitive-touch-springs
- https://www.3m.com.cn/3M/zh_CN/p/d/v000062627/
- https://www.tontek.com.tw/product/product2?idx=243&lang=en
