#!/usr/bin/env python3
"""Descriptives and plots from available positive ADC data and API coverage.
No invented ADC=0 dyads. Model-specific zero counts require fully constructed matching.
"""
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from common import P,duck,q,log,dump
c=duck(8,32);res=P('results');res.mkdir(exist_ok=True,parents=True)
f=P('derived/adc/positive_dyads.parquet');assert f.exists(),f
q0=f'SELECT first_data_coupling_year index_year,COUNT(*) positive_dyads,AVG(adc_min_cumulative_t2) mean_adc FROM read_parquet({q(f)}) GROUP BY 1 ORDER BY 1'
d=c.execute(q0).df();d.to_csv(res/'adc_positive_by_index_year.csv',index=False)
x=c.execute(f'''SELECT COUNT(*) n_positive,COUNT(DISTINCT author1_id) n_first_members,COUNT(DISTINCT author2_id) n_second_members,AVG(adc_min_cumulative_t2) mean_adc,
 STDDEV_SAMP(adc_min_cumulative_t2) sd_adc,QUANTILE_CONT(adc_min_cumulative_t2,.5) median_adc,
 QUANTILE_CONT(adc_min_cumulative_t2,.95) p95_adc FROM read_parquet({q(f)})''').df()
x.to_csv(res/'adc_positive_descriptives.csv',index=False)
fig,ax=plt.subplots(figsize=(10,4.5));ax.bar(d.index_year,d.positive_dyads);ax.set(xlabel='First coupling year T',ylabel='Number of positive ADC dyads',title='Positive ADC dyads by index year');fig.tight_layout();fig.savefig(res/'adc_positive_by_index_year.png',dpi=200);fig.savefig(res/'adc_positive_by_index_year.pdf');plt.close(fig)
fig,ax=plt.subplots(figsize=(8,4.5));vals=c.execute(f'SELECT LEAST(adc_min_cumulative_t2,30) adc,COUNT(*) n FROM read_parquet({q(f)}) GROUP BY 1 ORDER BY 1').df();ax.bar(vals.adc,vals.n);ax.set(xlabel='ADC (30 includes >=30)',ylabel='Dyads',title='ADC intensity among positive dyads');fig.tight_layout();fig.savefig(res/'adc_intensity.png',dpi=200);fig.savefig(res/'adc_intensity.pdf');plt.close(fig)
# Explicitly flag not-yet-constructed matched zeros rather than reporting 0.
pd.DataFrame([dict(sample='positive_dyads_pre_eligibility',adc_gt0=int(x.n_positive.iloc[0]),adc_eq0=pd.NA,matched_zero_stage='not yet implemented',h1_n=pd.NA,h2_n=pd.NA,h3_n=pd.NA,h4a_n=pd.NA,h4b_n=pd.NA)]).to_csv(res/'sample_counts_status.csv',index=False)
log(f'Descriptives and plots at {res}; NOTE ADC=0 and H1-H4 fit NOT yet available')
