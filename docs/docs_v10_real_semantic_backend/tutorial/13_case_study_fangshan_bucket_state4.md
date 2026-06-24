# 13 FangShan_Bucket_state4 真实运行案例

本文记录 `FangShan_Bucket_state4.ply` 在当前 V10 实语义后端版本中的一次完整运行结果。

它的作用不是证明系统已经对所有数据都稳定成功，而是把一个真实大规模 PLY 输入的运行过程、输出指标、质量判断和风险解释固定下来，方便后续版本横向对比。

---

## 1. 案例定位

本案例对应的用户要求是：

> 在 `D:\2510wyb\Blender\BlenderProjects\test260624_01` 文件夹内有 `FangShan_Bucket_state4.ply`，请运行代码项目，不要自行调整，完整给出当前版本的运行结果和指标评测，输出内容也全部存入这个文件夹内。

因此本案例有几个重要约束：

1. 不手动删除点。
2. 不人工框选目标。
3. 不临时调参追结果。
4. 输入是 `.ply`，不是已经整理好的 `.blend`。
5. 输出必须落在同一个测试工程文件夹内。
6. 结果评估以当前项目自动指标为准。

也就是说，这次案例检验的是当前自动流水线，而不是人工辅助清理能力。

---

## 2. 输入数据

输入文件：

```powershell
D:\2510wyb\Blender\BlenderProjects\test260624_01\FangShan_Bucket_state4.ply
```

输入文件体量：

```text
file_size_mib: 644.09
vertices:      12,751,602
faces:         25,467,758
has_mesh:      true
has_vertex_color: true
```

这说明该输入不是纯点云 PLY，而是带有面片结构的网格数据，并且保留了顶点色。

这一点非常关键：

1. 如果输入有面片，系统可以做 face-id 回投、面级 mask 和 mesh 输出。
2. 如果输入只有点而没有面，当前 V10 流水线不能直接做同样的面级处理，需要先增加点云重建或点级分割分支。
3. 如果输入有顶点色，最终输出可以继续保留真实颜色，不需要强行套用人工材质。

---

## 3. 实际运行命令

本次官方结果使用的是第二次完整运行目录 `FangShan_Bucket_state4_current_run_v2`。

命令形态如下：

```powershell
cd D:\2510wyb\Blender\GS_Excavator_Cleaner_v01_260622

.\scripts\run_auto_clean.ps1 `
  -InputPly "D:\2510wyb\Blender\BlenderProjects\test260624_01\FangShan_Bucket_state4.ply" `
  -NormalizedObjectName FangShanBucketState4PLY `
  -OutDir "D:\2510wyb\Blender\BlenderProjects\test260624_01\FangShan_Bucket_state4_current_run_v2" `
  -Backend hf_grounded_sam `
  -Views 1 `
  -Resolution 256 `
  -ProbeViews 1 `
  -ProbeResolution 64 `
  -Device cpu
```

参数含义：

```text
-InputPly
  输入 PLY 文件。脚本会先自动导入 Blender 并生成 normalized .blend。

-NormalizedObjectName
  导入 Blender 后的对象名。后续管线通过这个名字定位待处理网格对象。

-OutDir
  所有输出、报告、日志、诊断图和中间结果的保存目录。

-Backend hf_grounded_sam
  使用真实 HuggingFace 语义后端，而不是 mock 后端。

-Views 1
  本次为了验证当前版本，用 1 个正式语义视角。

-Resolution 256
  正式语义渲染分辨率。

-ProbeViews 1
  可视性探测视角数量。

-ProbeResolution 64
  可视性探测分辨率。

-Device cpu
  真实语义模型在 CPU 上运行。
