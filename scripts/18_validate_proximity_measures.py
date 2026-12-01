#!/usr/bin/env python3
"""Full-data descriptive and proximity validation on the saved ABC matching sample."""
import argparse, itertools, math, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from measurement_common import *

D=OUT/'descriptive_statistics'; C=OUT/'correlation'; F=OUT/'figures'; A=OUT/'audits'
SAMPLE={'all_rows':'TRUE','H1_complete':sample_where('H1'),'H2_complete':sample_where('H2'),
        'H1_common_adjusted':sample_where('H1',True),'H2_common_adjusted':sample_where('H2',True)}


def export(c,sql,path):
    csv(c.execute(sql).fetchdf(),path)


def descriptives(c):
    log('Extended raw/model-scale descriptives (exact quantiles)')
    variables=list(dict.fromkeys(RAW+MODEL+['adc_adjusted',ADJ,'adjusted_coupling_any']))
    rows=[]
    for name,w in SAMPLE.items():
        grouping='adc_origin' if 'adjusted' in name else "CASE WHEN is_sampled_zero=1 THEN 'original_matched_zero' ELSE 'original_positive' END"
        for x in variables:
            v=ident(x)
            r=c.execute(f"""WITH s AS (SELECT {v} AS val,{grouping} AS grp FROM validation WHERE {w})
             SELECT COALESCE(grp,'All') AS group_name,COUNT(*) AS n_total,COUNT(val) AS n_observed,
              COUNT(*) FILTER(WHERE val=0) AS n_zero,AVG(val),STDDEV_SAMP(val),MIN(val),
              QUANTILE_CONT(val,[.01,.05,.25,.5,.75,.90,.95,.99]),MAX(val)
             FROM s GROUP BY GROUPING SETS ((),(grp))""").fetchall()
            for grp,n,no,nz,mean,sd,lo,qs,hi in r:
                quantiles=list(qs) if qs is not None else [None]*8
                rows.append([name,grp,x,n,no,n-no,(n-no)/n if n else None,nz,mean,sd,lo,*quantiles,hi])
        log(f'Descriptives complete: {name}')
    csv(pd.DataFrame(rows,columns=['sample','group','variable','n_total','n_observed','n_missing','missing_rate','n_zero','mean','sd','min','p01','p05','p25','median','p75','p90','p95','p99','max']),D/'extended_descriptives.csv')
    export(c,"""SELECT adc_origin,COUNT(*) AS n,AVG(adc) AS original_adc_mean,AVG(adc_adjusted) AS adjusted_adc_mean,
        COUNT(*) FILTER(WHERE unknown_evidence_pairs>0) AS n_with_unknown_evidence,
        COUNT(*) FILTER(WHERE adc_adjusted=adc) AS n_unchanged,
        COUNT(*) FILTER(WHERE adc_adjusted<adc) AS n_reduced FROM validation GROUP BY 1 ORDER BY 1""",D/'thirdparty_transition.csv')
    counts=[]; dist=[]; freq=[]; obs=[]
    for name,w in SAMPLE.items():
        export(c,f"""SELECT index_year,adc_origin,COUNT(*) AS n,COUNT(abc_observed) AS n_abc,
             COUNT(pre5_topic_cosine) AS n_topic,AVG(newco_main) AS newco_rate,
             COUNT(mean_post_mncs_primary) AS n_post_citation,AVG(mean_post_mncs_primary) AS mean_post_mncs,
             GREATEST(0,LEAST(5,2025-(index_year+3)+1)) AS calendar_followup_years,
             (index_year+7<=2025) AS full_calendar_followup
             FROM validation WHERE {w} GROUP BY index_year,adc_origin ORDER BY index_year,adc_origin""",D/f'year_coverage_{name}.csv')
        r=c.execute(f"""SELECT adc_origin,COUNT(*) AS n,COUNT(abc_observed) AS n_abc,COUNT({TOPIC}) AS n_topic,
             COUNT(DISTINCT index_year) AS n_index_years,AVG(newco_main) AS newco_rate,
             COUNT(mean_post_mncs_primary) AS n_citation,AVG(mean_post_mncs_primary) AS mean_post_mncs
             FROM validation WHERE {w} GROUP BY 1 ORDER BY 1""").fetchdf(); r.insert(0,'sample',name); counts.append(r)
        r=c.execute(f"""WITH ids AS (SELECT author1_id AS a,author2_id AS b,index_year FROM validation WHERE {w}),
             pairs AS (SELECT LEAST(a,b) AS lo,GREATEST(a,b) AS hi,COUNT(*) AS n,COUNT(DISTINCT index_year) AS n_years FROM ids GROUP BY 1,2)
             SELECT SUM(n) AS n_rows,COUNT(*) AS n_unique_unordered_pairs,
              COUNT(*) FILTER(WHERE n>1) AS repeated_pairs,
              SUM(n-1) AS excess_rows,COUNT(*) FILTER(WHERE n_years>1) AS pairs_repeated_across_years,
              MAX(n) AS max_rows_per_pair FROM pairs""").fetchdf(); r.insert(0,'sample',name); obs.append(r)
        for exposure in ['adc','adc_adjusted','abc_observed']:
            r=c.execute(f"SELECT {exposure} AS value,COUNT(*) AS n FROM validation WHERE {w} GROUP BY 1 ORDER BY 1 NULLS LAST").fetchdf(); r.insert(0,'variable',exposure);r.insert(0,'sample',name); freq.append(r)
        for exposure in ['adc','adc_adjusted']:
            r=c.execute(f"""SELECT {exposure} AS adc_value,COUNT(*) AS n,
                COUNT(newco_main) AS n_coauth_outcome,SUM(newco_main) AS n_new_coauthors,AVG(newco_main) AS coauth_rate,
                COUNT(mean_post_mncs_primary) AS n_citation_outcome,AVG(mean_post_mncs_primary) AS mean_post_mncs,
                AVG(abc_observed) AS mean_abc,AVG({TOPIC}) AS mean_topic,
                COUNT(abc_observed) AS n_abc,COUNT({TOPIC}) AS n_topic
                FROM validation WHERE {w} GROUP BY 1 ORDER BY 1 NULLS LAST""").fetchdf();r.insert(0,'exposure',exposure);r.insert(0,'sample',name);dist.append(r)
        r=c.execute(f"""WITH long_ids AS (SELECT author1_id AS actor_id FROM validation WHERE {w}
                   UNION ALL SELECT author2_id AS actor_id FROM validation WHERE {w}), degrees AS (SELECT actor_id,COUNT(*) AS n FROM long_ids GROUP BY 1)
                   SELECT COUNT(*) AS n_authors,AVG(n) AS mean_observations_per_author,QUANTILE_CONT(n,.5) AS median,
                    QUANTILE_CONT(n,.95) AS p95,QUANTILE_CONT(n,.99) AS p99,MAX(n) AS max FROM degrees""").fetchdf();
        r.insert(0,'sample',name);csv(r,D/f'actor_observation_degree_{name}.csv')
    csv(pd.concat(counts,ignore_index=True),D/'sample_counts_and_outcomes_by_origin.csv')
    csv(pd.concat(obs,ignore_index=True),A/'repeated_unordered_dyads.csv')
    csv(pd.concat(freq,ignore_index=True),D/'exact_frequency_distributions.csv')
    csv(pd.concat(dist,ignore_index=True),D/'adc_intensity_outcome_profile.csv')


