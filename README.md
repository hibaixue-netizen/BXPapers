# 研究缺口工作台 · MVP（M0 主链路）

打通「输入文献 → 抽取证据 → 识别缺口 → 带证据的选题建议」端到端链路。每一跳结论都可回溯到
「页码 + 段落 + 原文摘录」锚点，**数据全部本地留存、可断网、无外发**。

## 快速开始

```bash
# 1) 一次性安装依赖（联网；运行期可断网）
uv sync

# 2) 生成 3 份合成文本层 PDF 样例（2 英 1 中）
uv run python scripts/make_samples.py

# 3) 启动服务
./run.sh                      # 或： cd backend && uv run uvicorn app.main:app --port 8000
# 浏览器打开 http://127.0.0.1:8000/
```

### 主链路走查

1. 左栏「+ 方向」建研究方向；选中节点。
2. 「+ 导入」→ 选择 `samples/` 下 3 个 PDF → 「导入到该节点」（自动解析）。
3. 节点底部「▶ 生成缺口与选题」→ 后台任务跑阶段进度。
4. 中栏脑图看「缺口(G) / 选题」连线；点节点看证据、审阅评判。
5. 右栏「原文出处」定位并高亮原文；点标题在新标签打开全文。
6. 顶栏「导出」→ 选任务与格式（Markdown / Word / PDF 打印）。
7. 顶部「最近 3 次」仪表可「查看结果 / 回看轨迹 / 重跑」。

## 在线演示（GitHub Pages · 预置 demo 数据）

- 直接访问：**https://hibaixue-netizen.github.io/BXPapers/** （静态页，无需后端）
- 预置内容：方向「机器人应用和劳动市场」+ 默认文献库「AI就业文献PDF」**50 篇**（42 解析成功 / 8 无文本层，中英混合）+ 离线引擎生成的**缺口 10 条、选题 8 个**；含仪表「最近任务」与运行快照。
- 实现：`gh-pages` 分支的 `frontend/index.html` 内置 demo 数据，并以 fetch 拦截层按 `/api/*` 返回，故公网静态即可渲染分类树/文献库/缺口/选题/原文出处。
- 边界：预置 demo 为**离线（B）结果**（缺口均为单篇推断、题目偏模板化）；装好本地 Ollama 后可用 A 模式（`RGW_PROVIDER=ollama`）重生成更佳结果并更新 demo。静态页为只读浏览，导入/解析/导出等写操作需在本地后端进行。

## 生成引擎

- 默认 **离线确定性引擎**（`RGW_PROVIDER=offline`，即当前 B 模式）：从「局限 / 未来工作 / 尚未 /
  under-explored / 有待进一步」等句抽取 + 句级聚类后，按「维度 + 覆盖篇数」**归纳**为一句缺口陈述
  （非原文照抄）；每个有效缺口产出候选选题与**中英对照论文题目 + 研究问题**。不依赖任何模型，开箱即用。
  注：在主题分散的大语料上，离线只能给出单篇「推断」线索（如实标注），跨篇总结/学术题目质量受限于确定性方法。
- 可选 **本地 Ollama（Qwen2.5-7B）**（`RGW_PROVIDER=ollama`，即 A 模式）：对**每个缺口（含推断）**用其证据
  片段让模型**归纳缺口陈述**，并据此**拟中英对照论文题目 + 研究问题**；证据摘录始终来自确定性抽取（保持
  grounded），模型缺失或失败时**自动回退离线**，路由不中断。
  - 启用 A：先安装 Ollama 并 `ollama pull qwen2.5:7b`，再 `RGW_PROVIDER=ollama ./run.sh`。
  - 相关环境变量：`RGW_OLLAMA_BASE_URL`（默认 `http://127.0.0.1:11434`）、`RGW_OLLAMA_MODEL`（默认 `qwen2.5:7b`）。

## 硬约束（可测）

- **Grounded 门槛**：任一缺口/选题的每条证据 `quote` 必须是指定页原文的子串（空白归一化后），
  否则入库即丢弃 —— 保证「可定位率 = 100%」。
- **任务标识**：节点 + 第 N 次（`run_index` 在节点内自增）；每次运行写运行快照（只读回看）。
- **推断标注**：单篇文献支撑（覆盖 < 2）的缺口标为「推断」，不计入有效缺口。
- **缺口上限**：一次任务生成的缺口（含推断）**不超过 10 条**，按「维度顺序 → 非推断优先 → 覆盖数」取前 10。

## 技术栈与适配缝（对齐 03-PRD §8.3）

| 环节 | 当前实现（M0） | 预留适配缝 |
|---|---|---|
| 解析 | `pypdf` 文本层 → 页/段锚点 + 启发式文献卡片 | Docling/MinerU/Marker 深度解析（表格/公式）；扫描版标 `anchorable=false`，需 OCR |
| 检索/聚类 | `numpy` 内存 BM25 + 句级 Jaccard 聚类（≤50 篇足够） | bge-m3 + FAISS/Chroma |
| 生成 | 离线确定性（归纳缺口陈述 + 中英对照题目，默认）/ 本地 Ollama Qwen2.5-7B（LLM 归纳缺口 + 拟中英题目，可选） | 14B 拉伸档、MLX |
| 导出 | Markdown + `python-docx`（.docx） | pandoc 高保真、PDF 直出 |

## 目录

```
mvp/
  pyproject.toml / .python-version / run.sh / README.md
  scripts/make_samples.py        # 合成文本层 PDF
  samples/                       # 生成的样例 PDF
  data/                          # 运行时：app.db、files/（本地，不外发）
  backend/
    pytest.ini
    app/
      main.py config.py db.py schemas.py
      routers/  categories documents run review export dashboard audit
      services/ ingest chunking index grounding gapanalysis topics tasks results exporters
      services/providers/ offline.py ollama.py
    tests/  test_grounding test_chunking test_gapanalysis test_api_e2e
  frontend/index.html            # 由交互原型派生：保留布局/CSS，数据层改 fetch()→API
```

## 测试

```bash
uv run pytest -q          # 在 mvp/ 根目录执行
```

## 本轮（M0）不含（留适配缝，P1 顺延）

系统通知通道与提醒配置、完整聚光灯新手引导（仅最小骨架）、PDF 高保真导出、Docling 深度表格/公式、
bge-m3/FAISS、14B 档、OCR、跨设备推送。
