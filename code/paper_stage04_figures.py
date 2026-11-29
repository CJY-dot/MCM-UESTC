"""Render Chinese manuscript figures from the frozen Q1–Q3 evidence."""

import argparse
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
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures"
STAGE = ROOT / "stages/03_implementation"
A, C = (STAGE / role for role in ("A", "C"))
SLATE, TEAL, BLUE, RUST = "#202124", "#166B72", "#355C7D", "#9A5A3C"
GOLD, GREY, PALE, LINE = "#B38B3C", "#4D555B", "#EEF2F5", "#D7DDE2"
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
        "font.family": "sans-serif", "font.sans-serif": [chinese, "DejaVu Sans"], "font.size": 9.5,
        "axes.labelcolor": "#202124", "text.color": "#202124", "xtick.color": "#202124", "ytick.color": "#202124",
        "axes.labelsize": 9.5, "axes.titlesize": 10, "xtick.labelsize": 9, "ytick.labelsize": 9,
        "legend.fontsize": 9, "mathtext.fontset": "stixsans",
        "axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
        "axes.linewidth": .9, "axes.edgecolor": "#30343B", "axes.axisbelow": True,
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


def flow_frame(ax):
    """Keep process diagrams in a bordered frame rather than on bare canvas."""
    ax.add_patch(Rectangle((0, 0), 1, 1, transform=ax.transAxes,
                           facecolor="white", edgecolor="#30343B", linewidth=.9))


def box(ax, x, y, w, h, label, *, color=TEAL, fill=PALE, ls="-", fs=9.5):
    ax.add_patch(FancyBboxPatch((x,y), w,h, boxstyle="square,pad=0.006",
                                facecolor=fill, edgecolor=color, linewidth=1, linestyle=ls))
    ax.text(x+w/2, y+h/2, label, ha="center", va="center", fontsize=fs)


def arrow(ax, a, b, color=GREY, dashed=False):
    ax.annotate("", b, a, arrowprops={
        "arrowstyle":"-|>", "color":color, "linewidth":1.1, "shrinkA":0, "shrinkB":0,
        "linestyle":"--" if dashed else "-"})


def system(lang="zh"):
    en = lang == "en"
    fig, ax = plt.subplots(figsize=(7.5,3.15))
    fig.subplots_adjust(left=.035,right=.965,top=.96,bottom=.055)
    ax.set(xlim=(0,1), ylim=(0,1)); ax.axis("off"); flow_frame(ax)
    box(ax,.035,.77,.18,.12,"Converter" if en else "转炉", fill="#EAF1F5")
    box(ax,.30,.77,.41,.12,"Planned LF/RH refining route" if en else "按计划经过 LF、RH 等精炼工序", fill="#EAF1F5")
    box(ax,.785,.77,.18,.12,"Caster" if en else "连铸", fill="#EAF1F5")
    for left,right in ((.215,.30),(.71,.785)):
        arrow(ax,(left,.83),(right,.83),TEAL)
    ax.text(.035,.947,"Loaded-ladle transport" if en else "重包运输",fontsize=9.5,weight="bold")
    box(ax,.035,.49,.70,.13,
        "EF shared-track cranes: loaded, empty and repositioning\nPrecedence, ownership, capacity and clearance"
        if en else "EF 共轨五车：重包、空包、空车调位\n任务前序、唯一持有、资源容量与安全净距",
        color=BLUE,fill="#E6EEF4")
    box(ax,.785,.48,.18,.15,"Ferry cars / hot repair\nExternal handoffs" if en else "渡车、热修\n外部交接",color=GREY,fill="#F5F5F5",ls="--",fs=9.5)
    arrow(ax,(.875,.77),(.875,.635),dashed=True)
    arrow(ax,(.735,.555),(.785,.555),dashed=True)
    labels = (("Q1 Fixed durations\nConstant speeds", "Q2 Random durations\nSegmented dynamics", "Q3 Fault notices\nRepair and rolling")
              if en else ("Q1 确定历时\n匀速预约", "Q2 随机历时\n分段动力学", "Q3 故障公告\n局部修复与滚动"))
    for x,label,color in zip((.035,.36,.685),labels,(BLUE,TEAL,RUST)):
        box(ax,x,.16,.275,.15,label,color=color,fill="#F5F7F9")
    arrow(ax,(.31,.235),(.36,.235))
    arrow(ax,(.635,.235),(.685,.235))
    ax.text(.035,.375,"Shared events, resource states and independent feasibility replay" if en
            else "三问共用事件、资源状态和独立可行性回放",fontsize=9.5,weight="bold")
    suffix = "_en" if en else ""
    export(fig,f"stage04_system{suffix}.pdf",f"stage04_system{suffix}.png")