def corr_matrix(c,where,variables,kind):
    # Exact listwise sample. Average ranks for ties; no random subsampling.
    cols=','.join(ident(v) for v in variables); filtered=f'SELECT {cols} FROM validation WHERE ({where}) AND {complete(variables)}'
    pairs=list(itertools.combinations_with_replacement(variables,2))
    if kind=='spearman':
        rank=','.join(f'RANK() OVER(ORDER BY {ident(v)})+(COUNT(*) OVER(PARTITION BY {ident(v)})-1)/2.0 AS {ident(v)}' for v in variables)
        query=f'WITH s AS ({filtered}), ranked AS (SELECT {rank} FROM s) '
        table='ranked'
    else:
        query=f'WITH s AS ({filtered}) '; table='s'
    expr=','.join(f'CORR(CAST({ident(x)} AS DOUBLE),CAST({ident(y)} AS DOUBLE))' for x,y in pairs)
    result=c.execute(query+f'SELECT COUNT(*),{expr} FROM {table}').fetchone()
    n=int(result[0]); rows=[]
    for (x,y),r in zip(pairs,result[1:]):
        rows.append((x,y,n,r))
        if x!=y: rows.append((y,x,n,r))
    return rows


def correlations(c):
    log('Exact Pearson and average-rank Spearman correlations')
    core=[ADC,BIB,TOPIC]; five=core+['log1p_pre_mutual_coauthor_count','ever_institution_overlap']
    definitions=[('all_3_observed','TRUE',core),('positive_3_observed','adc>0',core),('all_5_observed','TRUE',five)]
    for h in ['H1','H2']:
        w=sample_where(h)
        definitions += [(h+'_complete',w,five),(h+'_positive',f'({w}) AND adc>0',five),
                        (h+'_adjusted_common',sample_where(h,True),[ADJ]+five),
                        (h+'_adjusted_positive',f'({sample_where(h,True)}) AND adc_adjusted>0',[ADJ,BIB,TOPIC,'log1p_pre_mutual_coauthor_count','ever_institution_overlap'])]
    rows=[]; partial=[]
    for name,w,variables in definitions:
        for kind in ['pearson','spearman']:
            rr=corr_matrix(c,w,variables,kind)
            rows.extend((name,kind,*r) for r in rr)
            d={(x,y):r for x,y,n,r in rr}; n=rr[0][2]
            primary=[v for v in [ADC,BIB,TOPIC] if v in variables]
            if ADJ in variables and ADC not in variables: primary=[ADJ,BIB,TOPIC]
            triplets=[primary]
            if ADJ in variables and ADC in variables: triplets.append([ADJ,BIB,TOPIC])
            for tri in triplets:
                if len(tri)!=3: continue
                for x,y in itertools.combinations(tri,2):
                    z=next(k for k in tri if k not in (x,y)); rxy,rxz,ryz=(d.get((x,y)),d.get((x,z)),d.get((y,z)))
                    val=None
                    if all(v is not None and math.isfinite(v) for v in (rxy,rxz,ryz)):
                        den=(1-rxz**2)*(1-ryz**2)
                        if den>1e-14: val=(rxy-rxz*ryz)/math.sqrt(den)
                    partial.append([name,kind,x,y,z,n,val])
        log('Correlation completed: '+name)
    # Raw Pearson: monotone transformations change Pearson, but not rank correlations.
    for name,w in [('all_raw_3_observed','TRUE'),('positive_raw_3_observed','adc>0')]+[(h+'_raw_complete',sample_where(h)) for h in OUTCOMES]:
        rows.extend((name,'pearson_raw',*r) for r in corr_matrix(c,w,['adc','abc_observed',TOPIC],'pearson'))
    df=pd.DataFrame(rows,columns=['sample','method','variable1','variable2','n_listwise','correlation']);csv(df,C/'proximity_correlations_long.csv')
    csv(pd.DataFrame(partial,columns=['sample','method','variable1','variable2','conditioning_variable','n_listwise','partial_correlation']),C/'partial_correlations_conditioning_on_third_measure.csv')
    for (name,kind),z in df.groupby(['sample','method']):
        matrix=z.pivot(index='variable1',columns='variable2',values='correlation');matrix.to_csv(C/f'matrix_{name}_{kind}.csv')
        if name in ('H1_complete','H2_complete') and kind in ('pearson','spearman'):
            fig,ax=plt.subplots(figsize=(6.5,5.4)); mat=matrix.reindex(index=five,columns=five)
            labels=['log(1+ADC)','log(1+ABC)','Topic cosine','log(1+mutual)','Ever institution']; im=ax.imshow(mat.to_numpy(float),vmin=-1,vmax=1,cmap='RdBu_r');
            ax.set_xticks(range(5),labels,rotation=40,ha='right');ax.set_yticks(range(5),labels)
            for i in range(5):
                for j in range(5):
                    value=mat.iloc[i,j];ax.text(j,i,f'{value:.2f}',ha='center',va='center',color='white' if abs(value)>.65 else 'black',fontsize=9)
            fig.colorbar(im,ax=ax,fraction=.047,pad=.04);ax.set_title(f'{name}: {kind}, exact listwise sample');fig.tight_layout();save_fig(fig,f'{name}_{kind}_correlation')


