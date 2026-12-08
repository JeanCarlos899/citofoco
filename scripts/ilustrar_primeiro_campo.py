"""Figuras da avaliação de ordenação de campos."""
from io import BytesIO
from zipfile import ZipFile
from pathlib import Path
import json

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import PercentFormatter, MaxNLocator
from PIL import Image

from scripts.avaliar_primeiro_campo import DATA, load_groups, ordered

OUT = Path('artigo/figuras')
BLUE = '#136477'
ORANGE = '#a4481f'


def read_image(archive, name):
    return Image.open(BytesIO(archive.read(f'images/{name}.png'))).convert('RGB')


def save(fig, name):
    fig.savefig(OUT / (name+'.pdf'), dpi=160, bbox_inches='tight', pad_inches=.08)
    plt.close(fig)


def plot_queue_example(archive, fields, name="exemplo-fila"):
    detector = ordered(fields, 'detector')
    cascade = ordered(fields, 'cascata')
    target = cascade[0]
    first_detector = next(i for i, item in enumerate(detector, 1) if item['targets'])
    assert detector[first_detector - 1]['field'] == target['field']
    assert sum(bool(item['targets']) for item in fields) == 1

    fig = plt.figure(figsize=(7.5, 2.7))
    images = {item['field']: read_image(archive, item['field']) for item in fields}
    ink, muted = '#18262d', '#435761'
    label_x = .015
    for index in range(len(fields)):
        x = .043 + index * .119
        fig.text(x + .045, .937, f'{index + 1}º lugar', ha='center', size=8.5, color=muted)

    for title, sequence, label_y, image_y in [
        ('A  Detector por contagem', detector, .850, .471),
        ('B  Detector + classificador', cascade, .405, .026),
    ]:
        fig.text(label_x, label_y, title, size=11, weight='bold', color=ink)
        for index, item in enumerate(sequence):
            field = item['field']
            number = int(field.rsplit('_', 1)[1])
            positive = field == target['field']
            x = .043 + index * .119
            tile = fig.add_axes([x, image_y + .072, .09, .249])
            tile.imshow(images[field])
            tile.set_xticks([])
            tile.set_yticks([])
            for spine in tile.spines.values():
                spine.set_color(BLUE if positive else '#b9c6cb')
                spine.set_linewidth(2 if positive else .55)
            fig.text(x + .045, image_y, f'Campo {number:02}', size=8.5, ha='center',
                     color=BLUE if positive else ink, weight='bold' if positive else 'normal')

    fig.add_artist(plt.Line2D([.65,.65],[.03,.90], transform=fig.transFigure, color='#d6dfe3', lw=.8))
    panel = fig.add_axes([.682, .164, .303, .660])
    panel.imshow(images[target['field']])
    panel.set_axis_off()
    number = int(target['field'].rsplit('_', 1)[1])
    fig.text(.833,.899,f'Campo {number:02} · referência',ha='center',color=BLUE,size=10.5,weight='bold')
    step = 1024 / 3
    for col, row in target['targets']:
        for color, width in [('#10212b',3.3),('#ffe16d',1.7)]:
            panel.add_patch(Rectangle(
                (col*step+8,row*step+8),step-16,step-16,
                fill=False,edgecolor=color,lw=width
            ))
    fig.text(.833, .075, 'Setores positivos em amarelo', ha='center', size=8.5, color=muted)
    save(fig,name)



def main():
    groups = load_groups()
    example = json.loads((DATA/'exemplo-prioridade.json').read_text())
    with ZipFile('local/riva-completa.zip') as archive:
        img = read_image(archive, example['field'])
        cells = example['cells']
        x,y,det,abnormal = max(cells, key=lambda c:c[3])
        left, top = round(x)-112, round(y)-112
        fig, axes = plt.subplots(1,3,figsize=(8,2.7),layout='constrained')
        for ax in axes:
            ax.set_axis_off()
        axes[0].imshow(img)
        axes[0].set_title('1   Detectar células')
        axes[0].scatter(*zip(*[c[:2] for c in cells]),s=18,facecolors='none',edgecolors='#ffe254',linewidths=.8)
        axes[0].add_patch(Rectangle((left,top),224,224,fill=False,color='#19eaff',lw=2))
        axes[1].imshow(img.crop((left,top,left+224,top+224)))
        axes[1].set_title('2   Classificar recortes')
        axes[2].set_title('3   Ordenar campos')
        for i,r in enumerate(ordered(groups['HSIL_21'],'cascata')):
            val=r['cascata'][0][2]
            axes[2].text(.02,.86-i*.22,f"{i+1}   Campo {r['field'].split('_')[-1]}",transform=axes[2].transAxes)
            axes[2].text(.99,.86-i*.22,f'{val:.4f}'.replace('.',','),ha='right',transform=axes[2].transAxes,color=BLUE)
        save(fig,'fluxo-campos')
        plot_queue_example(archive, groups['LSIL_48'])
    results=json.loads((DATA/'prioridade-resultados.json').read_text())
    curves=results['coverage']
    fig,ax=plt.subplots(figsize=(6.8,2.7),layout='constrained')
    for key,label,color,style in [('aleatoria','Sorteio (expectativa)','#555555','--'),('detector','Detector por contagem',ORANGE,'-.'),('cascata','Detector + classificador',BLUE,'-')]:
        values=curves[key]
        ax.plot(range(1,len(values)+1),values,style,color=color,lw=2,label=label)
        ax.scatter(range(1,len(values)+1),values,s=11,color=color)
    ax.set(xlabel='Campos apresentados por grupo',ylabel='Grupos positivos alcançados',ylim=(.55,1.025))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.grid(axis='y',alpha=.22)
    ax.legend(frameon=False,fontsize=9,loc='lower right')
    save(fig,'cobertura-campos')


if __name__=='__main__':
    main()