```

这里需要特别说明：这不是质量上限配置，而是一次保守、可复现、低资源的真实后端检查。更高质量版本应使用更多视角、更高分辨率和 GPU。

---

## 4. 第一次运行为什么不作为官方结果

本案例中曾出现一个 `current_run` 目录，但它不是最终官方结果。

原因是 PowerShell 中使用了类似：

```powershell
2>&1 | Tee-Object ...
```

的日志捕获方式。Blender / Python / tqdm / HuggingFace 在正常运行中会向 stderr 输出进度、警告或下载信息。PowerShell 将部分 stderr 记录包装成 `NativeCommandError`，导致脚本日志看起来像异常，并且第一次运行只形成了部分输出。

因此第一次目录被判定为：

```text
partial / incomplete run
```

正式评估使用第二次完整运行目录：

```text
D:\2510wyb\Blender\BlenderProjects\test260624_01\FangShan_Bucket_state4_current_run_v2
```

后续对比和回归应该以 `current_run_v2` 为准。

---

## 5. PLY 自动导入阶段

输入是 `.ply`，所以流水线首先执行自动导入。

生成的标准化 Blender 文件大致为：

```text
FangShan_Bucket_state4_current_run_v2\input_normalized.blend
```

标准化后的文件体量：

```text
normalized_blend_size_mib: 846.69
```

这一阶段完成了：

1. 读取 PLY。
2. 在 Blender 中创建网格对象。
3. 保留面片结构。
4. 保留顶点色属性。
5. 保存为后续流水线统一使用的 `.blend`。

这个阶段的重要意义是：

```text
.ply 输入路径
  ↓
自动导入 Blender
  ↓
统一转换成 .blend/object 处理模型
```

这样用户后续既可以输入 `.blend`，也可以输入 `.ply`，管线内部统一走 Blender 对象处理。

---

## 6. 粗候选阶段结果

粗候选阶段的目标是先尽量保留目标主体，而不是过早精删。

本次关键指标：

```text
input_faces:             25,467,758
coarse_selected_faces:   17,562,904
selected_ratio:          0.689613
main_component_ratio:    0.984285
bbox_input_volume_ratio: 0.017346
faces_per_voxel:         167.382123
bbox_occupancy:          0.005560
```

解释如下。

### 6.1 selected_ratio

```text
selected_ratio = coarse_selected_faces / input_faces
               = 17,562,904 / 25,467,758
               = 0.689613
```

含义是粗候选保留了约 68.96% 的输入面。

这看起来比例较大，但它符合第一阶段的优先级：

```text
宁可多保留一些可疑目标面，也不能把挖掘机主体切坏。
```

如果这个比例极低，风险是目标被漏删。

如果这个比例极高，风险是环境残留过多。

当前比例说明系统做了明显裁剪，但不是极严格裁剪。

### 6.2 main_component_ratio

```text
main_component_ratio = 0.984285
```

含义是粗候选中最大连通主体约占 98.43%。

这说明输出主体大部分是连在一起的，不是一堆散乱碎片。但它没有超过当前 warning 阈值 `0.995`，所以验收报告中给了一个 warning。

这个 warning 不等于失败，它表达的是：

```text
主体基本集中，但还可能存在少量弱连通碎片或目标附属区域。
```

### 6.3 bbox_input_volume_ratio

```text
bbox_input_volume_ratio = 0.017346
```

含义是候选 bbox 相对于输入整体 bbox 的体积占比很小。

这通常是好信号，因为复杂重建中环境范围往往远大于目标本体。如果候选 bbox 仍然接近全场景 bbox，说明环境大块被保留的风险较高。

### 6.4 faces_per_voxel 与 bbox_occupancy

```text
faces_per_voxel = 167.382123
bbox_occupancy  = 0.005560
```

这些指标用于描述候选区域的空间密度与体素占用情况。

它们不是单独决定成败的指标，而是辅助判断：

1. 是否是稀疏环境点。
2. 是否是局部密集目标。
3. 是否 bbox 虚胖。
4. 是否存在过度扩张。

本案例中候选区域仍然是一个比较集中的高密度目标区域。

---

## 7. 可视性探测阶段

本项目此前发现一个关键问题：

```text
直接从全场景外部渲染，经常看不到挖掘机。
```

原因是很多 3DGS 重建会形成类似“荷包蛋”的结构：

```text
外层大范围天空 / 背景 / 场景面
  包住