def save_fig(fig,name):
    F.mkdir(parents=True,exist_ok=True); fig.savefig(F/(name+'.png'),dpi=250,bbox_inches='tight');fig.savefig(F/(name+'.pdf'),bbox_inches='tight');plt.close(fig)


def adc_bin(x):
    return f"CASE WHEN {x} IS NULL THEN 'NA' WHEN {x}=0 THEN '0' WHEN {x}<=5 THEN CAST(CAST({x} AS BIGINT) AS VARCHAR) WHEN {x}<=10 THEN '6-10' WHEN {x}<=20 THEN '11-20' ELSE '21+' END"
def abc_bin(x):
    return f"CASE WHEN {x} IS NULL THEN 'NA' WHEN {x}=0 THEN '0' WHEN {x}=1 THEN '1' WHEN {x}<=5 THEN '2-5' WHEN {x}<=10 THEN '6-10' WHEN {x}<=25 THEN '11-25' WHEN {x}<=50 THEN '26-50' WHEN {x}<=100 THEN '51-100' ELSE '101+' END"
def topic_bin(x):
    return f"CASE WHEN {x} IS NULL THEN 'NA' WHEN {x}=0 THEN '0' WHEN {x}<=.1 THEN '(0,.1]' WHEN {x}<=.25 THEN '(.1,.25]' WHEN {x}<=.5 THEN '(.25,.5]' WHEN {x}<=.75 THEN '(.5,.75]' ELSE '(.75,1]' END"


