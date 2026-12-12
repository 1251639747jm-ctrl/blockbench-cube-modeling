# 共边与截面

## 由外边反推 Cube

从本次参考取得世界边 `[P0,P1]`。两侧共用它，各取本片的单位外法向 N、长度 L、厚度 t。N 与边正交，D 从边指向本片内部。

```text
X = normalize(P1-P0)
V = N × X
D = +V 或 -V
R = [X V N]                     # 三个列向量
S = [|P1-P0|, L, t]
C = (P0+P1)/2 + D*L/2 - N*t/2
origin = C
from = C-S/2
to = C+S/2
```

有父组时先转回组内坐标。Blockbench 此流程用 `Rz·Ry·Rx`，SciPy 可用 `Rotation.from_matrix(R).as_euler('xyz', degrees=True)`。按实际八角点复核。内边从 `P0-N*t` 到 `P1-N*t`，据此补内角。长边对多段时先切出共同端点，局部重叠不能算完整共边。

## 按部位取截面

- 硬表面先用端视、背视定厚度。长直段通长，斜边向内填，孔边保留内壁。镜像前先核对一侧的折角、收尖与支撑。

- 发束、袖腿逐列保留各自转折高度，分别约束宽厚。根部接实，袖口统一端面，关节留足绑定长度。
- 手按腕口、掌向、拇指和弯指缺口核对左右手性。鞋看踝、跟、脚背、鞋头与接地面。饰带随承载面更新走向和 UV。
- 有参考 Mesh 时隔离对应部件，留源顶点或轮廓、尺度与坐标变换。镜像后检查法线、遮挡和外展方向。

## 静态接头核查

在本技能目录运行 [只读检查](../scripts/audit_shared_edges.py)。清单示意如下，替换实际 UUID 和坐标。

```json
{"rotation_order":"ZYX","tolerance":0.00001,"seams":[{"id":"折点","a":"UUID-A","b":"UUID-B","edge_a":[4,5],"edge_b":[6,7],"expected_edge":[[0,0,0],[1,0,0]]}]}
```

```text
python scripts/audit_shared_edges.py 模型.bbmodel 接头.json --report 结果.json
```

角点位值 1、2、4 对应 X、Y、Z 上界，端点只差一位。两组索引可一起省略。用 `expected_edge` 指定目标边，避免误认另一条重合边。保留报告中的文件指纹、UUID、世界端点和误差，配合原生近景。缩放、膨胀或动画另查原生变换后的角点。

## 整体实体

验收完整立体结构时，从参考截面独立定义 `solid_target`，用凸体 `cells` 的并集扣除 `voids`，各体给出 `vertices` 与 `faces`。加 `--require-solid` 核对全部 Cube 的超出、缺体和连通性。可用 `solid_envelopes` 定位越界。平面色区和折面接口用 `assembly.regions`、`assembly.interfaces` 与 `--require-assembly`。局部、总装、运动和游戏内表现分别验证。
