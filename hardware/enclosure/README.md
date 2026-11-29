# ESP32-S3 Zero FIDO 亚克力外壳 · R1

**新版入口：[R2 · 23.5 mm 方形 TTP223 内嵌版](r2/README.md)**。用户已改为开窗近齐平、拆排针软线连接；R2 另提供 **仅 TTP223 的六片生产包**。以下 R1 外贴小模块方案作为旧版保留，与 R2 板件不混装。

本版按用户最终要求提供 **共用底壳 + 两块可替换顶盖**：

- **A：外贴 TTP223**，模块感应面在亚克力外侧，三根线从顶盖进入外壳。
- **B：原生电容检测**，顶盖开 Ø10 mm 触摸口，内侧约 Ø14 mm 铜片由绝缘托片支撑。

本体 **48 × 30 × 12 mm**，透明 PMMA，六层名义厚度 2 mm 的板材叠层，四颗 M2 螺丝固定。螺丝头、螺母和外置模块会增加总包络高度。主板按 **微雪 ESP32-S3 Zero、未焊排针** 设计，采用 USB-C 数据线连接。

## 两款六张渲染图

[打开全部渲染图](output/renders/index.html)，或[下载六图与场景文件](output/FIDO_R1_6renders.zip)。每款分别提供成品、零件拆分平铺、按装配顺序堆叠的爆炸图。

| 视图 | A：外贴 TTP223 | B：原生电容检测 |
|---|---|---|
| 成品装配 | [高清原图](output/renders/A_TTP223_assembled.png) | [高清原图](output/renders/B_native_assembled.png) |
| 零件拆分平铺 | [高清原图](output/renders/A_TTP223_parts_flat.png) | [高清原图](output/renders/B_native_parts_flat.png) |
| 拆分堆叠爆炸 | [高清原图](output/renders/A_TTP223_exploded_stack.png) | [高清原图](output/renders/B_native_exploded_stack.png) |

`output/renders/FIDO_R1_render_suite.blend` 包含六个独立场景。亚克力件来自已有 CAD 网格，虚线、引线和文字为装配辅助注释；TTP223 的芯片、感应区和紧固件外观为参考示意。图中没有新增需要加工的零件。

![两种顶盖的装配预览](output/preview/assembly_options.png)

![尺寸说明](output/preview/dimensions.png)

## 文件

| 文件 | 用途 |
|---|---|
| `output/FIDO_R1_6renders.zip` | 两款六张高清 PNG、离线浏览页面和可编辑 Blender 场景 |
| `output/panelized/FIDO_R1_panel_129x99mm_gap3mm.dxf` | **推荐下单文件**：8 片零件拼在同一张图，最大外框 129 × 99 mm，净间距 3 mm |
| `output/JLC_acrylic_panelized_R1.zip` | 单文件拼版 DXF 与中文下单参数 |
| `output/panelized/panel_preview.png` | 拼版预览；标签、尺寸箭头仅在预览中 |
| `output/JLC_acrylic_cut_files_R1.zip` | 7 张独立 DXF 和数量说明，仅加工文件 |
| `output/cut/*.dxf` | 1:1、单位 mm、只有切割轮廓 |
| `output/step/assembly_A_TTP223.step` | A 方案装配，含官方主板参考和模块包络 |
| `output/step/assembly_B_native.step` | B 方案装配，含官方主板参考、托片和电极示意 |
| `output/step/exploded_B_native.step` | B 方案爆炸装配 |
| `output/step/01_*.step` 至 `06_*.step` | 单件精确实体模型，可进一步编辑 |
| `output/preview/enclosure_options.blend` | 两种方案的可编辑渲染场景，单位为米，1 mm = 0.001 m |
| `output/preview/parts.png`、`parts.svg` | 零件与数量对照，不是按屏幕比例切割的模板 |
| `output/validation.json` | 实体、轮廓、孔位和装配干涉检查结果 |
| `generate.py`、`draw_sheets.py`、`panelize.py`、`render_blender.py`、`render_suite.py` | 参数化源文件、图纸、单文件拼版和渲染脚本 |

