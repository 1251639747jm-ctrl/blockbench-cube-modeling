# 可选工具接口

在技能目录执行。下列命令均以 `python scripts/colorwork.py` 开头，示例省略此前缀。只运行需要的命令，输出用新路径。遇到依赖问题用 `doctor` 排查，可加 `--plugin-dir 路径`。

普通接头只需 Python 标准库。生成平面件时按项目传入 `texture_size`。曲线和面板用 NumPy、Pillow、SciPy 和 Shapely 2，三维布尔另需 manifold3d。

## curve 和 panel

```text
curve curve.json --out band.bbmodel --seams band.json
panel panel.json --out panel.bbmodel --seams seams.json
```

弧带用等宽等厚截面。给有序 `points` 或二次曲线 `quadratic`，二选一。UV 沿累计弦长分配，检查内弯搭接的纹样。

```json
{"quadratic":[[-6,1],[0,-2],[6,1]],"segments":4,"budget":4,"width":1.8,"thickness":0.45,"uv":[0,2,32,6]}
```

面板以 `origin` 和正交单位轴 `u,v` 定平面，`u×v` 向外。外环和各孔分别按顺序给点。

```json
{"outer":[[0,0],[8,0],[10,4],[8,9],[1,8]],"holes":[[[3,3],[3,5],[5,5],[5,3]]],"thickness":0.7,"rim_width":0.48,"tolerance":0.07,"base":"#486ab3","rim":"#c49a4c","budget":100}
```

- 默认内填略低。单材质齐平用 `flush_fill:true`，异色镶嵌分区。锐角短平口由 `cut_setback` 和 `cut_min_turn` 控制。
- `fill_direction:[dx,dy]` 定内填长轴，可配 `fill_uv:{"origin":[0,0],"density":1}`。UV 须在 `texture_size` 内。并入主工程时同步世界变换、纹理索引和 UV。
- 多片用 `panels` 数组和唯一 `id`。在 `interfaces` 中声明 `{"kind":"edge","a":"A","b":"B","expected_edge":[[0,0,0],[1,0,0]]}`，或用 `kind:"inlay"` 检查嵌片 a 对承载面 b 的覆盖与接触。

## seams 和 reduce

```text
seams panel.bbmodel seams.json --report check.json
reduce solid.bbmodel --protect seams.json --out reduced.bbmodel
```

优先用生成器的清单。手写见 [静态接头核查](shared-edge-construction.md)。返回 0 表示所查项通过，1 为超差，2 为输入错误。

- `sections` 各项含 `id,cubes,axes,width,thickness`，宽厚轴按局部 X/Y/Z 编号 0/1/2。面板总装加 `--require-assembly`。
- 完整立体核查见 [整体实体](shared-edge-construction.md)。数值测试见 [test_assembly.py](../scripts/test_assembly.py)。
- `reduce` 只合并静态单图集上同组、同名、同旋转、六面同材质且完整端面相接的块。`--protect` 跳过登记的接头块，保留输出的 `remap`。复核形体和画面后采用。

## 可选的雕色与限色烘焙

仅在需要分色构形、批量烘焙或核对限定色板时使用。普通建模与局部换色可跳过。

- 区分结构与光影。影响轮廓、遮挡或需独立编辑的嵌条用几何，平面细纹优先用 UV。齐平镶嵌沿承载面分区，避免叠面。
- 横过折脊按实际共边切换明暗，顺着长脊或弧面按连续位置取色。高光断裂先查折面与 UV 朝向。

### prepare、bake 和 verify

适用于静态可见、可导出的 Cube 副本。一张扁平内嵌 PNG，逐面 UV，启用面各自为不透明纯色。保留原工程中的动画、图层和已绘纹样。示例密度只用于工作底稿。

```text
prepare solid.bbmodel --density 8 --max-size 4096 --out flat.bbmodel
bake flat.bbmodel --density 8 --recipe recipe.json --out baked.bbmodel
verify baked.bbmodel --density 8 --baseline solid.bbmodel --recipe recipe.json
```

以实测底色为键，色阶从暗到亮，平涂给一色。`light` 指向光源。`profiles` 可省略，定向色带用模型单位，环形亮带指定中心、平面和角度。

```json
{"limit":6,"light":[-0.42,0.78,0.47],"materials":{"#486ab3":["#192b52","#486ab3","#96c5ef"],"#c49a4c":["#78552e","#c49a4c","#fff0a6"]},"profiles":{"#486ab3":{"mode":"band","axis":[0,1,0],"range":[0,9],"strength":0.8},"#c49a4c":{"mode":"ring","axes":[0,1],"center":[4,4,0],"angle":125,"strength":0.7}}}
```

`verify` 在重排前核对几何、层级、色阶、密度与独立 UV 岛留边。离线烘焙的明暗和遮挡对应当前姿态。

## pack 和 check-size

```text
pack baked.bbmodel --size 32 --out final.bbmodel
check-size final.bbmodel --size 32
```

32 仅为命令示例。显式传入实际边长，避免脚本回退到默认值。无法无损装入时先复用色格与纹样，按允许范围调整 UV。检查分辨率、内嵌 PNG、隐藏图层和逐面引用，重开工程核对显示。

## native

仅在需要原生视图或指定插件时使用。Node 22+ 与独立桌面 Blockbench，临时配置目录，调试地址限 `127.0.0.1`。以下端口换成本次空闲端口。

```text
native inspect --port 9237
native views --port 9237 --model final.bbmodel --out-dir views
native palette --port 9237 --spec gradients.json --out swatches.json --gradient colour_gradient_generator.js
native shade --port 9237 --model flat.bbmodel --recipe recipe.json --out-dir stages --workshop basecolor_workshop.js
```

先确认测试实例空白，只关闭自己打开的项目与实例。`views` 输出模型坐标的前、后、右、斜视，按需补拍。`palette` 输入形如 `[{"name":"铜金","low":"#78552e","high":"#fff0a6","count":4}]`。使用 `shade` 结果时给 `bake` 加 `--native stages`，保留配方、两张阶段图和 `receipt.json` 供核验。使用离线方案时如实注明。