def q1_input(delivery):
    data = read(delivery/"base/fcfs/q1_dispatch_result.json")
    runs = read(delivery/"q1_run_record.json")["runs"]
    canonical = json.dumps(data,sort_keys=True,ensure_ascii=False,allow_nan=False).encode("utf-8")
    expected = next(r["result_sha256"] for r in runs if r["scenario"]=="base" and r["policy"]=="fcfs")
    if sha256(canonical).hexdigest()!=expected:
        raise ValueError("Q1 archived canonical result differs from the source manifest.")
    if data["source"]!="stage03-q1-b-Q1W06" or data["metrics"]["completed_ef"]!=9:
        raise ValueError("This figure uses the W06 base FCFS conditional witness.")
    return data


def q1_gantt(data, delivery):
    horizon = data["horizon_s"]
    rows = sorted((t for t in data["tasks"] if t["status"]=="completed"),
                  key=lambda t:t["pickup_start_s"])
    scenario = read(delivery/"base/q1_planning_scenario.json")
    labels = {"empty_ladle": "空包", "loaded": "重包"}
    load = {t["id"]: labels[t["load_state"]] for t in scenario["tasks"]}
    holds = {x["task_id"]:x for x in data["occupancy"] if x["role"] in
             {"refine_and_holding","slag_and_holding","casting"}}
    fig, ax = plt.subplots(figsize=(7.5,3.6))
    fig.subplots_adjust(left=.20,right=.98,top=.84,bottom=.15)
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
              columnspacing=1.1,borderaxespad=0,fontsize=9)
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
    fig,ax=plt.subplots(figsize=(7.5,3.25))
    fig.subplots_adjust(left=.119,right=.98,top=.85,bottom=.17)
    gap_at=data["gap"]["time_s"]
    gap_x=[]
    colors=(GREY,BLUE,TEAL,RUST,GREY)
    styles=("--","-","-","-",":")
    for cid,color,style in zip(CRANES,colors,styles):
        seq=paths[cid]
        ax.plot([seq[0]["t0_s"]*100/horizon]+[s["t1_s"]*100/horizon for s in seq],
                [seq[0]["x0"]]+[s["x1"] for s in seq],color=color,label=cid,
                linewidth=1.6 if style=="-" else 1.25,ls=style,solid_capstyle="butt")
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
                fontsize=9,arrowprops={"arrowstyle":"-","lw":.8,"color":GREY})
    ax.set(xlim=(0,100),ylim=(-4,106),xlabel="时窗相对进度（%）",ylabel="轨道位置（归一化单位）")
    ax.legend(ncol=5,bbox_to_anchor=(0,1.02),loc="lower left",columnspacing=1.25)
    ax.grid(axis="y",color=LINE,alpha=.75)
    export(fig,"stage04_q1_tracks.pdf","stage04_q1_tracks.png")


def q2_calibration(matrix, lang="zh"):
    en = lang == "en"
    names={
        ("cast_duration/CC3/L0","lognormal"):"CC3 casting ratio / lognormal" if en else "CC3 浇铸比例 · 对数正态",
        ("lf_duration/LF1/L0","block_pair"):"LF1 duration / adjacent blocks" if en else "LF1 处理历时 · 邻炉配对",
        ("slag_duration/2#倒渣位/L0","empirical"):"Deslagging 2 / empirical" if en else "2号翻渣 · 经验",
        ("slag_duration/3#倒渣位/L0","block_pair"):"Deslagging 3 / adjacent blocks" if en else "3号翻渣 · 邻炉配对",
        ("slag_duration/3#倒渣位/L0","empirical"):"Deslagging 3 / single empirical" if en else "3号翻渣 · 单项经验",
    }
    rows={(v["stratum"],v["family"]):v for g in matrix["windows"].values() for v in g["active_random_strata"]}
    fig,(left,right)=plt.subplots(1,2,figsize=(7.5,3.12))
    fig.subplots_adjust(left=.30,right=.95,bottom=.16,top=.80,wspace=.24)
    y=np.arange(len(names))
    for j,(key,label,color) in enumerate((("train","Training" if en else "训练",BLUE),("validation","Validation" if en else "验证",TEAL),
                                         ("final_holdout","Holdout" if en else "回顾留出",GOLD))):
        left.barh(y+(j-1)*.22,[rows[x]["sample_counts"][key] for x in names],height=.19,color=color,label=label)
    left.set(yticks=y,yticklabels=list(names.values()),xlabel="Sample count" if en else "样本数",xlim=(0,160))
    left.invert_yaxis(); left.grid(axis="x",color=LINE)
    left.legend(ncol=3,loc="lower left",bbox_to_anchor=(-.02,1.03),handlelength=1,columnspacing=.85,
                borderaxespad=0,fontsize=9)
    distances=[rows[k]["held_out_metrics"]["cdf_distance"] for k in names]
    right.hlines(y,0,distances,color=LINE,linewidth=1.15)
    right.scatter(distances,y,color=RUST,s=23,zorder=3)
    for yy,val in zip(y,distances):
        right.text(val+.008,yy,f"{val:.3f}",va="center",fontsize=9)
    right.set(yticks=y,yticklabels=[],xlabel="Holdout maximum CDF difference" if en else "回顾留出 CDF 最大差",xlim=(0,.27))
    right.set_ylim(left.get_ylim())
    right.text(0,1.055,"Distribution discrepancy on holdout" if en else "留出集分布误差",transform=right.transAxes,weight="bold",fontsize=9.5)
    suffix = "_en" if en else ""
    export(fig,f"stage04_q2_calibration{suffix}.pdf",f"stage04_q2_calibration{suffix}.png",(left,right))