STEP 中的板件是实体；预览中的 TTP223 颜色、芯片和感应面布局为示意，**不是已选定商品的精确模型**。不以该示意购买特定脚位的模块。

## 叠层和加工数量

| 自下而上 | 文件 | 厚度 | 一套外壳数量 | 作用 |
|---|---|---:|---:|---|
| L0 | `01_base` | 2 mm | 1 | 完整底板 |
| L1 | `02_support` | 2 mm | 1 | 板边承托，PCB 下方避空 |
| L2 | `03_locator` | 2 mm | 1 | PCB 侧向定位、USB 与走线通道 |
| L3、L4 | `04_upper_spacer_qty2` | 各 2 mm | **2** | 元件、USB、走线和电极托片避空 |
| L5-A | `05A_lid_external_TTP223` | 2 mm | 1，与 B 二选一安装 | 外贴模块，3.3 × 7.6 mm 穿线孔 |
| L5-B | `05B_lid_native_capacitive` | 2 mm | 1，与 A 二选一安装 | Ø10 mm 触摸口 |
| B 附件 | `06_native_electrode_carrier` | 2 mm | B 方案 1 | 16 × 16 mm 绝缘电极托片 |

两种顶盖都加工：**共 8 片**（7 种图纸，其中上部间隔框做两片）。不要将两块顶盖叠装。B 的电极托片固定在顶盖内侧，不是第七层外框。

