# 字幕体检 · srt-check-zh

剪辑交付前，用它检查中文字幕的 SRT 格式、时间顺序和可读性。它在本地读取字幕文件，报告问题所在的字幕段和行号。

## 快速开始

使用 Python 3.9 或更新版本，无需安装其他依赖。在项目目录运行下面的命令。

```sh
python3 srt_check.py examples/demo.srt
```

样例会报告两处问题。第 2 条字幕与第 1 条重叠，第 3 条字幕的阅读速度超过默认上限。检查自己的字幕时，将命令中的路径换成实际文件名。支持 UTF-8（含 BOM）及常见换行格式。

## 检查项目

| 检查 | 默认规则 |
| --- | --- |
| SRT 格式 | 检查字幕块结构和时间戳，结束时间必须晚于开始时间 |
| 时间顺序 | 报告字幕重叠及开始时间倒序 |
| 最短时长 | 700 毫秒，可用 `--min-duration-ms` 修改 |
| 单行字数 | 20 个非空白字符，可用 `--max-line-chars` 修改 |
| 阅读速度 | 每秒 12 个非空白字符，可用 `--max-cps` 修改 |

字幕字数包含标点。空白和常见排版标签（如斜体、粗体）不计入。默认阈值是交付前的检查起点，可以按照发布平台或制作团队的要求调整。

```sh
python3 srt_check.py "成片字幕.srt" --max-line-chars 18 --max-cps 10 --min-duration-ms 800 --format json
```

`--format text` 是默认的文本报告。需要交给其他程序处理时使用 `--format json`。

退出状态 `0` 表示未发现问题，`1` 表示发现问题，`2` 表示用法错误或无法读取文件。

## 参与贡献

欢迎通过 Issue 报告误报、漏报和常见字幕导出差异。请附一小段原创或脱敏的 SRT、运行命令和预期结果。提交修改前，请用随附样例和能复现本次问题的片段各跑一次。

## English

A dependency-free Python CLI for preflight checks on Chinese SRT subtitles. It flags malformed cues, timing problems, and readability issues. Run `python3 srt_check.py examples/demo.srt` to try the included sample.

[MIT License](LICENSE)