def q2_pairs(matrix, lang="zh"):
    en = lang == "en"
    historical=read(A/"q2_results/q2_summary.json")["experiments"]
    cohorts=[(g["window"],g["replicates"],g["paired"],True) for g in historical if g["condition"]=="main"]
    cohorts.extend((k,g["formal_replicates"],g["detail"]["paired"],False) for k,g in matrix["synthetic"]["formal"].items())
    comparisons=("tight_margin_minus_fcfs","quantile_buffer_minus_fcfs","quantile_buffer_minus_tight_margin")
    names=("Margin − FCFS","Buffer − FCFS","Buffer − margin") if en else ("余量 − FCFS","缓冲 − FCFS","缓冲 − 余量")
    fig,axes=plt.subplots(1,2,figsize=(7.5,3.25))
    fig.subplots_adjust(left=.18,right=.975,bottom=.17,top=.80,wspace=.22)
    for ax,(metric,label) in zip(axes,(("completed_ef","Linked-operation completion difference" if en else "绑定工序完成差（项）"),
                                      ("on_time","On-time seating difference" if en else "准点座包数差（项）"))):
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
        ax.set_yticks(range(len(cohorts)),labels=[f"{w} ({n} pairs)" if en else f"{w}（{n} 对）" for w,n,_,_ in cohorts])
        ax.grid(axis="x",color=LINE)
    axes[1].tick_params(axis="y",labelleft=False)
    axes[0].legend(ncol=3,loc="lower left",bbox_to_anchor=(-.01,1.05),fontsize=9,
                   columnspacing=.87,handlelength=.8,borderaxespad=0)
    suffix = "_en" if en else ""
    export(fig,f"stage04_q2_pairs{suffix}.pdf",f"stage04_q2_pairs{suffix}.png",axes)


def q3_logic(lang="zh"):
    en = lang == "en"
    fig,ax=plt.subplots(figsize=(7.5,2.65))
    fig.subplots_adjust(left=.025,right=.975,top=.96,bottom=.07)
    ax.set(xlim=(0,1),ylim=(0,1)); ax.axis("off"); flow_frame(ax)
    ax.text(.035,.94,"Physical and information clocks (illustrative order)" if en else "物理与信息时钟（示例顺序）",weight="bold",fontsize=9.5)
    labels = (("Physical failure\n"+r"$t_{\mathrm{f}}$", "Notification\n"+r"$t_{\mathrm{o}}$",
               "Physical recovery\n"+r"$t_{\mathrm{r}}$", "Recovery confirmed\n"+r"$t_{\mathrm{c}}$")
              if en else ("物理发生\n"+r"$t_{\mathrm{f}}$", "故障公告\n"+r"$t_{\mathrm{o}}$",
                          "物理恢复\n"+r"$t_{\mathrm{r}}$", "恢复确认\n"+r"$t_{\mathrm{c}}$"))
    for x,label,color in zip((.035,.285,.535,.785),labels,(RUST,BLUE,RUST,BLUE)):
        box(ax,x,.65,.18,.2,label,color=color,fill="#F3F5F7")
    for x in (.215,.465,.715): arrow(ax,(x,.75),(x+.07,.75))
    ax.text(.035,.52,"Simulation state and dispatch commitments" if en else "仿真状态与派车承诺",weight="bold",fontsize=9.5)
    labels = (("Freeze prefix\nRetain ownership and track", "Update visible state\nFind affected tasks",
               "Local repair\nExpand if needed", "Check continuous feasibility\nCommit first action")
              if en else ("冻结前缀\n保留持有与占轨", "更新可见状态\n识别受影响任务",
                          "局部修复\n必要时扩窗", "连续可行性核验\n提交首项动作"))
    for x,label in zip((.035,.285,.535,.785),labels):
        box(ax,x,.21,.18,.2,label,color=TEAL,fs=9.5,fill="#EDF4F3")
    for x in (.215,.465,.715): arrow(ax,(x,.31),(x+.07,.31),TEAL)
    suffix = "_en" if en else ""
    export(fig,f"stage04_q3_logic{suffix}.pdf",f"stage04_q3_logic{suffix}.png")


