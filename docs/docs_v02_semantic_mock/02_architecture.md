# V02 Architecture

## 文件层次

```text
src/gs_cleaner/
  cli.py
    semantic-mock 子命令入口

  semantic/
    mock_projection.py
      多视角 CPU mock face-id 投影、mock mask、face_prob 融合

  fusion/
    face_vote.py
      多视角 face-id + mask -> per-face probability

  geometry/
    instance_growth.py
      使用颜色、密度、体素连通和 face_prob 生成目标实例 mask

  pipeline.py
      run-features 主流程，加载 face_prob 并运行多策略选择

scripts/
  run_semantic_mock.ps1
    从命令行串起导出、semantic mock、清理、重建

tests/
  test_semantic_mock_projection.py
    验证 semantic mock 输出和 run-features 接入
```

## 函数级结构

### `run_semantic_mock_projection`

位置：

```text
src/gs_cleaner/semantic/mock_projection.py
```

职责：

1. 读取 `mesh_features.npz`。
2. 用颜色种子估计目标 bbox。
3. 采样 orbit camera views。
4. 对每个 view 生成 `face_id` 和 `depth`。
5. 根据 `face_id` 生成 mock mask。
6. 调用 `accumulate_face_votes` 生成 `face_prob.npz`。
7. 写出 `semantic_mock_metadata.json`。

关键代码路径：

```python
features = load_features(features_path)
bbox_min, bbox_max, bbox_source = estimate_target_bbox_from_seed(features, cfg)
sampled_views = sample_orbit_views(bbox_min, bbox_max, views)
seed_mask = construction_color_seed(features, cfg)

for view in sampled_views:
    face_id, depth = render_face_id_from_centers(features, view, resolution=resolution)
    mask = make_mock_mask(face_id, seed_mask, mode=mask_mode)
    np.save(face_id_path, face_id.astype(np.int32))
    np.save(mask_path, mask.astype(bool))

vote_result = accumulate_face_votes(face_id_paths, mask_paths, face_count=features.face_count)
```

### `render_face_id_from_centers`

职责：

用轻量 CPU z-buffer 生成 face-id 图。

原理：

1. 对 face center 做相机投影。
2. 将投影点落到像素坐标。
3. 每个像素只保留 depth 最小的 face id。
4. 可用 `point_radius` 将单个 face center 扩散到邻近像素，缓解稀疏投影。

关键点：

```python
px, py, depth, valid = project_points(centers[start:end], view, resolution)
linear = sy * resolution + sx
_zbuffer_update(face_flat, depth_flat, linear, base_depth, base_face_ids)
```

### `make_mock_mask`

职责：

在没有真实神经分割模型时，构造一个 2D mask 来验证回投流程。

模式：

```text
valid       全部可见像素
seed_pixels 颜色种子像素
seed_dilate 种子像素膨胀
seed_bbox   种子像素外接框
```

### `accumulate_face_votes`

位置：

```text
src/gs_cleaner/fusion/face_vote.py
```

职责：

将多视角 mask 回投到 face 维度：

```python
visible_count += bincount(face_id[valid])
mask_hit_count += bincount(face_id[valid & mask])
face_prob = mask_hit_count / visible_count
```

这一步是后续真实语义模型接入时最关键的稳定接口。

### `build_instance_mask`

位置：

```text
src/gs_cleaner/geometry/instance_growth.py
```

V02 修改点：

`face_prob` 不再只是未来预留参数，而是会实际参与种子和候选面选择。

```python
if face_prob is not None:
    if strategy == "strict":
        seed |= face_prob >= 0.70
    elif strategy == "completeness":
        seed |= face_prob >= 0.45
    else:
        seed |= face_prob >= 0.55
```

在候选保留阶段也会引入更宽松的 semantic keep：

```python
mask = base_candidate & (seed | (density >= density_threshold) | semantic_keep)
```

## 真实模型接入点

最终生产版应保留 `face_prob.npz` 接口，只替换上游：

```text
当前:
  render_face_id_from_centers
  make_mock_mask

替换为:
  GPU/Blender triangle face-id raster
  GroundingDINO / Florence / YOLO-World detector
  SAM / SAM2 segmenter
```

只要仍然输出：

```text
view_xxxx_face_id.npy
view_xxxx_mask.npy
```

后面的 `accumulate_face_votes`、`run-features --face-prob`、质量选择和 `.blend` 重建都可以复用。