加工使用[立创亚克力面板定制](https://www.szlcmb.com/productIntroduce/ykl.html)，属于板材外形与开孔加工。

### 一次上传、多款拼版（用户选定）

直接上传 `output/panelized/FIDO_R1_panel_129x99mm_gap3mm.dxf`，下单参数：

| 参数 | 填写值 |
|---|---|
| 面板款数 | **多款拼版** |
| 拼版最大外框 | **宽 129 mm × 高 99 mm** |
| 材料、厚度 | 透明亚克力 / PMMA，**2 mm** |
| 数量 | **1 套拼版**，已经包含 8 片，不要填写 8 套 |
| 图形间距 | 实际最小净间距 **3 mm**，满足不少于 2 mm |
| 印刷、背胶 | 不印刷、不整面背胶 |
| 生产稿 | 选择确认生产稿 |

两个上部间隔框、两种顶盖和原生电极托片均已放入同一张图。每个零件保持原尺寸，仅平移排版，没有缩放、共边、连接筋或把小件嵌进其他件内孔。拼版外围没有额外切割框，129 × 99 mm 指全部零件的包络。预览中的编号和尺寸箭头没有写入加工 DXF。

一次购买这张拼版即可，无需再另购独立 DXF 零件。原来的独立文件仍保留，供单件补做；若选择独立文件下单，按上表数量分款上传。ZIP 用于归集，不表示平台必须能自动识别整个压缩包。

- 材料：透明亚克力 / PMMA，名义厚度 2 mm。先确认板材实际厚度和切割能力。
- 螺丝孔：Ø2.4 mm 通孔；不攻丝、不沉头，用平垫片和螺母夹紧。
- DXF 已是实际尺寸，不按图片缩放，不自行加刀缝补偿，不加入尺寸线、丝印和参考模块轮廓。
- 定位层局部窄边较细，首件请工厂确认可加工；螺丝只轻锁，避免将亚克力压裂。
- R1 未做实物首件装配；先加工一套校核，不直接按预览批量生产。

## 共同结构

- 主板板边口袋名义约 **18.8 × 24.3 mm**，对名义 18 × 23.5 mm PCB 留侧向余量。
- 官方模型中 PCB 厚约 **1.6 mm**，PCB 底面放在 z=4 mm，上表面约 z=5.6 mm。底部承托框在板边提供支撑，不压芯片。
- 上部框对 PCB 边缘的名义搭接仅约 **0.11 mm**，会受切割公差影响，不能作为唯一固定手段。装配时用约 0.1 mm 的绝缘薄双面胶把 PCB 板边固定到下方承托框，必要时加局部软垫。胶不能覆盖天线或贴在芯片上；USB 插拔力应由固定后的板边承受。
- USB 方向为本图坐标 y=0。入口宽 **14 mm**、高 **6 mm**，位于 z=4–10 mm；金属插座最高约 z=8.85 mm。需用你实际的数据线检查胶头是否能插到底。
- 两个 **Ø5.5 mm** 操作孔对准板上 BOOT、RESET 按钮，孔下仍有约 4.8 mm 深度。可用绝缘钝头工具操作，实际按钮身份按板上丝印辨认。
- LED 位于透明顶盖下方，保留透光，不在其上贴遮光标签。
- 顶盖天线上方有 **10 × 6.5 mm** 避空窗；触摸区在板后方，导线沿左侧走线通道布置，不横跨天线。
- 本结构有 USB、操作孔和天线窗口，未设计防水密封。

## 顶盖 A：外贴 TTP223

适配目标是常见约 **15 × 11 mm** 的小型 TTP223 模块，**焊线连接、不装高排针**。型号名相同不代表板型一致；采购后需核对实物板宽、长度、厚度、接线孔位置、感应面方向。

模块定位参考区域：x=7.5–22.5 mm，y=32.5–43.5 mm。顶盖穿线孔位于接线侧 x=20.7–24 mm，y=34.2–41.8 mm；可在空白安装区域内调整模块的位置。用薄绝缘双面胶固定，焊点覆绝缘胶带，导线加固定点，感应区朝外。不要把裸焊点直接压在金属螺丝附近。

| TTP223 模块 | ESP32-S3 Zero |
|---|---|
| VCC / + | **3.3V** |
| GND / − | GND |
| OUT / I/O | GPIO7，数字输入 |

设为 **非自锁 / direct / momentary**，闲置低电平、触摸高电平、松开低电平。不同模块 A/B 焊盘命名可能不同，应按所购模块图纸设定，不能只凭字母猜测。[Tontek 原厂资料](https://www.tontek.com.tw/product/product2?idx=243&lang=en)说明芯片支持直接/翻转以及高/低有效选项。

**现有固件读取 ESP32-S3 原生触摸外设，不能直接读取 TTP223 OUT。** 使用此盖时，需要后续将 GPIO7 配置为数字输入并接入现有确认状态机：请求开始前已触发不能直接算确认，等待触摸后再松开才确认。此次只交付模型，未修改固件。

## 顶盖 B：原生电容检测

在 16 × 16 mm 绝缘托片上固定约 Ø14 mm 铜片或铜箔。铜面朝向 Ø10 mm 触摸窗口，手指接触窗口内的电极。托片放在顶盖内侧后部避空仓，用薄绝缘胶片固定；铜片背面和焊点绝缘，电极片不能悬空承受手指压力。

CAD 中托片位置 x=7–23 mm、y=30–46 mm、z=7.8–9.8 mm；电极面厚度 0.1 mm 仅作示意，胶层留有调整空间。铜片可略低于顶盖内侧平面，避免顶起顶盖。托片左侧缺口用于电极引线与焊点避让。

接线：**电极 → 510 Ω 串联电阻 → GPIO7**，电阻靠主板 GPIO。电极不接地。510 Ω 来源为[乐鑫 ESP32-S3 硬件设计指南](https://documentation.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)的推荐值；外露电极的静电保护与灵敏度仍应实测。

此盖复用现有原生电容读取；目前配置同时扫描 GPIO7、8、9、14。只连接一个电极时，应将 `pico-keys-sdk/src/button_config.h` 的 `BUTTON_TOUCH_GPIOS` 设为 `7`，避免未使用通道参与确认。此次未更改该文件。装好外壳后上电，启动校准期间不要触摸，验证触摸、松开、超时和取消行为。

## 物料与装配

| 物料 | 数量 | 备注 |
|---|---:|---|
| 亚克力板件 | 8 片包含两种顶盖 | 按前表加工 |
| M2 × 16 mm 盘头螺丝 | 4 | 实际长度结合板厚、垫片、螺母核对 |
| M2 螺母 | 4 | 可选防松螺母 |
| M2 平垫片 | 8 | 接触亚克力处可用尼龙垫片 |
| 约 0.1 mm 薄绝缘双面胶、绝缘胶带 | 少量 | 用于板边与承托框固定；必要时局部加软垫，不压芯片和天线 |
| A：TTP223 小模块、细软线 | 1、3 根 | 约 15 × 11 mm 小板；具体商品未锁定 |
| B：约 Ø14 mm 铜片/铜箔、510 Ω 电阻、细软线 | 各 1 | 铜箔属于电极，铜片可用绝缘托片承托 |

1. 按 L0、L1、L2 放置板件，将未焊排针主板放入定位层，USB 朝前。检查板背面焊点是否需要加局部绝缘或避让。
2. 干装确认后，用薄绝缘双面胶把板边固定到下方承托框，再放两片上部间隔框；根据实际板材厚度局部加软垫，确认没有明显晃动且不压元件。
3. 选择顶盖 A 或 B，先完成模块/电极接线、绝缘和固定，导线沿侧面通道进入主板接线点。
4. 干装顶盖，用实际 USB 数据线确认插接到位，检查两个按钮的操作孔、LED 和天线窗口。
5. 加垫片、螺母，四角均匀轻锁。不要用力拧紧来弥补板厚或元件干涉。
6. 首件实测触摸确认后，再考虑胶的永久固定和批量加工。

## 已完成的数字校核

`output/validation.json` 记录实际运行结果：7 种板件均为有效单实体、厚度 2 mm；7 张 DXF 单位为 mm、无审计错误且轮廓闭合；两套装配的板件与官方主板模型均无实体相交，板件之间无实体相交，四孔对齐。

`output/panelized/panel_validation.json` 记录拼版实测结果：最大包络 129 × 99 mm、8 个有效实体、最小件间净距 3 mm、DXF 轮廓闭合；与按原 STEP 零件平移得到的拼版几何差为零。

官方主板实体导入后的包络约 **18.017 × 24.743 × 4.850 mm**（包含伸出板边的 USB），而 PCB 名义尺寸是 18 × 23.5 mm。模型以官方 STEP 校核，**不是只按 PCB 长宽画一个空盒**。

尚未验证：采购板是否为同版、排针/焊点凸起、实际亚克力板厚、USB 胶头、TTP223 商品尺寸、胶的附着强度、触摸灵敏度、跌落与静电。数字无干涉不等于首件实测合格。

## 重新生成

依赖：Python 3.12、CadQuery 2.6.1、ezdxf 1.4.5、Matplotlib；渲染脚本使用 Blender 5.2。脚本可直接运行，不依赖固件构建环境。

```sh
python generate.py --reference /path/to/official-board.step
python draw_sheets.py
python panelize.py
blender -b -t 6 --factory-startup --python render_blender.py
blender -b -t 6 --factory-startup --python render_suite.py -- --metal --resume
```

六图脚本的 `--metal` 用于支持 Metal 的 Mac，其他设备可省略；`--resume` 保留已完成且尺寸正确的 PNG。未带 `--resume` 时会重新渲染全部六张。可追加 `--rerender-stack` 只重渲染两张堆叠爆炸图；爆炸图会按全部零件和标注的包络自动取景。

官方资料：[主板资源](https://docs.waveshare.com/ESP32-S3-Zero/Resources-And-Documents)、[二维尺寸图](https://files.waveshare.com/wiki/ESP32-S3-Zero/ESP32-S3-Zero-2D-size.jpg)、[STEP](https://files.waveshare.com/wiki/ESP32-S3-Zero/ESP32-S3-Zero_v2-138eb3753cf14afa3252058c380ca416.stp)。参考文件 SHA-256 和变换坐标已写入校核报告。
