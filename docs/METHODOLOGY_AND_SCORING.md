# Atropine 1.0 — 评测方法学与版本化综合评分算法说明 (`METHODOLOGY_AND_SCORING.md`)

---

## 1. 标准能力评测方法学（Capability Benchmarking）

1. **成熟基准优先与官方验证规则**：
   - **指令遵循 (`instruction`)**：采用 Google 官方 **IFEval**（541 题），调用 `lm-evaluation-harness` 官方 `instructions_registry` 25 类约束验证器计算 `strict_prompt_acc`。
   - **综合知识 (`knowledge`)**：采用 TIGER-Lab **MMLU-Pro**（12,032 题，10 选项多选），执行零样本思维链推理与标准答案字母提取。
   - **高阶推理 (`reasoning`)**：组合 **MATH-500**（LaTeX `\boxed{}` 符号/数值等价归一验证，域内默认权重 60%）与 **GPQA Diamond**（博士级科学推理，域内权重 40%）。
   - **编程能力 (`coding`)**：采用 **LiveCodeBench Lite**（固定 `release_v2` 版本标签），在临时隔离目录、剥离环境变量、限制超时（`5s`）的受限 Python 子进程沙箱中执行真实单元测试用例计算 `Pass@1`。
   - **中文能力 (`chinese`)**：采用 **CMMLU** 多学科中文知识推理集。
2. **思考标签净化（Reasoning Model Hygiene）**：
   - 针对 `Qwen3`、`Nemotron`、`DeepSeek-R1` 等带 `<think>...</think>` 内部思维链的模型，评分器在提取最终答案或检验 IFEval 格式约束前自动剥离 `<think>` 块，确保评估的是真实面向用户的最终输出。
3. **三种测试模式与确定性抽样**：
   - `Quick Mode`、`Standard Mode` 采用由 `(dataset_id, dataset_version, mode)` 哈希固定的确定性抽样索引，确保所有模型面对**完全相同的题目子集**；
   - `Quick Mode` 结果强制携带 `is_quick_mode = true`，不得伪装成完整官方成绩。
4. **不确定性与置信区间估计**：
   - 每次评测基于样本均值与方差计算标准误 $\text{SE} = \sqrt{s^2 / n}$ 及 **95% Wilson 置信区间**，并在 MQS 聚合时按误差传播定律 $\text{SE}_{\text{MQS}} = \sqrt{\sum w_i^2 \text{SE}_i^2}$ 传递不确定度。

---

## 2. 独立标准化推理性能测试协议（Standardized Inference Performance）

能力评测受题目长度波动影响，不能直接代表硬件极限或稳态吞吐。Atropine 1.0 设立独立的 10 步压测协议：
1. 采集基线硬件温度与 Thermal Pressure；
2. 校验 Ollama 服务连通性；
3. 若勾选冷启动测量，先执行 `keep_alive=0` 卸载模型，再精确测量首次权重映射耗时 `Model Loading Time (ms)`；
4. 执行 `Warm-up` 预热轮次（记录入库但严格标记 `is_warmup=1`，不纳入正式统计）；
5. 执行 $N$ 轮正式推理请求，基于流式首包时间戳记录 `TTFT (ms)`，基于 Ollama 内核返回的 `eval_count / eval_duration` 精确剥离首字耗时计算纯净解码吞吐 `Output TPS (tok/s)` 与预填充速度 `Prompt TPS (tok/s)`；
6. 全程通过 `HardwareMonitorService.bind_task(perf_run_id)` 同步绑定秒级温度、功耗、核心频率与内存样本，梯形积分求取总能耗 `Energy (Joules)`；
7. 聚合正式轮次的 **中位数（Median）、平均值（Mean）、标准差（Std）** 以及首尾轮次吞吐衰减率 `tps_degradation_pct`。

---

## 3. 版本化综合评分体系（`atropine_scoring_v1.0`）

> 声明：以下默认权重为 Atropine 1.0 初始产品基准版本（`v1.0.0`），并非行业唯一公认常数。所有权重支持用户在 Settings 中创建新版本配置并完整追溯。

### 3.1 模型质量分 MQS（Model Quality Score, 0–100）

$$
\text{MQS} = \frac{\sum_{i \in \mathcal{E}} w_i D_i}{\sum_{i \in \mathcal{E}} w_i}
$$

- 五大领域初始权重 $w_i$：综合知识 `20%`、高阶推理 `20%`、指令遵循 `20%`、编程能力 `20%`、中文能力 `20%`。
- **缺失数据铁律**：集合 $\mathcal{E}$ 仅包含已完成评测的领域。**严禁将未测领域当成 `0` 分计入分子**；当 $|\mathcal{E}| < 5$ 或测试模式为 `Quick` 时，系统仅输出带 `Partial` 标识的 `mqs_display`，并将正式完整分 `mqs_official` 置为 `null`。
- **版本一致性铁律**：同一模型若混入同一测试集的不同版本号，评分引擎直接抛出版本冲突错误拒绝混算。

### 3.2 本机运行分 LPS（Local Performance Score, 0–100）

$$
\text{LPS} = 0.25 \cdot S_{\text{TTFT}} + 0.35 \cdot S_{\text{TPS}} + 0.20 \cdot S_{\text{Resource}} + 0.20 \cdot S_{\text{Thermal}}
$$

1. **首字延迟分 $S_{\text{TTFT}}$（25%，越低越好）**：基于固定对数锚点（`≤150ms → 100`，`1200ms → 70`，`5000ms → 25`）平滑映射。
2. **生成效率分 $S_{\text{TPS}}$（35%，越高越好）**：基于分段锚点（`5 tok/s → 20`，`25 tok/s → 65`，`80 tok/s → 96`，`≥120 tok/s → 100`）映射。
3. **资源效率分 $S_{\text{Resource}}$（20%）**：考核实测进程峰值内存占本机硬件加速上限（Metal Max Working Set 或独立 GPU VRAM）的比例及是否触发 Swap 交换惩罚。
4. **热稳定性分 $S_{\text{Thermal}}$（20%）**：不以瞬时温度绝对值高低简单扣分（高性能芯片正常满载可达 75–85°C），而是考核系统 **Thermal Pressure 等级**（`nominal / fair / serious / critical`）与多轮持续负载下的 **TPS 衰减率 `tps_degradation_pct`** 及降频标志。

### 3.3 场景推荐分 Scenario Suitability

$$
\text{Suitability} = \alpha \cdot \text{MQS} + \beta \cdot \text{LPS} - P_{\text{constraint}}
$$

| 场景模式 | $\alpha$ (MQS) | $\beta$ (LPS) | 硬件约束修正 $P_{\text{constraint}}$ |
| :--- | :---: | :---: | :--- |
| **质量优先 (`quality`)** | `0.85` | `0.15` | `0` |
| **均衡使用 (`balanced`)** | `0.65` | `0.35` | `0` |
| **速度优先 (`speed`)** | `0.40` | `0.60` | `0` |
| **低资源模式 (`low_resource`)** | `0.40` | `0.60` | 内存压力 >75% 扣 `6` 分；部分卸载/>90% 扣 `15` 分；超限不兼容扣 `35` 分 |
