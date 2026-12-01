#!/usr/bin/env python3
"""Aggregate exact-model sample sizes, ADC=0/>0 descriptives and regression forest plots."""
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from common import P,log,dump
root=P('results');dest=root/'comparison';dest.mkdir(parents=True,exist_ok=True)
modes=['baseline','strict5','abc','thirdparty','combined'];coef=[];samples=[];h3=[];missing=[]
for mode in modes:
 d=root/('v45_'+mode)
 assert (d/'07_main_coefficients.csv').exists(),f'Missing model coefficients for {mode}'
 x=pd.read_csv(d/'07_main_coefficients.csv');x['adjustment']=mode;coef.append(x)
 y=pd.read_csv(d/'24a_sample_counts_by_analytic_sample_and_coupling_status.csv');y['adjustment']=mode;samples.append(y)
 p=d/'19_h3_indirect_association.csv'
 if p.exists():
  x=pd.read_csv(p);x['adjustment']=mode;h3.append(x)
 p=d/'06_missingness.csv'
 if p.exists():
  x=pd.read_csv(p);x['adjustment']=mode;missing.append(x)
coef=pd.concat(coef,ignore_index=True);samples=pd.concat(samples,ignore_index=True)
coef.to_csv(dest/'all_model_coefficients.csv',index=False)
samples.to_csv(dest/'adc_zero_positive_sample_counts.csv',index=False)
if h3:pd.concat(h3,ignore_index=True).to_csv(dest/'h3_indirect_by_adjustment.csv',index=False)
if missing:pd.concat(missing,ignore_index=True).to_csv(dest/'missingness_by_adjustment.csv',index=False)
# The v4.5 model engine has made individual H1-H4 figures; this plot compares key terms.
terms=['log1p_adc','coupling_any','positive_log_adc','adc_x_mutual']
sel=coef[coef.term.isin(terms) & coef.model.isin(['H1_CONTINUOUS','H2_CONTINUOUS','H4A','H4B'])].copy()
if not sel.empty:
 sel['model_term']=sel['model']+' : '+sel['term']
 names=list(dict.fromkeys(sel.model_term))
 fig,ax=plt.subplots(figsize=(11,max(5,len(names)*0.75+1)))
 for k,mode in enumerate(modes):
  z=sel[sel.adjustment==mode];y=[];est=[];lo=[];hi=[]
  for i,name in enumerate(names):
   f=z[z.model_term==name]
   if len(f)==0:continue
   r=f.iloc[0];y.append(i+(k-1.5)*0.14);est.append(r.estimate);lo.append(r.ci_low);hi.append(r.ci_high)
  if y:
   est=np.array(est);lo=np.array(lo);hi=np.array(hi)
   ax.errorbar(est,y,xerr=[est-lo,hi-est],fmt='o',capsize=2,label=mode,markersize=4)
 ax.set(yticks=range(len(names)),yticklabels=names,xlabel='Coefficient and 95% dyadic-robust confidence interval',title='ADC coefficient sensitivity across model adjustments')
 ax.axvline(0,color='gray',linewidth=1);ax.invert_yaxis();ax.legend();fig.tight_layout()
 fig.savefig(dest/'coefficient_forest.png',dpi=220);fig.savefig(dest/'coefficient_forest.pdf');plt.close(fig)
log(f'FINAL aggregate tables and figure in {dest}')