def distributions(c):
    log('Joint distributions, binned exact counts, and frequency/CCDF plots')
    rows=[]
    for name,w in SAMPLE.items():
        exposure='adc_adjusted' if 'adjusted' in name else 'adc'
        for label,binner,x,levels in [('ABC',abc_bin,'abc_observed',['0','1','2-5','6-10','11-25','26-50','51-100','101+','NA']),('Topic',topic_bin,TOPIC,['0','(0,.1]','(.1,.25]','(.25,.5]','(.5,.75]','(.75,1]','NA'])]:
            z=c.execute(f"""WITH b AS (SELECT {adc_bin(exposure)} AS adc_group,{binner(x)} AS other_group FROM validation WHERE {w})
              SELECT adc_group,other_group,COUNT(*) AS n FROM b GROUP BY 1,2""").fetchdf()
            z['share_within_adc_bin']=z.n/z.groupby('adc_group').n.transform('sum');z.insert(0,'sample',name);z.insert(1,'exposure',exposure);z.insert(2,'other_measure',label);rows.append(z)
            if name in ('H1_complete','H2_complete'):
                mat=z.pivot(index='adc_group',columns='other_group',values='share_within_adc_bin').reindex(index=['0','1','2','3','4','5','6-10','11-20','21+','NA'],columns=levels).fillna(0)
                mat=mat.loc[mat.sum(axis=1)>0,mat.sum(axis=0)>0];fig,ax=plt.subplots(figsize=(7.5,5.5));im=ax.imshow(mat.values,aspect='auto',cmap='Blues',vmin=0,vmax=1)
                ax.set_xticks(range(len(mat.columns)),mat.columns,rotation=35,ha='right');ax.set_yticks(range(len(mat.index)),mat.index);ax.set_ylabel('ADC');ax.set_xlabel(label);fig.colorbar(im,ax=ax,label='Share within ADC bin');ax.set_title(name);fig.tight_layout();save_fig(fig,f'{name}_ADC_{label}_joint')
    csv(pd.concat(rows,ignore_index=True),D/'joint_distribution_counts.csv')
    freq=pd.read_csv(D/'exact_frequency_distributions.csv');cc=[]
    for (sample,var),z in freq.groupby(['sample','variable']):
        z=z[z.value.notna()].sort_values('value').copy(); total=z.n.sum();z['proportion']=z.n/total;z['ccdf_ge']=z.n.iloc[::-1].cumsum().iloc[::-1]/total
        zp=z[z.value>0].copy();z['positive_only_ccdf_ge']=np.nan
        if len(zp): z.loc[zp.index,'positive_only_ccdf_ge']=zp.n.iloc[::-1].cumsum().iloc[::-1]/zp.n.sum()
        cc.append(z)
        if sample=='all_rows' and var in ('adc','abc_observed','adc_adjusted') and len(zp):
            fig,ax=plt.subplots(figsize=(6.8,4.2));ax.scatter(zp.value,zp.n,s=8);ax.set(xscale='log',yscale='log',xlabel=var+' (>0)',ylabel='Dyad observations',title='Exact positive-value frequencies');fig.tight_layout();save_fig(fig,var+'_positive_frequency')
            fig,ax=plt.subplots(figsize=(6.8,4.2));ax.step(zp.value,zp.n.iloc[::-1].cumsum().iloc[::-1]/zp.n.sum(),where='pre');ax.set(xscale='log',yscale='log',xlabel=var+' (>0)',ylabel='P(X ≥ x | X > 0)',title='Positive-value CCDF');fig.tight_layout();save_fig(fig,var+'_positive_ccdf')
    csv(pd.concat(cc,ignore_index=True),D/'ccdf_and_frequency_shares.csv')


