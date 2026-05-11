# novel-mimic

一个轻量化的网文仿写辅助工具。基于参考小说的结构与风格，生成微创新的新作。

## 使用场景

- 番茄小说类中文平台短篇
- 一篇样本 → 一键生成同骨架、换题材的新作
- V1 全自动；后续加入人工审校环节

## 快速开始

```bash
# 1. 装依赖
pip install -r requirements.txt

# 2. 配置 key
cp .env.example .env
# 编辑 .env，填入你的 MiniMax API key

# 3. 把参考小说放进 reference/
# 例如 reference/zhuma.txt

# 4. 分析参考小说的骨架和风格
python -m src.main analyze reference/zhuma.txt

# 5. 生成微创新大纲
python -m src.main plan --theme "考研志愿被闺蜜改" --twist "金手指换成系统批注"

# 6. 逐节生成（每节 2000-3000 字，自动检测结尾）
python -m src.main write
```

## 目录结构

```
novel-mimic/
├── .env                    # API key（不提交）
├── config.yaml             # 模型 & 风格配置
├── reference/              # 参考小说原文
├── prompts/
│   ├── analyze.md          # 拆骨架 + 提风格
│   ├── outline.md          # 微创新大纲
│   └── write_section.md    # 单节生成（含结尾守则）
├── src/
│   ├── client.py           # MiniMax Anthropic 兼容 client
│   ├── analyzer.py         # 分析模块
│   ├── planner.py          # 大纲模块
│   ├── writer.py           # 写作模块 + 结尾检测
│   ├── ending_check.py     # 结尾检测器
│   └── main.py             # CLI 入口
├── cache/                  # 分析结果 / 大纲
└── output/                 # 成品章节
```

## 核心约束

- **单次调用字数**：2000–3000 字（超过会漂移）
- **结尾守则**：禁总结、禁解释、禁抒情；只能场景化收束
- **微创新**：题材换同类、金手指换 UI、结构 1:1
