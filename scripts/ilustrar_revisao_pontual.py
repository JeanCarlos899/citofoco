"""Gera as figuras da cascata pontual a partir dos escores efetivamente avaliados."""
import argparse
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator, PercentFormatter

from prioriza.review import sector
from scripts.avaliar_efetividade import proposed_scores
from scripts.avaliar_fila_detectores_pontuais import load_prediction
from scripts.avaliar_primeiro_campo import analyze, load_groups, ordered
from scripts.avaliar_setores import order_sectors
from scripts.ilustrar_primeiro_campo import BLUE, ORANGE, plot_queue_example, read_image, save
from scripts.testar_recortes import crop


def results_from(predictions):
    groups=load_groups()
    for fields in groups.values():
        for row in fields:
            cells=predictions[row["field"]]
            counts=Counter(sector(x/1024,y/1024) for x,y,*_ in cells)
            row["count"]=len(cells)
            row["detector"]=[[*key,count] for key,count in sorted(counts.items(),key=lambda item:(-item[1],item[0]))]
            row["cascata"]=proposed_scores(cells,3)
    return groups


def path_for_queue(groups):
    for key in ("LSIL_48",*sorted(groups)):
        fields=groups[key]
        positive=[row["field"] for row in fields if row["targets"]]
        if not 3<=len(fields)<=5 or len(positive)!=1:
            continue
        if ordered(fields,"cascata")[0]["field"]!=positive[0]:
            continue
        order=ordered(fields,"detector")
        rank=next(i for i,row in enumerate(order,1) if row["field"]==positive[0])
        if rank>1:
            return key,positive[0],rank
    raise ValueError("Nenhum exemplo elegível.")


def flow(archive,fields,predictions,side,suffix):
    ranks=ordered(fields,"cascata")
    row=ranks[0]
    field=row["field"]
    cells=predictions[field]
    x,y,_,score=max(cells,key=lambda cell:cell[3])
    img=read_image(archive,field)
    fig, axes=plt.subplots(1,3,figsize=(8,2.8),layout="constrained")
    for axis in axes:
        axis.set_axis_off()
    axes[0].imshow(img)
    axes[0].set_title("1   Detectar centros")
    axes[0].scatter(*zip(*(cell[:2] for cell in cells)),s=16,facecolors="none",edgecolors="#ffe254",linewidths=.9)
    axes[0].add_patch(Rectangle((round(x)-side//2,round(y)-side//2),side,side,fill=False,color="#19eaff",lw=2))
    axes[1].imshow(crop(img,x,y,side))
    axes[1].set_title("2   Classificar recortes")
    axes[2].set_title("3   Ordenar os campos")
    for index,result in enumerate(ranks,1):
        place=.88-(index-1)*.17
        val=result["cascata"][0][2] if result["cascata"] else 0.
        axes[2].text(.02,place,f"{index}   Campo {int(result['field'].split('_')[-1]):02}",transform=axes[2].transAxes)
        axes[2].text(.99,place,f"{val:.4f}".replace(".",","),ha="right",transform=axes[2].transAxes,color=BLUE)
    save(fig,f"fluxo-campos-{suffix}")
    return field,score


def coverage(groups,suffix):
    values=analyze(groups)["coverage"]
    fig,ax=plt.subplots(figsize=(6.8,2.7),layout="constrained")
    for key,label,color,style in [
        ("aleatoria","Sorteio (expectativa)","#555555","--"),
        ("detector","Detector por contagem",ORANGE,"-."),
        ("cascata","Detector + classificador",BLUE,"-"),
    ]:
        curve=values[key]
        ax.plot(range(1,len(curve)+1),curve,style,color=color,lw=2,label=label)
        ax.scatter(range(1,len(curve)+1),curve,s=11,color=color)
    ax.set(xlabel="Campos apresentados por grupo",ylabel="Grupos positivos alcançados",ylim=(.55,1.025))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.grid(axis="y",alpha=.22)
    ax.legend(frameon=False,fontsize=9,loc="lower right")
    save(fig,f"cobertura-campos-{suffix}")


def sector_example(archive,row,points,suffix):
    photo=read_image(archive,row["field"])
    target={tuple(key) for key in row["targets"]}
    best=max(points,key=lambda cell:cell[3])
    fig,axes=plt.subplots(1,2,figsize=(8.4,4.1),layout="constrained")
    side=1024/3
    for ax,method,title in zip(axes,("detector","cascata"),("Detector por contagem","Detector + classificador"),strict=True):
        ax.imshow(photo)
        ax.set_title(title,fontsize=12,fontweight="bold")
        ax.set_axis_off()
        for rank,(x,y) in enumerate(order_sectors(row,method),1):
            positive=(x,y) in target
            ax.add_patch(Rectangle((x*side+5,y*side+5),side-10,side-10,fill=False,edgecolor="#ffe360" if positive else "white",linewidth=2.7 if positive else .8))
            ax.text(x*side+39,y*side+45,str(rank),ha="center",va="center",fontsize=10,
                    fontweight="bold",color="#153831" if positive else "white",
                    bbox=dict(boxstyle="circle,pad=.28",facecolor="#ffe360" if positive else "#17382e",edgecolor="white",linewidth=.6))
        viewed=points if method=="detector" else [best]
        sx,sy=zip(*(cell[:2] for cell in viewed))
        ax.scatter(sx,sy,s=25 if method=="detector" else 145,facecolors="none",edgecolors="#142b2a",linewidths=1.9)
        ax.scatter(sx,sy,s=25 if method=="detector" else 145,facecolors="none",edgecolors="white" if method=="detector" else "#49f0ff",linewidths=1.0)
    save(fig,f"exemplo-setores-{suffix}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores",type=Path,required=True)
    parser.add_argument("--size",type=int,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--suffix",default="pontual")
    args=parser.parse_args()
    with ZipFile("local/riva-completa.zip") as archive:
        names=[Path(name).stem for name in sorted(archive.namelist()) if name.startswith("images/") and name.endswith(".png")]
        points=load_prediction(args.scores,names)
        groups=results_from(points)
        key,field,old_rank=path_for_queue(groups)
        plot_queue_example(archive,groups[key],name=f"exemplo-fila-{args.suffix}")
        chosen,score=flow(archive,groups[key],points,args.size,args.suffix)
        sector_rows=[]
        for group in groups.values():
            for row in group:
                target={tuple(cell) for cell in row["targets"]}
                if len(target)!=1 or len(points[row["field"]])<5:
                    continue
                key_target=next(iter(target))
                before=order_sectors(row,"detector").index(key_target)+1
                after=order_sectors(row,"cascata").index(key_target)+1
                if before in (3,4) and after==1:
                    sector_rows.append((row,before,key_target))
        row,before,key_target=next((item for item in sector_rows if item[0]["field"]=="HSIL_32_5"),sector_rows[0])
        sector_example(archive,row,points[row["field"]],args.suffix)
    coverage(groups,args.suffix)
    body=dict(
        queue=dict(group=key,field=field,count=len(groups[key]),old_rank=old_rank),
        flow=dict(field=chosen,score=score,size=args.size),
        sector=dict(field=row["field"],old_rank=before,
                    n=len(points[row["field"]]),
                    n_target=sum(sector(x/1024,y/1024)==key_target for x,y,*_ in points[row["field"]]),
                    score=max(cell[3] for cell in points[row["field"]])),
    )
    args.out.write_text(json.dumps(body,indent=2),encoding="utf-8")
    print(body)


if __name__=="__main__":
    main()