def source_analysis(c):
    log('Dataset contribution concentration from existing third-party study output; no ADC recomputation')
    # The completed third-party file contains the exactly reconstructed original
    # study contribution as well as the adjusted observed lower-bound contribution.
    export(c,f"""SELECT study_id,COUNT(*) AS n_original_positive_dyads,SUM(original_score) AS original_adc_sum,
      COUNT(*) FILTER(WHERE score>0) AS n_adjusted_positive_dyads,SUM(score) AS adjusted_observed_lower_bound_sum,
      SUM(unknown_pairs) AS unknown_evidence_pairs FROM {src(STUDY)} WHERE original_score>0 GROUP BY 1 ORDER BY original_adc_sum DESC,study_id""",D/'dataset_contributions.csv')
    d=pd.read_csv(D/'dataset_contributions.csv'); base_total=d.original_adc_sum.sum(); adj_total=d.adjusted_observed_lower_bound_sum.sum()
    if int(base_total)!=int(c.execute(f'SELECT SUM(adc_min_cumulative_t2) FROM {src(POS)}').fetchone()[0]): raise RuntimeError('Dataset contribution sum differs from original ADC')
    if int(adj_total)!=int(c.execute(f'SELECT SUM(observed_lower_bound) FROM {src(TP)}').fetchone()[0]): raise RuntimeError('Dataset adjusted lower-bound sum differs from third-party dyads')
    summaries=[]
    for var in ['original_adc_sum','adjusted_observed_lower_bound_sum']:
        vals=d[var].sort_values(ascending=False).to_numpy(float);share=vals/vals.sum(); hhi=float(share@share)
        summaries.append(dict(measure=var,n_datasets=len(vals),n_nonzero=int((vals>0).sum()),total=float(vals.sum()),hhi=hhi,effective_number=1/hhi,**{f'top{k}_share':float(share[:k].sum()) for k in [1,5,10,20,50,100]}))
        fig,ax=plt.subplots(figsize=(6.5,4.3));ax.plot(np.arange(1,len(vals)+1),np.cumsum(share));ax.set(xscale='log',ylim=(0,1.02),xlabel='Top-ranked datasets (log scale)',ylabel='Cumulative share of ADC',title=var.replace('_',' '));fig.tight_layout();save_fig(fig,var+'_concentration')
    csv(pd.DataFrame(summaries),D/'dataset_concentration_summary.csv')
    export(c,f"""SELECT adc_min_cumulative_t2 AS adc,shared_dataset_count_cumulative_t2 AS shared_datasets,COUNT(*) AS n_dyads
       FROM {src(POS)} GROUP BY 1,2 ORDER BY 1,2""",D/'source_positive_adc_by_shared_dataset_count.csv')
    export(c,f"""SELECT COUNT(*) AS n_positive_dyads,CORR(adc_min_cumulative_t2,shared_dataset_count_cumulative_t2) AS pearson_raw,
       CORR(LN(1+adc_min_cumulative_t2),LN(1+shared_dataset_count_cumulative_t2)) AS pearson_log FROM {src(POS)}""",D/'source_positive_adc_shared_dataset_correlation.csv')
    export(c,f"""SELECT pub_year,COUNT(*) AS n_evidence_rows,COUNT(DISTINCT authorid) AS n_authors,
       COUNT(DISTINCT ref_id) AS n_icpsr_refs,COUNT(DISTINCT paperid) AS n_openalex_works,COUNT(DISTINCT study_id) AS n_datasets
       FROM {src(EVID)} GROUP BY 1 ORDER BY 1 NULLS LAST""",D/'source_evidence_year_counts.csv')
    export(c,f"""SELECT COUNT(*) AS n_evidence_rows,COUNT(DISTINCT authorid) AS n_authors,COUNT(DISTINCT ref_id) AS n_icpsr_refs,
       COUNT(DISTINCT paperid) AS n_openalex_works,COUNT(DISTINCT study_id) AS n_datasets FROM {src(EVID)}""",D/'source_evidence_total_counts.csv')
    export(c,f"""WITH degree AS (SELECT authorid,COUNT(*) AS n FROM (SELECT author1_id AS authorid FROM {src(POS)} UNION ALL SELECT author2_id FROM {src(POS)}) GROUP BY 1)
       SELECT COUNT(*) AS n_authors,AVG(n) AS mean_degree,STDDEV_SAMP(n) AS sd_degree,QUANTILE_CONT(n,.5) AS median,
       QUANTILE_CONT(n,.95) AS p95,QUANTILE_CONT(n,.99) AS p99,MAX(n) AS max_degree FROM degree""",D/'source_positive_network_degree.csv')


