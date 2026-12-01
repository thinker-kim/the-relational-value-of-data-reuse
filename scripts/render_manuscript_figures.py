"""Recreate vector PDFs and 1,000 dpi PNGs from the saved analysis outputs."""
import argparse
from pathlib import Path
from zipfile import ZipFile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, PercentFormatter, StrMethodFormatter
import pandas as pd

plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':9, 'pdf.fonttype':42, 'axes.labelcolor':'#202a33',
                     'xtick.color':'#202a33','ytick.color':'#202a33','text.color':'#202a33',
                     'axes.edgecolor':'#6e7881','axes.linewidth':.65})

def load_table(archive_path, filename):
    if archive_path.is_dir():
        return pd.read_csv(archive_path / "v45_baseline" / filename)
    with ZipFile(archive_path) as archive:
        with archive.open(f"v45_baseline/{filename}") as table:
            return pd.read_csv(table)


def draw(archive_path, output, number, filename, models):
    data = load_table(archive_path, filename)
    moderation=number==4
    fig, axes=plt.subplots(1,2,figsize=(6.5,3.06 if moderation else 2.66))
    fig.subplots_adjust(left=.118,right=.979,bottom=.255 if moderation else .225,top=.88,wspace=.34)
    for index,(ax,model,title) in enumerate(zip(axes,models,['First Coauthorship','Citation Performance'])):
        panel=data[data.model==model]
        groups=panel.groupby('mutual_coauthors',sort=True) if moderation else [(None,panel)]
        for (level,rows), color, style in zip(groups,['#24445d','#476d69','#765637'],['-','--',':']):
            ax.fill_between(rows.adc_raw,rows.ci_low_display,rows.ci_high_display,
                            color=color,alpha=.13 if moderation else .16,linewidth=0)
            ax.plot(rows.adc_raw,rows.pred_display,color=color,linestyle=style,linewidth=1.55,
                    label=str(int(level)) if moderation else None)
        ax.set_title(f'{chr(65+index)}  {title}',loc='left',fontsize=10,weight='semibold',pad=9)
        ax.set_ylabel(['Adjusted probability','Adjusted citation score'][index],fontsize=9,labelpad=5)
        ax.set_xticks([0,.5,1,1.5,2,2.5,3])
        ax.xaxis.set_major_formatter(StrMethodFormatter('{x:g}'))
        ax.set_xlim(-.04,3.04)
        ax.grid(axis='y',color='#e0e4e7',linewidth=.55)
        ax.set_axisbelow(True)
        ax.spines[['top','right']].set_visible(False)
        ax.tick_params(labelsize=8.5,length=2.5,width=.65,pad=3)
        if index==0:
            ax.yaxis.set_major_formatter(PercentFormatter(1,decimals=1 if moderation else 3))
            ax.yaxis.set_major_locator(FixedLocator([0,.005,.01,.015,.02,.025] if moderation else [.0005,.001,.0015,.002]))
        else:
            ax.yaxis.set_major_locator(FixedLocator([.96,.99,1.02,1.05,1.08] if moderation else [.96,.97,.98,.99]))
            ax.yaxis.set_major_formatter(StrMethodFormatter('{x:.2f}'))
    fig.text(.55,.117 if moderation else .072,'Author Data Coupling (ADC)',ha='center',fontsize=9)
    if moderation:
        handles,labels=axes[0].get_legend_handles_labels()
        fig.text(.28,.045,'Prior Mutual Coauthors',ha='center',va='center',fontsize=8.5)
        fig.legend(handles,labels,loc='center left',bbox_to_anchor=(.42,.045),ncol=3,frameon=False,
                   fontsize=8.5,handlelength=2.2,columnspacing=1.6,borderaxespad=0)
    fig.savefig(output/f'Figure{number}.png',dpi=1000,facecolor='white')
    fig.savefig(output/f'Figure{number}.pdf')
    plt.close(fig)

def draw_indirect(archive_path, output):
    row = load_table(archive_path, '19_h3_indirect_association.csv').iloc[0]
    fig=plt.figure(figsize=(6.5,3.15))
    a=fig.add_axes([.025,.085,.54,.88])
    b=fig.add_axes([.625,.19,.35,.755])
    a.set(xlim=(0,1),ylim=(0,1))
    a.axis('off')
    node_style={'boxstyle':'round,pad=.34','fc':'#f0f4f6','ec':'#81919b','lw':.7}
    nodes=[(.12,.37,'ADC'),(.49,.94,'First coauthorship'),(.83,.37,'Citation\nperformance')]
    for x,y,label in nodes:
        a.text(x,y,label,ha='center',va='center',fontsize=8.7,bbox=node_style)
    arrow={'arrowstyle':'->','lw':.95,'color':'#456377','shrinkA':0,'shrinkB':0}
    a.annotate('',(.405,.882),(.175,.46),arrowprops=arrow)
    a.annotate('',(.771,.488),(.586,.882),arrowprops=arrow)
    a.annotate('',(.677,.37),(.197,.37),arrowprops=arrow)
    a.text(.19,.78,f'a = {row.a_path:.6f}***',ha='center',fontsize=8.2)
    a.text(.814,.78,f'b = {row.b_path:.4f}***',ha='center',fontsize=8.2)
    a.text(.45,.158,f'Total c = {row.total_c:.4f}\nDirect c′ = {row.direct_cprime:.4f}',
           ha='center',va='center',fontsize=8.2,linespacing=1.4)
    est,lo,hi=row[['indirect_a_times_b','ci_low_indirect','ci_high_indirect']]
    b.errorbar(est,0,xerr=[[est-lo],[hi-est]],fmt='o',markersize=4.2,capsize=4,lw=1.35,color='#24445d')
    b.axvline(0,color='#7c858d',ls='--',lw=.75)
    b.set(xlim=(-.000007,.000143),ylim=(-.45,.48),yticks=[])
    b.set_xticks([0,.00005,.00010])
    b.xaxis.set_major_formatter(StrMethodFormatter('{x:.5f}'))
    b.spines[['left','right','top']].set_visible(False)
    b.tick_params(axis='x',labelsize=8.4,length=2.5,pad=3)
    b.set_xlabel('Indirect estimate (a × b)',labelpad=5)
    b.text(est,.27,f'{est:.6f}\n[{lo:.6f}, {hi:.6f}]',ha='center',va='bottom',fontsize=8.2,linespacing=1.35)
    fig.savefig(output/'Figure3.png',dpi=1000,facecolor='white')
    fig.savefig(output/'Figure3.pdf')
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Render JASIST Figures 2–4 from the saved v45 baseline results.")
    parser.add_argument("results_zip", type=Path, help="Results folder or original results.zip")
    parser.add_argument("--output", type=Path, default=Path("figures"), help="Destination for PDF and PNG files")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    draw(args.results_zip, args.output, 2, '21_marginal_predictions_H1_H2.csv',
         ['H1_CONTINUOUS', 'H2_CONTINUOUS'])
    draw(args.results_zip, args.output, 4, '22_marginal_predictions_H4.csv', ['H4A', 'H4B'])
    draw_indirect(args.results_zip, args.output)


if __name__ == "__main__":
    main()