def q3_revision(lang="zh"):
    en = lang == "en"
    summary=read(C/"q3_revision_summary.json")
    names=("R1 Receiving closed in transit", "R2 Occupied receiving / combined fault",
           "R3 Unloaded stoppage", "R4 Loaded stoppage") if en else (
           "R1 在途接收位关闭","R2 接收位占用与组合故障","R3 空驶停机","R4 带载停机")
    groupkeys=("R1_incoming_seat","R2_occupied_seat_combination","R3_empty_crane","R4_loaded_crane")
    groups=[summary["groups"][key] for key in groupkeys]
    if any(g["paired_n"]!=2 for g in groups):
        raise ValueError("Use the two paired PR22 repetitions for each scenario.")
    fig,axes=plt.subplots(1,2,figsize=(7.5,3.2))
    fig.subplots_adjust(left=.24,right=.965,top=.81,bottom=.17,wspace=.24)
    seats, recovery = axes
    for j,(policy,pname,color,marker) in enumerate(
            zip("ABC",("Fixed reference","Local repair","Rolling repair") if en else ("固定参考","局部修复","滚动修复"),(GREY,TEAL,RUST),("o","s","^"))):
        for i,group in enumerate(groups):
            row=group["policies"][policy]
            stats=row["metrics"]
            y=i+(j-1)*.24
            on_time=stats["on_time"]
            assert on_time["n"]==2
            seats.scatter(on_time["mean"],y,c=color,marker=marker,s=31,
                          label=pname if i==0 else None,zorder=3)
            if row["recovery"].get("right_censored")==2:
                bound=stats["recovery_censor_lower_s"]
                assert bound["n"]==2 and stats["recovery_elapsed_s"]["n"]==0
                x=bound["mean"]
                recovery.scatter(x,y,edgecolor=color,facecolor="white",s=23,zorder=4)
                recovery.annotate("",(x+105,y),(x,y),arrowprops={
                    "arrowstyle":"->","color":color,"lw":1.15,"shrinkA":3,"shrinkB":0})
            else:
                observed=stats["recovery_elapsed_s"]
                assert row["recovery"].get("observed")==2 and observed["n"]==2
                recovery.scatter(observed["mean"],y,c=color,marker=marker,s=31,zorder=3)
    seats.set(xlim=(-.15,2.23),xlabel="On-time seatings" if en else "准点座包（项）",xticks=(0,1,2))
    recovery.set(xlim=(1350,2990),xlabel="Time from failure to recovery (s)" if en else "从故障到恢复（s）",xticks=(1400,1800,2200,2600))
    for ax in axes:
        ax.set_ylim(3.52,-.52)
        ax.set_yticks(range(4),labels=names); ax.grid(axis="x",color=LINE)
    axes[1].tick_params(axis="y",labelleft=False)
    axes[0].legend(ncol=3,loc="lower left",bbox_to_anchor=(-.03,1.05),fontsize=9,
                   columnspacing=1.1,handlelength=.8,borderaxespad=0)
    suffix = "_en" if en else ""
    export(fig,f"stage04_q3_revision{suffix}.pdf",f"stage04_q3_revision{suffix}.png",axes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-only", action="store_true")
    parser.add_argument("--q1-delivery", type=Path, default=ROOT/"local/stage03_a_q1/delivery")
    parser.add_argument("--svg-preview", action="store_true")
    args = parser.parse_args()
    configure()
    OUT.mkdir(exist_ok=True)
    for lang in ("zh", "en"):
        system(lang)
        q3_logic(lang)
    if not args.public_only:
        q1=q1_input(args.q1_delivery)
        q1_gantt(q1,args.q1_delivery)
        q1_tracks(q1)
    matrix=read(A/"Q2_A2_EVIDENCE_MATRIX.json")
    for lang in ("zh", "en"):
        q2_calibration(matrix, lang)
        q2_pairs(matrix, lang)
        q3_revision(lang)


if __name__=="__main__":
    main()
