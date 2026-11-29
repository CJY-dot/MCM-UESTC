"""Render Chinese manuscript figures from the frozen Q1–Q3 evidence."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures"
Q1 = ROOT / "local/stage03_a_q1/delivery"
STAGE = ROOT / "stages/03_implementation"
A, B, C = (STAGE / role for role in ("A", "B", "C"))
SLATE, TEAL, BLUE, RUST = "#283B48", "#087E86", "#365B9F", "#AA5732"
GOLD, GREY, PALE, LINE = "#DAA83E", "#6A7781", "#EDF3F4", "#DFE6EA"
CRANES = ("2#150", "4#450", "3#450", "5#450", "1#150")
NATURE = Path.home() / ".agents/skills/nature-figure/scripts"
QA = ROOT / "local/stage04_a_figure_qa"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def configure():
    fonts = {f.name for f in fontManager.ttflist}
    chinese = next((f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei") if f in fonts), None)
    if chinese is None:
        raise RuntimeError("Chinese labels require Microsoft YaHei, Noto Sans CJK SC or SimHei.")
    matplotlib.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": [chinese, "DejaVu Sans"], "font.size": 9.2,
        "axes.labelcolor": SLATE, "text.color": SLATE, "xtick.color": SLATE, "ytick.color": SLATE,
        "axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
        "axes.linewidth": .7, "axes.edgecolor": "#798A96", "axes.axisbelow": True,
        "pdf.fonttype": 42, "svg.fonttype": "none", "legend.frameon": False, "savefig.facecolor": "white",
    })


def export(fig, pdf, png, axes=()):
    stem = Path(pdf).stem
    fig.canvas.draw()
    if len(axes) > 1:
        # Equal ordinate edges and plot widths at the final physical size.
        left, right = (ax.get_position() for ax in axes)
        delta = (abs(left.y0-right.y0)*fig.get_figheight(),
                 abs(left.y1-right.y1)*fig.get_figheight(),
                 abs(left.width-right.width)*fig.get_figwidth())
        if max(delta)*72 > 1.5:
            raise ValueError(f"{stem}: adjacent panels fail 1.5 pt alignment")
        if (NATURE/"audit_panel_alignment.py").is_file():
            sys.path.insert(0, str(NATURE))
            from audit_panel_alignment import require_matplotlib_panel_alignment

            QA.mkdir(parents=True, exist_ok=True)
            require_matplotlib_panel_alignment(fig, json_out=QA/f"{stem}.alignment.json")
    fig.savefig(OUT / pdf, metadata={"CreationDate": None, "ModDate": None})
    fig.savefig(OUT / png, dpi=360)
    if "--svg-preview" in sys.argv:
        QA.mkdir(parents=True, exist_ok=True)
        fig.savefig(QA / f"{stem}.svg")
    plt.close(fig)


def note(fig, message):
    fig.text(.055, .036, message, fontsize=8, color=GREY, ha="left", va="bottom")


def box(ax, x, y, w, h, label, *, color=TEAL, fill=PALE, ls="-", fs=10):
    ax.add_patch(FancyBboxPatch((x,y), w,h, boxstyle="round,pad=0.008,rounding_size=0.023",
                                facecolor=fill, edgecolor=color, linewidth=1, linestyle=ls))
    ax.text(x+w/2, y+h/2, label, ha="center", va="center", fontsize=fs)


def arrow(ax, a, b, color=GREY, dashed=False):
    ax.annotate("", b, a, arrowprops={
        "arrowstyle":"-|>", "color":color, "linewidth":1.1, "shrinkA":0, "shrinkB":0,
        "linestyle":"--" if dashed else "-"})


def system():
    fig, ax = plt.subplots(figsize=(7.5,3.65))
    fig.subplots_adjust(left=.035,right=.965,top=.96,bottom=.055)
    ax.set(xlim=(0,1), ylim=(0,1)); ax.axis("off")
    for x, label in zip((.035,.30,.53,.785), ("转炉","LF 精炼","RH 精炼","连铸")):
        box(ax,x,.77,.18,.12,label)
    for left,right in ((.215,.30),(.48,.53),(.71,.785)):
        arrow(ax,(left,.83),(right,.83),TEAL)
    ax.annotate("",(.785,.78),(.48,.78),arrowprops={
        "arrowstyle":"-|>", "connectionstyle":"arc3,rad=.25", "color":TEAL, "lw":1.1})
    ax.text(.035,.945,"重包按炉次指定的精炼路线进入连铸",fontsize=10,weight="bold")
    box(ax,.035,.49,.70,.13,"EF 共轨五车 · 重包、空包、空车调位\n任务前序、唯一持有、资源容量与安全净距",color=BLUE)
    box(ax,.785,.48,.18,.15,"渡车、热修\n外部交接",color=GREY,fill="#F7F8F9",ls="--",fs=9.3)
    arrow(ax,(.875,.77),(.875,.635),dashed=True)
    arrow(ax,(.735,.555),(.785,.555),dashed=True)
    ax.text(.035,.70,"空包吊离与翻渣纳入 EF 事件链，外部环节按许可接入",color=GREY,fontsize=8.6)
    for x,label,color in (
        (.035,"Q1 确定历时\n匀速预约",BLUE),(.36,"Q2 随机历时\n分段动力学",TEAL),
        (.685,"Q3 故障公告\n局部修复与滚动",RUST),
    ):
        box(ax,x,.16,.275,.15,label,color=color,fill="white")
    arrow(ax,(.31,.235),(.36,.235))
    arrow(ax,(.635,.235),(.685,.235))
    ax.text(.035,.375,"三问共用事件、资源状态和独立可行性回放",fontsize=10,weight="bold")
    ax.text(.035,.045,"路线由计划指定，LF 与 RH 可按工艺选用、跳过或交换顺序。",fontsize=8.5,color=GREY)
    export(fig,"stage04_system.pdf","stage04_system.png")


def q1_input():
    data = read(Q1/"base/fcfs/q1_dispatch_result.json")
    runs = read(Q1/"q1_run_record.json")["runs"]
    canonical = json.dumps(data,sort_keys=True,ensure_ascii=False,allow_nan=False).encode("utf-8")
    expected = next(r["result_sha256"] for r in runs if r["scenario"]=="base" and r["policy"]=="fcfs")
    if sha256(canonical).hexdigest()!=expected:
        raise ValueError("Q1 archived canonical result differs from the source manifest.")
    if data["source"]!="stage03-q1-b-Q1W06" or data["metrics"]["completed_ef"]!=9:
        raise ValueError("This figure uses the W06 base FCFS conditional witness.")
    return data


def q1_gantt(data):
    horizon = data["horizon_s"]
    rows = sorted((t for t in data["tasks"] if t["status"]=="completed"),
                  key=lambda t:t["pickup_start_s"])
    scenario = read(Q1/"base/q1_planning_scenario.json")
    labels = {"empty_ladle": "空包", "loaded": "重包"}
    load = {t["id"]: labels[t["load_state"]] for t in scenario["tasks"]}
    holds = {x["task_id"]:x for x in data["occupancy"] if x["role"] in
             {"refine_and_holding","slag_and_holding","casting"}}
    fig, ax = plt.subplots(figsize=(7.5,4.1))
    fig.subplots_adjust(left=.235,right=.98,top=.855,bottom=.17)
    phases = (("release_s","pickup_start_s","#C9D7DD"),("pickup_start_s","drop_complete_s",TEAL),
              ("drop_complete_s","service_start_s",GOLD),("service_start_s","service_end_s",BLUE))
    for i, task in enumerate(rows):
        for start,end,color in phases:
            a,b=task.get(start),task.get(end)
            if a is not None and b is not None and b>a:
                ax.barh(i,100*(b-a)/horizon,left=100*a/horizon,height=.48,color=color,zorder=2)
        hold=holds.get(task["task_id"])
        if hold is not None and task.get("service_end_s") is not None:
            end=horizon if hold["end_s"] is None else hold["end_s"]
            if end>task["service_end_s"]:
                ax.hlines(i,100*task["service_end_s"]/horizon,100*end/horizon,colors=GREY,
                         linestyles="--",linewidth=1.1)
        ax.scatter(100*task["drop_complete_s"]/horizon,i,color="white",edgecolors=TEAL,s=17,zorder=3)
    ax.set_yticks(range(len(rows)),labels=[
        f"{i+1:02d} {load[t['task_id']]} · {t['crane_id']}" for i,t in enumerate(rows)
    ])
    ax.invert_yaxis()
    ax.set(xlim=(0,100),xlabel="时窗相对进度（%）")
    ax.grid(axis="x",color=LINE)
    handles=[Patch(facecolor=c,label=n) for c,n in
             (("#C9D7DD","等起吊"),(TEAL,"起吊至落包"),(GOLD,"等待开工"),(BLUE,"绑定工序"))]
    handles.append(Line2D([0],[0],ls="--",linewidth=1,color=GREY,label="对应资源续占"))
    ax.legend(handles=handles,ncol=5,bbox_to_anchor=(0,1.05),loc="lower left",handlelength=1.4,
              columnspacing=1.1,borderaxespad=0,fontsize=8.1)
    note(fig,"W06 条件见证 · FCFS · 9 项完工（确认 EF 17 项），按起吊顺序匿名编号。空心圆表示落包。")
    export(fig,"stage04_q1_gantt.pdf","stage04_q1_gantt.png")


def q1_tracks(data):
    horizon=data["horizon_s"]
    paths=defaultdict(list)
    for segment in data["trajectories"]:
        paths[segment["crane_id"]].append(segment)
    for cid in CRANES:
        paths[cid].sort(key=lambda row:row["t0_s"])
        seq=paths[cid]
        if not seq or seq[0]["t0_s"]!=0 or abs(seq[-1]["t1_s"]-horizon)>1e-8:
            raise ValueError("Five crane coverage is incomplete.")
        if any(abs(a["t1_s"]-b["t0_s"])>1e-8 or abs(a["x1"]-b["x0"])>1e-8
               for a,b in zip(seq,seq[1:])):
            raise ValueError("Discontinuous archived Q1 track.")
    if not data["gap"]["ok"]:
        raise ValueError("The source must be a validated reference witness.")
    fig,ax=plt.subplots(figsize=(7.5,3.55))
    fig.subplots_adjust(left=.119,right=.98,top=.86,bottom=.20)
    gap_at=data["gap"]["time_s"]
    gap_x=[]
    colors=(GREY,BLUE,TEAL,RUST,GREY)
    styles=("--","-","-","-",":")
    for cid,color,style in zip(CRANES,colors,styles):
        seq=paths[cid]
        ax.plot([seq[0]["t0_s"]*100/horizon]+[s["t1_s"]*100/horizon for s in seq],
                [seq[0]["x0"]]+[s["x1"] for s in seq],color=color,label=cid,
                linewidth=1.6 if style=="-" else 1.25,ls=style)
        for s in seq:
            if s["mode"]=="yield":
                ax.plot([100*s["t0_s"]/horizon,100*s["t1_s"]/horizon],[s["x0"],s["x1"]],
                        color=color,lw=2.5,alpha=.72,solid_capstyle="round")
            if cid in data["gap"]["pair"] and s["t0_s"]<=gap_at<=s["t1_s"]:
                y=s["x0"]+(gap_at-s["t0_s"])*s["v0"]
                if not any(abs(v-y)<1e-8 for v in gap_x):
                    gap_x.append(y)
    t=100*gap_at/horizon
    if len(gap_x)!=2 or abs(abs(gap_x[1]-gap_x[0])-data["gap"]["min_gap"])>1e-8:
        raise ValueError("Archived minimum-gap witness does not match positions.")
    ax.plot([t,t],gap_x,color="#1B2837",marker="o",ms=3.5,lw=1.35,zorder=5)
    ax.annotate(f"最小间距 {data['gap']['min_gap']:g}",(t,sum(gap_x)/2),xytext=(t+2,88),
                fontsize=8.4,arrowprops={"arrowstyle":"-","lw":.8,"color":GREY})
    ax.set(xlim=(0,100),ylim=(-4,106),xlabel="时窗相对进度（%）",ylabel="轨道位置（归一化单位）")
    ax.legend(ncol=5,bbox_to_anchor=(0,1.02),loc="lower left",columnspacing=1.25)
    ax.grid(axis="y",color=LINE,alpha=.75)
    note(fig,"W06 条件见证 · FCFS · 五车全窗 · 灰线为 150 t 车占轨，粗线段为待避移动。")
    export(fig,"stage04_q1_tracks.pdf","stage04_q1_tracks.png")


def q2_calibration(matrix):
    samples=read(B/"Q2_EVIDENCE_SUMMARY.json")["samples"]
    names={
        ("cast_duration/CC3/L0","lognormal"):"CC3 浇铸比例 · 对数正态",
        ("lf_duration/LF1/L0","block_pair"):"LF1 处理历时 · 邻炉配对",
        ("slag_duration/2#倒渣位/L0","empirical"):"2号翻渣 · 经验",
        ("slag_duration/3#倒渣位/L0","block_pair"):"3号翻渣 · 邻炉配对",
        ("slag_duration/3#倒渣位/L0","empirical"):"3号翻渣 · 单项经验",
    }
    rows={(v["stratum"],v["family"]):v for g in matrix["windows"].values() for v in g["active_random_strata"]}
    fig,(left,right)=plt.subplots(1,2,figsize=(7.5,3.55))
    fig.subplots_adjust(left=.30,right=.95,bottom=.255,top=.82,wspace=.24)
    y=np.arange(len(names))
    for j,(key,label,color) in enumerate((("train","训练",BLUE),("validation","验证",TEAL),
                                         ("final_holdout","回顾留出",GOLD))):
        left.barh(y+(j-1)*.22,[rows[x]["sample_counts"][key] for x in names],height=.19,color=color,label=label)
    left.set(yticks=y,yticklabels=list(names.values()),xlabel="样本数",xlim=(0,160))
    left.invert_yaxis(); left.grid(axis="x",color=LINE)
    left.legend(ncol=3,loc="lower left",bbox_to_anchor=(-.02,1.03),handlelength=1,columnspacing=.85,
                borderaxespad=0,fontsize=8.1)
    distances=[rows[k]["held_out_metrics"]["cdf_distance"] for k in names]
    right.hlines(y,0,distances,color=LINE,linewidth=1.15)
    right.scatter(distances,y,color=RUST,s=23,zorder=3)
    for yy,val in zip(y,distances):
        right.text(val+.008,yy,f"{val:.3f}",va="center",fontsize=8.3)
    right.set(yticks=y,yticklabels=[],xlabel="回顾留出 CDF 最大差",xlim=(0,.27))
    right.set_ylim(left.get_ylim())
    right.text(0,1.055,"冻结分布的留出评价",transform=right.transAxes,weight="bold",fontsize=9)
    used=samples["included_in_model"]
    fig.text(.055,.088,f"全账本 {samples['total']:,} 条 · 入模训练 {used['train']:,}／验证 {used['validation']:,}／留出 {used['final_holdout']:,}",
             fontsize=8.2,color=GREY)
    note(fig,"两窗用到的层及其回退方法。3号翻渣的两种方法沿用同一分层，样本不重复计数。")
    export(fig,"stage04_q2_calibration.pdf","stage04_q2_calibration.png",(left,right))


def q2_pairs(matrix):
    historical=read(A/"q2_results/q2_summary.json")["experiments"]
    cohorts=[(g["window"],g["replicates"],g["paired"],True) for g in historical if g["condition"]=="main"]
    cohorts.extend((k,g["formal_replicates"],g["detail"]["paired"],False) for k,g in matrix["synthetic"]["formal"].items())
    comparisons=("tight_margin_minus_fcfs","quantile_buffer_minus_fcfs","quantile_buffer_minus_tight_margin")
    names=("余量 − FCFS","缓冲 − FCFS","缓冲 − 余量")
    fig,axes=plt.subplots(1,2,figsize=(7.5,3.65))
    fig.subplots_adjust(left=.18,right=.975,bottom=.22,top=.82,wspace=.22)
    for ax,(metric,label) in zip(axes,(("completed_ef","绑定工序完成差（项）"),
                                      ("on_time","准点座包数差（项）"))):
        for j,(name,color,marker) in enumerate(zip(names,(BLUE,TEAL,RUST),("o","s","^"))):
            for i,(_,_,pairs,is_history) in enumerate(cohorts):
                cell=pairs[comparisons[j]]
                stat=cell[metric] if is_history else cell["metrics"][metric]
                mean=stat["mean"]
                interval=stat.get("ci95_mean_t",stat.get("ci95"))
                errors=[[mean-interval[0]],[interval[1]-mean]] if interval else None
                ax.errorbar(mean,i+(j-1)*.22,xerr=errors,fmt=marker,color=color,markersize=4.7,
                            linewidth=1.1,capsize=2.5,label=name if i==0 else None)
        ax.axvline(0,color=GREY,lw=.75)
        ax.axhspan(-.47,1.48,color=PALE,zorder=-2)
        ax.set(xlim=(-.18,1.16),ylim=(3.53,-.53),xlabel=label)
        ax.set_yticks(range(len(cohorts)),labels=[f"{w}（{n} 对）" for w,n,_,_ in cohorts])
        ax.grid(axis="x",color=LINE)
    axes[1].tick_params(axis="y",labelleft=False)
    axes[0].legend(ncol=3,loc="lower left",bbox_to_anchor=(-.01,1.05),fontsize=8.1,
                   columnspacing=.87,handlelength=.8,borderaxespad=0)
    note(fig,"底纹为条件历史窗口，S1/S2 为合成竞争。横线为配对均值的 95% 区间，零宽区间显示为点。")
    export(fig,"stage04_q2_pairs.pdf","stage04_q2_pairs.png",axes)


def q3_logic():
    fig,ax=plt.subplots(figsize=(7.5,2.95))
    fig.subplots_adjust(left=.025,right=.975,top=.96,bottom=.07)
    ax.set(xlim=(0,1),ylim=(0,1)); ax.axis("off")
    ax.text(.035,.94,"物理与信息时钟（示例顺序）",weight="bold",fontsize=10)
    for x,label,color in (
        (.035,"物理发生\n"+r"$t_{\mathrm{f}}$",RUST),(.285,"故障公告\n"+r"$t_{\mathrm{o}}$",BLUE),
        (.535,"物理恢复\n"+r"$t_{\mathrm{r}}$",RUST),(.785,"恢复确认\n"+r"$t_{\mathrm{c}}$",BLUE),
    ):
        box(ax,x,.65,.18,.2,label,color=color,fill="white")
    for x in (.215,.465,.715): arrow(ax,(x,.75),(x+.07,.75))
    ax.text(.035,.52,"仿真状态与派车承诺",weight="bold",fontsize=10)
    for x,label in ((.035,"冻结前缀\n保留持有与占轨"),(.285,"更新可见状态\n识别受影响任务"),
                    (.535,"局部修复\n必要时扩窗"),(.785,"连续可行性核验\n提交首项动作")):
        box(ax,x,.21,.18,.2,label,color=TEAL,fs=9.5)
    for x in (.215,.465,.715): arrow(ax,(x,.31),(x+.07,.31),TEAL)
    ax.text(.035,.07,"物理门约束工艺，公告约束决策。恢复许可后才核验与提交可执行的续行。",fontsize=8.5,color=GREY)
    export(fig,"stage04_q3_logic.pdf","stage04_q3_logic.png")


def q3_revision():
    summary=read(C/"q3_revision_summary.json")
    names=("R1 在途接收位关闭","R2 接收位占用与组合故障","R3 空驶停机","R4 带载停机")
    groupkeys=("R1_incoming_seat","R2_occupied_seat_combination","R3_empty_crane","R4_loaded_crane")
    groups=[summary["groups"][key] for key in groupkeys]
    if any(g["paired_n"]!=2 for g in groups):
        raise ValueError("Use the two paired PR22 repetitions for each scenario.")
    fig,axes=plt.subplots(1,2,figsize=(7.5,3.7))
    fig.subplots_adjust(left=.26,right=.97,top=.82,bottom=.22,wspace=.27)
    for ax,(metric,stop,label) in zip(axes,(("completed_ef",5,"EF 完工（项；分母 5）"),
                                            ("on_time",2,"准点座包（项；分母 2）"))):
        for j,(policy,pname,color,marker) in enumerate(
                zip("ABC",("固定参考","局部修复","滚动修复"),(GREY,TEAL,RUST),("o","s","^"))):
            for i,group in enumerate(groups):
                stat=group["policies"][policy]["metrics"][metric]
                if stat["n"]!=2:
                    raise ValueError("Incomplete PR22 metric.")
                value, yi=stat["mean"], i+(j-1)*.23
                ax.scatter(value,yi,c=color,marker=marker,s=26,label=pname if i==0 else None,zorder=3)
                ax.text(value+.06*stop,yi,f"{value:g}",ha="left",va="center",fontsize=8,color=color)
        ax.set(xlim=(-.1*stop,1.11*stop),ylim=(3.52,-.52),xlabel=label,xticks=range(stop+1))
        ax.set_yticks(range(4),labels=names); ax.grid(axis="x",color=LINE)
    axes[1].tick_params(axis="y",labelleft=False)
    axes[0].legend(ncol=3,loc="lower left",bbox_to_anchor=(-.03,1.05),fontsize=8.3,
                   columnspacing=1.1,handlelength=.8,borderaxespad=0)
    note(fig,"PR #22 合成注入 · 每情景 2 对。点为同组均值，公开汇总未提供逐重复点。")
    export(fig,"stage04_q3_revision.pdf","stage04_q3_revision.png",axes)


def main():
    configure()
    OUT.mkdir(exist_ok=True)
    system()
    if "--public-only" not in sys.argv:
        q1=q1_input()
        q1_gantt(q1)
        q1_tracks(q1)
    matrix=read(A/"Q2_A2_EVIDENCE_MATRIX.json")
    q2_calibration(matrix)
    q2_pairs(matrix)
    q3_logic()
    q3_revision()


if __name__=="__main__":
    main()