def matching_audit(c):
    log('Comparing actual saved zero checkpoint multisets (not merely their counts)')
    rows=[];fields='LEAST(author1_id,author2_id) AS a,GREATEST(author1_id,author2_id) AS b,index_year'
    for mode in ['baseline','strict5','thirdparty','combined']:
        zd=ROOT/f'staging/zero_checkpoints_{mode}'; actual={p.name:p for p in zd.glob('zero_*.parquet')}
        for p in sorted(ZERO.glob('zero_*.parquet')):
            yr=int(p.stem.split('_')[-1]);other=actual.get(p.name)
            if other is None: rows.append([mode,yr,'missing_checkpoint',None,None,None,None]);continue
            if not other.is_file(): rows.append([mode,yr,'missing_checkpoint',None,None,None,None]);continue
            a=f'SELECT {fields} FROM {src(p)}';b=f'SELECT {fields} FROM {src(other)}'
            r=c.execute(f"""WITH l AS ({a}),r AS ({b}), only_l AS (SELECT * FROM l EXCEPT ALL SELECT * FROM r),
                 only_r AS (SELECT * FROM r EXCEPT ALL SELECT * FROM l)
                 SELECT (SELECT COUNT(*) FROM l),(SELECT COUNT(*) FROM r),(SELECT COUNT(*) FROM only_l),(SELECT COUNT(*) FROM only_r)""").fetchone()
            rows.append([mode,yr,'identical' if r[2]==r[3]==0 else 'different',*r])
        for extra in sorted(set(actual)-{p.name for p in ZERO.glob('zero_*.parquet')}): rows.append([mode,int(Path(extra).stem.split('_')[-1]),'extra_checkpoint',None,None,None,None])
    csv(pd.DataFrame(rows,columns=['comparison_mode','index_year','status','abc_n','other_n','abc_only_observations','other_only_observations']),A/'zero_checkpoint_multiset_comparison.csv')


def selftest():
    import duckdb
    c=duckdb.connect()
    c.execute('CREATE TABLE validation AS SELECT * FROM (VALUES (1.0,1.0,.1),(1.0,2.0,.2),(2.0,2.0,.4),(3.0,4.0,.2),(NULL,5.0,.5)) AS t(x,y,z)')
    for kind in ['pearson','spearman']:
        r=corr_matrix(c,'TRUE',['x','y','z'],kind); actual={(x,y):val for x,y,n,val in r}
        d=pd.DataFrame({'x':[1,1,2,3],'y':[1,2,2,4],'z':[.1,.2,.4,.2]}); expected=d.corr(method=kind)
        for x,y in itertools.product(d.columns,repeat=2): assert np.isclose(actual[x,y],expected.loc[x,y]),(kind,x,y,actual[x,y],expected.loc[x,y])
        assert all(n==4 for x,y,n,val in r)
    c.close();log('PASS: exact SQL correlations against tied-rank reference')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--threads',type=int,default=12);p.add_argument('--mem',type=int,default=120);p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test: selftest();raise SystemExit(0)
    for x in (D,C,F,A):x.mkdir(parents=True,exist_ok=True)
    c=connect(a.threads,a.mem)
    try:
        use_cache(c)
        if stage_ready('descriptives',__file__):
            log('SKIP: validated descriptive stage already complete');raise SystemExit(0)
        (OUT/'descriptives_complete.json').unlink(missing_ok=True)
        descriptives(c);correlations(c);distributions(c);source_analysis(c);matching_audit(c)
        files=[p for folder in (D,C,A,F) for p in folder.glob('*') if p.is_file() and 'abc_exact_reproduction' not in p.name and '_nested_adc_coefficient' not in p.name]
        finish_stage('descriptives',__file__,files,scope='fixed ABC matched sample; observed adjusted lower-bound policy; source positive population separately labeled')
        log('PASS: extended descriptive and measurement audits complete')
    finally:c.close()