内部目标挖掘机
```

从外部渲染时，视觉模型看到的可能是天空壳、地面壳或环境碎片，而不是挖掘机。

因此当前策略不是直接全场景语义分割，而是先做可视性探测，判断是否应该启用候选区域渲染。

本案例可视性指标：

```text
selected_mode: candidate_only
visibility_risk: low
reason: small_full_scene_candidate_fraction
occlusion_ratio: 0.558824
full_candidate_fraction: 0.010497
full_visible_candidate_pixels: 15
candidate_visible_pixels: 34
enough: false
```

### 7.1 selected_mode: candidate_only

这说明系统最终选择：

```text
只渲染粗候选目标区域
```

而不是渲染全场景。

这是当前 V10 中非常重要的修正。

### 7.2 full_candidate_fraction

```text
full_candidate_fraction = 0.010497
```

含义是在全场景可见像素中，属于候选目标的比例非常低，约 1.05%。

这说明如果直接对全场景画面做语义分割，视觉模型能看到的目标信息很少，结果很容易失败。

### 7.3 occlusion_ratio

```text
occlusion_ratio = 0.558824
```

它表示候选渲染与全场景渲染之间存在明显可见性差异。

这不是单纯证明“有壳”，而是在工程上说明：

```text
全场景外部视角下，候选目标可见性受到明显影响。
```

因此选择 candidate-only 是合理的。

---

## 8. 真实语义阶段结果

本次使用真实语义后端：

```text
backend: hf_grounded_sam
device:  cpu
sam_model: base
```

语义阶段状态：

```text
status: ok
failed_views: 0
zero_mask_views: 0
views_with_boxes: 1
total_boxes: 3
retries: 0
```

这说明模型推理正常完成，没有视角失败，也没有出现空 mask。

关键 mask 指标：

```text
mask_pixels: 785
mask_ratio: 0.011978
semantic_score: 0.430685
```

解释：

1. `mask_pixels` 是当前视角中被模型判断为目标的像素数量。
2. `mask_ratio` 是 mask 像素占图像像素的比例。
3. `semantic_score` 是语义诊断的综合分，不等同于最终验收分。

本案例的 mask 比例不大，说明目标在 256 分辨率、1 视角下仍然只占画面一小部分。

所以这次真实语义结果的作用更像是：

```text
提供目标存在和位置的语义证据
```

而不是完全取代几何粗候选。

---

## 9. Face-id 回投与 face probability

由于渲染时保存了 face-id buffer，所以 2D mask 可以回投到 3D 面片。

本案例 face probability 指标：

```text
visible_faces:       542
hit_faces:           149
visible_face_ratio:  0.00002128
hit_face_ratio:      0.00000585
hit_visible_ratio:   0.274908
mean_probability:    0.274908
max_probability:     1.0
```

这些数字需要谨慎解释。

### 9.1 visible_faces 很少

输入有 25,467,758 个面，但当前 1 个低分辨率视角中真正被 face-id 采样到的面只有 542 个。

这说明：

```text
当前语义证据覆盖面很有限。
```

原因包括：

1. 只用了 1 个视角。
2. 分辨率只有 256。
3. 输入面数巨大，很多小面不会被像素采样到。
4. 候选目标在画面中占比不大。

所以不能把这次 face probability 理解为“全模型逐面语义判断已经很充分”。

### 9.2 hit_visible_ratio

```text
hit_visible_ratio = 0.274908
```

含义是在可见 face 中，大约 27.49% 被 mask 命中。

这说明语义模型确实在可见区域中给出了有效命中，但覆盖范围有限。

### 9.3 为什么最终结果仍然可接受

因为当前阶段的最终输出不是只依赖语义 mask。

实际决策更接近：

```text
几何/颜色粗候选负责完整性
语义模型负责验证和局部约束
自动质检负责验收与风险提示
```

在本案例中，最终结果主要由粗候选完整性保证，语义结果作为真实后端检查和诊断依据。

---

## 10. 最终输出结果

最终输出对象：

```text
clean_output.blend
```

或同目录下自动生成的清理后 Blender 文件。

关键输出指标：

```text
output_file_size_mib: 1426.28
clean_vertices:        8,883,133
clean_faces:           17,562,904
expected_clean_faces:  17,562,904
face_count_delta:      0
visible_mesh_count:    1
clean_object_visible:  true
has_vertex_color:      true
source_hidden_viewport: true
source_hidden_render:   true
```

这些指标说明：

1. 输出 mesh 面数与 mask 选择面数完全一致。
2. 输出对象可见。
3. 输出只有一个可见清理对象。
4. 顶点色被保留。
5. 原始输入对象已经隐藏，避免用户打开文件时混淆。

其中 `face_count_delta = 0` 很重要。

它说明：

```text
算法选中的 face 数量
  和
