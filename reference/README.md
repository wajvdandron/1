# reference/

放参考小说原文（`.txt` 或 `.md`）。

analyzer 会读取指定文件，抽取**抽象结构模板**（章节节拍、风格签名、结尾句式类型），不会保留原文具体内容。

示例：
```bash
python -m src.main analyze reference/my_sample.txt
```
