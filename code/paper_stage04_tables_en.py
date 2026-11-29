"""Write English copies of the Workbench-generated result tables.

The numerical cells are copied verbatim from paper/tables/*.tex, which are generated
from results/stage04.json. Only labels are translated, so the English manuscript
keeps the same numbers and the same sync source.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "paper" / "tables"

REPLACEMENTS = {
    # q1_cases
    "情景": "Scenario",
    "完工/EF任务": "Completed/EF",
    "准点/座包目标": "On time/target",
    "最小净距（归一单位）": "Min. clearance",
    "已交总迟到（s）": "Lateness (s)",
    "基准": "Baseline",
    "净距阈值 6，原排序": "Clearance 6, original",
    "净距阈值 6，备选排序": "Clearance 6, alternative",
    "保守，默认搜索": "Conservative, default",
    "保守，扩展搜索且严格座包": "Conservative, expanded strict",
    "保守，扩展搜索且允许迟到": "Conservative, expanded late",
    # q2_main / q2_synthetic
    "窗口": "Window",
    "配对重复": "Pairs",
    "运输/EF": "Transport/EF",
    "完工/EF": "Completed/EF",
    "准点/目标": "On time/target",
    "空载移动（车秒）": "Empty (crane-s)",
    "有载移动（车秒）": "Loaded (crane-s)",
    "策略": "Policy",
    "共同完工任务等待和（s）": "Waiting sum (s)",
    # q2_motion
    "状态": "State",
    "慢行（m/s）": "Creep (m/s)",
    "接近（m/s）": "Approach (m/s)",
    "巡航（m/s）": "Cruise (m/s)",
    "加速（m/s²）": "Acceleration (m/s²)",
    "减速（m/s²）": "Deceleration (m/s²)",
    "无吊载": "Unloaded",
    "空钢包": "Empty ladle",
    "重包": "Loaded ladle",
    # q2_sensitivity
    "条件": "Condition",
    "重复/窗": "Reps/window",
    "W01 完工": "W01 done",
    "W01 准点": "W01 on time",
    "W07 完工": "W07 done",
    "W07 准点": "W07 on time",
    "名义条件": "Nominal",
    "尺度 3 m/归一单位": "Scale 3 m/unit",
    "尺度 5 m/归一单位": "Scale 5 m/unit",
    "拥挤初态": "Crowded initial",
    "速度与加减速乘 0.8": "Speed/accel ×0.8",
    "速度与加减速乘 1.2": "Speed/accel ×1.2",
    "净距 12 m": "Clearance 12 m",
    "净距 24 m": "Clearance 24 m",
    "缓冲分位 P75": "Buffer P75",
    "缓冲分位 P95": "Buffer P95",
    "LF1 独立经验抽样": "LF1 independent empirical",
    # q3
    "配置": "Configuration",
    "配对数": "Pairs",
    "EF/座包分母": "EF/seating denominator",
    "完工 A/B/C": "Completed A/B/C",
    "准点 A/B/C": "On time A/B/C",
    "恢复已观测 A/B/C": "Recovery observed A/B/C",
}

order = sorted(REPLACEMENTS, key=len, reverse=True)
for source in sorted(TABLES.glob("stage04-*.tex")):
    if source.stem.endswith("-en"):
        continue
    text = source.read_text(encoding="utf-8")
    for zh in order:
        text = text.replace(zh, REPLACEMENTS[zh])
    header = f"% English copy of tables/{source.name}; numerical cells unchanged.\n"
    text = header + text.split("\n", 1)[1]
    (TABLES / f"{source.stem}-en.tex").write_text(text, encoding="utf-8")
    print("wrote", source.stem + "-en.tex")
