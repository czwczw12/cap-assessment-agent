# 成人社区获得性肺炎智能辅助评估系统

本项目为浙江树人学院《人工智能及其应用》研究生课程期末大作业。

## 在 Windows 本地运行

使用 Python 3.12，安装 Ollama。在仓库根目录的命令行运行以下命令。首次获取依赖和两个模型需要联网。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama pull qwen3.5:4b
ollama pull bge-m3
.\start.cmd
```

保持 Ollama 运行，浏览器访问 http://127.0.0.1:8788 。知识库初次启动时根据随仓库提供的卡片建立本地索引。仅在研究演示中输入虚构信息。

## 功能与目录

- CAP_Unified 提供统一工作台、病例导入、问诊建议、综合报告及本地 Word/PDF 导出。
- CAP_Interview 提供多轮问诊、字段记忆、防重复追问、危险信号分流和本地模型接口。
- CAP_Knowledge 包含知识卡、来源、Chroma 本地索引构建和关键词/向量检索代码。
- CAP_Severity 包含器官功能规则、指标字典与 SOFA 计算引擎。
- CAP_Unified/ml 提供 28 天研究风险模型推理及个体解释的实现。此功能需要另行授权的原实验权重 M4_RF_0.joblib 和原模型环境。仓库默认可演示问诊、SOFA 和报告。研究模型的预测、权重及真实病例均保留在授权环境中。

## 评测与核验

在项目根目录，保持本地 Ollama 与知识库服务运行，执行以下命令。第一步会用实测输出覆盖随附的虚构场景评测记录，可在独立副本运行。

```powershell
python -B evaluation/evaluate.py
python -B evaluation/summarize.py
```

只复核已有数据时直接执行第二条，打开 evaluation/智能问诊评测报告.html。评测调用问诊模块的 /turn 接口。数据集包含 10 条正常、6 条边界、8 条失败挑战。按场景配对运行开关 RAG 条件，共 86 轮；两组常规问诊均完成 18/20，主题卡出处覆盖率分别为 17/17 和 0/17；重复追问均为 0/19。计时为本机单次观测。历史症状和第三方转述均曾误触急症分支。

进入 CAP_Interview 后运行 `python -B -m unittest test_agent test_report` 可核验问诊和报告的基础行为。评测场景由独立虚构输入组成。知识材料的具体出处见 CAP_Knowledge/sources.txt。
