# Q2-C · A2 完整性修复审查

2026-11-29 · Windows PowerShell · Conda `mcm-modeling`，Python 3.13.18。

## 修复基线与顺序

操作前工作区干净。通过本机已配置的系统代理执行 `git fetch origin --prune`，退出 0。远端 `main` 为 `17f0f78f26fd4afbd34109b7103b5bcf0a8c1971`，已包含 [PR #18](https://github.com/CJY-dot/MCM-UESTC/pull/18)。[PR #17](https://github.com/CJY-dot/MCM-UESTC/pull/17) 开放，实际 A2 head 为 `56eff53f327f5b40d97b0d0cc360b0d9b9c0ee5f`，两线共同祖先为 `dbebeb2a6303280d9230366c116603d4b8364a2f`。C 分支 `stage03-q2-c-final-closure` 从 A2 head 建立，组长审阅时以 `stage03-q2-a2-final-closure` 为基线。

1. C 应用两项修复并执行定向测试。
2. 冻结修复提交 `533da80194eba89f269d52d7e9efbf0f818af9e0`。暂存路径和 diff 检查通过，仅四个指定文件。
3. 三位审查者收到同一冻结 SHA 和原 A2 head，分别审查停车、合成明细与跨模块回归。
4. 独立反例触发合成补修。先冻结 `c91fee53db463eab5a233f6d697352dde0f8345f`，处理嵌套候选字段、非有限值和三策略共同前缀的候选核对。再冻结 `d7fa1a3db3550ef937d466eee7fede1364e759fd`，处理交付状态所需字段和布尔/整数类型。最终代码为 `440ebbb024b62d4d14e666b8f07b23953d27f2ac`，补齐净距标记和事件时间类型。三次后续修订只改合成模块和对应测试，停车模块及其依赖的对象保持一致。

## 缺陷与定向负例

| 缺陷 | 入口及修复 | 合法对照与负例 |
| --- | --- | --- |
| C-A2-01 | `scan()` 先用公共 `verified_archive()` 核清单、文件全集和 SHA-256。随后按冻结窗口、条件、预选编号验收三元键。合法未选编号跳过，越界或非整数编号、重复键、缺键失败。 | 临时归档实际复播 288 个唯一三元键，合法未选编号跳过。成员被删、哈希错配、额外非法窗或条件在预报和复播前失败。缺选、重复补缺，以及负数、越界、布尔、浮点、字符串和空编号均失败。原合成停车见证继续通过。 |
| C-A2-02 | `detail_from_archive()` 校验配置，要求正式文件全集 S1/S2，按每组整数 40–539 验收。JSON 解码拒绝重复键。逐条校验三策略、结构、随机带和 SHA，复用现有事件、运动和资源检查。运行器根据实际启动状态后处理明细。 | 小夹具的合法 S1/S2 都进入配对统计。缺组、额外组、缺号、重复补缺、额外和非法 ID、缺策略、非法策略、重复 JSON 策略键、结构损坏、错误配置、随机带或哈希错配均失败。先导、敏感性和先导无分化时的未启动语义通过。真实正式两组另做全量只读入口对照。 |

## 主代理复验

命令均在包含受测代码的仓库根目录执行，实验和日志使用本机忽略路径。首先装载原清单，以 `56eff53` 的 Git LF 原对象核 11 个公开文件，按原字节核 15 个 A2 本机成员、75 个 G0 成员、6 份 B 冻结侧车、6 份 B 证据记录、批准包及 12 份工作簿。冻结 G0 清单 SHA-256 为 `c01157f16f3873e7699d53277fee580ce4769c1643ea805693becec61ef39673`。输入校验退出 0。A 原清单沿用原 A2 版本。

以下 `$py` 指 `D:\new\envs\mcm-modeling\python.exe`，`$a2` 指 `local/stage03_a_q2_a2`，`$stamp` 为新时标。临时输出明细留在 Git 忽略目录。

| 命令 | 退出码 | 结果 |
| --- | ---: | --- |
| `& $py -B -m unittest discover -s code/dispatch/tests -p 'test_q2_a2*.py' -v`（复验用 `-q`） | 0 | 首次冻结 19/19，第一次修订 21/21。最终全量调度测试包含 22 项 A2 测试。 |
| `& $py -B -m unittest discover -s code/dispatch/tests -p 'test_q2*.py' -v` | 0 | 首次冻结 66/66，最终修订 69/69 |
| `& $py -B -m unittest discover -s code/data/tests -p 'test_q2*.py' -v` | 0 | 7/7 |
| `& $py -B -m unittest discover -s stages/03_implementation/C -p 'test_q2*.py' -v` | 0 | 19/19 |
| `& $py -B -m unittest discover -s code/dispatch/tests -p 'test_q1_dispatch.py'` | 0 | 19/19 |
| `& $py -B code/dispatch/q2_a2_synthetic.py --detail-from "$a2/synthetic" --output "$a2/c-fix-detail-$stamp"` | 0 | 两组共 1,000 个正式重复。明细与已签名 `synthetic_detail_final/detail.json` SHA-256 一致，`d6586917e774aece1bc6f750cf8ef02895bf0cccfd1aa5e06cfa1b6a61ecd889`。 |
| `& $py -B code/dispatch/q2_a2_parking_probe.py --output "$a2/c-fix-parking-$stamp.json"` | 0 | 288 次冻结复播、0 个历史新增见证。合成反例重现，与 `parking_probe_nearest.json` SHA-256 一致，`91d40864f0176b114cb812400ab2aec7fbb17f687a5e0aba44c1f699c03428db`。 |
| `& $py -B .agents/skills/mathodology-workbench/scripts/mtd.py check --no-sync` | 0 | 0 错误、0 警告。仍提示 #16 本机早期一次源站点别名检查失败，其后已复跑。 |
| `& $py -B experiments/smoke.py` | 0 | 临时 PATH 选用本机 TinyTeX。运行清单、图表溯源、宏、PDF 及预期报警通过。 |

首轮新增测试解析因多上下文 `with` 语法退出 1，提交前修正并复跑。停车回归把夹具的轨迹重放替换为记录键的对照回放，完整物理回放由已签名真实归档及原合成几何单测覆盖。合成 ID 负例每组用两条模拟结果隔离错误，全量 ID 由真实入口测试补足。

## 三路独立审查与处置

| 审查者 | 冻结证据与发现 | 终版判定 |
| --- | --- | --- |
| 停车探针 | 在 `533da80` 上执行独立逆序 24 组复播、等行数重复补缺、非法成员和边界编号测试，退出 0。用编号 0 代替 W01 主条件的 199，原版报告 288、实际 287 个唯一键，修复版拒绝。合法未选 499/198 可跳过，越界 500/200 被拒绝。停车、调度停车和指标相关单测共 17 项通过。真实入口和基线探针结构对照退出 0。 | **PASS**。现场新见证结论限定冻结探针。最终 `440ebbb` 中相关 18 个 Git 对象与 `533da80` 相同，限路径 diff 和 `--check` 退出 0。 |
| 合成明细 | `533da80` 的独立只读反例发现候选字段、非有限数、任务理由结构和策略标签伪装可漏检。删除竞争候选或写入伪造余量后把 FCFS 改标为 Tight Margin，能改变正式明细的五项配对指标。`c91fee5` 拒绝这些变体，随后独立检查发现交付任务缺源/接收/交付时刻，以及布尔与整数互换可漏检。`d7fa1a3` 通过独立复测，缺交付字段、非法类型及旧负例均被拒，正式入口字节一致。 | **PASS**。`440ebbb` 的 Git 差异和 22 项 A2 定向测试均退出 0，包含净距布尔标志。 |
| 跨模块回归 | `533da80` 独立夹具删竞争候选并改标后，两例的词典序胜/平/负从 2/0/0 变为 1/1/0。`c91fee5` 上删项和改余量两个非法完整档入口均退出 1，均在首行拒绝且无输出目录。回归审查者曾在隔离路径运行 `56eff53` 与 `c91fee5` 的冻结生成模式作兼容对照，默认 7 项和敏感性 4 项输出逐字节相同。另发现净距 `ok=1`、占用 `demand=true` 误过。 | **PASS**。`440ebbb` 的固定对象反例退出 0，确认两种非法类型被拒。抽读正式两组 12 个重复、36 条策略运行仍有真实策略分化，173 项授权输入指纹前后相同。最终复验使用现有归档与定向测试。 |

同一随机带和相同已执行派车前缀约束三策略的下一次候选快照。该约束识别单条策略记录的删项和改分，冻结真实档的公开 SHA-256 另用于来源鉴别。P10 由原只读记录复算，最终收敛在三路复审均通过后开始。

## 冻结代码指纹

以下 SHA-256 按 `440ebbb` 的 Git LF 对象计算，与工作树规范化 LF 字节相符。

| 路径 | SHA-256 |
| --- | --- |
| `code/dispatch/q2_a2_parking_probe.py` | `d94955df0b85e279fadf0b36886d172eaec014017146a1cddb995f88cc066347` |
| `code/dispatch/q2_a2_synthetic.py` | `eb4692c80c2f2912bf15cb00a9c2ee7e49098247b98a2bfb4af210f6c1de23a9` |
| `code/dispatch/tests/test_q2_a2_parking_probe.py` | `b104d454e9d7a5c6177c5ab61a39b708ead5bfaad3cf99dde5cae95a85d860e5` |
| `code/dispatch/tests/test_q2_a2_synthetic.py` | `0afd38c1d2c1abcccb4457c26a5aed2d71111e2141d67afc62a14088879a41e2` |