Blender 最终输出对象中的 face 数量
完全一致。
```

这避免了“报告说保留了多少，但文件里实际不是那个结果”的问题。

---

## 11. 自动验收结果

最终自动验收：

```text
accepted: true
risk:     low
score:    0.930948
hard_failures: 0
warnings: 1
```

唯一 warning：

```text
main_component_ratio below 0.995
actual: 0.984285
```

解释：

1. 没有 hard failure，所以结果可接受。
2. 风险等级是 low。
3. 综合分约 0.931。
4. warning 指出最大连通主体比例没有达到非常严格阈值。

这类 warning 对第一阶段非常有价值，因为它不直接否定结果，而是提示后续人工查看或版本改进时应该关注：

```text
是否还有少量孤立碎片
是否有弱连接区域
是否有附属目标被保留
是否某些目标部位只通过稀疏连接挂在主体上
```

---

## 12. 本案例的正确结论

本案例可以得出的结论是：

```text
当前 V10 流水线能够自动接收大型 PLY 输入，
自动导入 Blender，
执行候选裁剪、可视性探测、真实语义后端推理、face-id 回投、输出检查和验收报告，
并在不人工调参的前提下得到 accepted / low risk 的清理结果。
```

更具体地说：

1. `.ply` 自动导入链路成立。
2. 大规模 mesh 输入可以跑通。
3. 顶点色可以保留。
4. 候选区域渲染策略被正确启用。
5. 真实语义模型不是 mock，推理成功。
6. 输出文件可见且面数一致。
7. 自动验收可以给出 accepted / low risk / score。

---

## 13. 本案例不能过度证明什么

本案例不能证明：

1. 所有挖掘机数据都能一次成功。
2. 所有荷包蛋结构都能自动剥离干净。
3. 1 个视角就足够高质量。
4. 当前语义分割已经覆盖了所有目标面。
5. 点云无面 PLY 已经支持。
6. 部件级拆分、骨骼绑定、材质纹理已经完成。

这些都不是当前第一阶段的完成范围。

更准确的判断是：

```text
第一阶段自动目标单体提取的工程链路已经基本闭环，
但泛化稳定性还需要更多样本、多视角质量模式和更强语义融合继续验证。
```

---

## 14. 如果下一版继续优化，本案例应如何使用

后续版本可以把本案例作为回归样本。

建议固定比较以下指标：

```text
accepted
risk
score
input_faces
output_faces
selected_ratio
main_component_ratio
bbox_input_volume_ratio
visibility selected_mode
mask_ratio
hit_visible_ratio
face_count_delta
output visible mesh count
vertex color preserved
```

如果新版本更好，通常应表现为：

1. `accepted` 仍为 true。
2. `risk` 仍为 low，或者更稳。
3. `main_component_ratio` 提高。
4. 明显环境残留减少。
5. 主体完整性不下降。
6. `face_count_delta` 仍为 0。
7. 顶点色仍被保留。
8. 语义可见覆盖在多视角下提高。

如果新版本更差，常见表现是：

1. 输出 face 数显著下降，可能切掉目标。
2. bbox 异常膨胀，可能保留环境。
3. main_component_ratio 下降，碎片变多。
4. output inspection 发现对象不可见或面数不一致。
5. semantic diagnosis 出现 failed view 或 zero mask。
6. visibility 策略误判，错误使用全场景渲染。

---

## 15. 本案例对应的工程经验

这次运行再次验证了一个关键工程判断：

```text
对 3DGS 场景中的目标单体提取，不能直接假设外部视角能看见目标。
```

更可靠的路线是：

```text
先用几何/颜色/密度找一个尽量完整的目标候选
  ↓
判断全场景渲染是否被外壳或环境遮挡
  ↓
必要时只渲染候选区域
  ↓
再把语义模型结果回投到 3D
  ↓
最后用几何连通和自动验收保护完整性
```

这也是本项目从早期纯规则脚本，逐步演化到 V10 实语义后端的核心原因。

