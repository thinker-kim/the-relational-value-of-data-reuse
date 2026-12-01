#!/usr/bin/env python3
"""Exact same-sample nested year-FE linear regressions and collinearity diagnostics.

The published v4.5 coefficient and its legacy sandwich are reproduced first.
For new inference, actor-overlap covariance subtracts the entire unordered-dyad
score cluster (not just the row diagonal), accommodating repeated dyad rows.
Both versions are exported; no existing regression output is changed.
"""
import argparse, gc, itertools, math
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from measurement_common import *

NEST=OUT/'nested_models'; COL=OUT/'collinearity'; TABLE=OUT/'tables'; FIG=OUT/'figures'


def actor_pair_index(a,b):
    n=len(a)
    codes,actors=pd.factorize(np.concatenate([np.asarray(a),np.asarray(b)]),sort=False)
    i1=codes[:n].astype(np.int64,copy=False);i2=codes[n:].astype(np.int64,copy=False);m=len(actors)
    if np.any(i1<0) or np.any(i2<0) or np.any(i1==i2):raise RuntimeError('Missing/self actor keys in regression sample')
    pair_key=np.minimum(i1,i2)*np.int64(m)+np.maximum(i1,i2)
    unique,inverse,counts=np.unique(pair_key,return_inverse=True,return_counts=True)
    inverse=inverse.ravel(); repeated=np.flatnonzero(counts>1);dup_idx=np.flatnonzero(counts[inverse]>1)
    dup_group=np.searchsorted(repeated,inverse[dup_idx]);
    result={'i1':i1,'i2':i2,'m':m,'dup_idx':dup_idx,'dup_group':dup_group,'n_repeated_pairs':len(repeated),
            'n_pairs':len(unique),'n_repeated_pair_rows':len(dup_idx),'n_excess_rows':int(n-len(unique)),'max_pair_rows':int(counts.max())}
    del codes,actors,pair_key,unique,inverse,counts,repeated;return result


def sandwich_meat(sc,info):
    """Return actor-overlap meat with repeated-dyad correction and legacy meat."""
    k=sc.shape[1];m=info['m'];i1=info['i1'];i2=info['i2']
    agg=np.empty((m,k),dtype=np.float64)
    for j in range(k):
        agg[:,j]=np.bincount(i1,weights=sc[:,j],minlength=m)+np.bincount(i2,weights=sc[:,j],minlength=m)
    actor_meat=agg.T@agg;row_meat=sc.T@sc;legacy=actor_meat-row_meat
    if not len(info['dup_idx']):return legacy,legacy.copy()
    du=sc[info['dup_idx'],:];groups=info['dup_group'];n_groups=info['n_repeated_pairs']
    pair_agg=np.empty((n_groups,k),dtype=np.float64)
    for j in range(k):pair_agg[:,j]=np.bincount(groups,weights=du[:,j],minlength=n_groups)
    # Each pair of repeated rows shares BOTH actors and is counted twice in
    # actor_meat. Subtract its entire dyad-cluster outer product once.
    corrected=legacy+du.T@du-pair_agg.T@pair_agg
    return corrected,legacy


def se_values(vcov):
    d=np.diag(vcov).copy(); bad=d<0
    se=np.full(len(d),np.nan);valid=(d>=0)&np.isfinite(d);se[valid]=np.sqrt(d[valid]);return se,int(bad.sum())


def fit(X,y,info,terms):
    n=len(y);k=len(terms);G=X.T@X;bread=np.linalg.pinv(G);beta=bread@(X.T@y)
    resid=y-X@beta;ssr=float(resid@resid);tss=float(y@y)
    if n<=k or tss<=0:raise RuntimeError('Insufficient sample or no within-year outcome variation')
    sc=X*resid[:,None];meat,legacy_meat=sandwich_meat(sc,info);fac=n/(n-k)
    vc=bread@meat@bread*fac;vc=(vc+vc.T)/2;legacy_vc=bread@legacy_meat@bread*fac
    se,bad=se_values(vc);se_legacy=np.sqrt(np.clip(np.diag(legacy_vc),0,None))
    z=np.divide(beta,se,out=np.full(k,np.nan),where=se>0);p=2*stats.norm.sf(np.abs(z))
    with np.errstate(divide='ignore',invalid='ignore'):p_legacy=2*stats.norm.sf(np.abs(beta/se_legacy))
    standard_beta=beta*np.sqrt(np.maximum(0,np.diag(G))/tss)
    rows=[]
    for j,t in enumerate(terms):
        rows.append(dict(term=t,estimate=float(beta[j]),se_dyadic=float(se[j]),p_value=float(p[j]),
                    ci_low=float(beta[j]-1.96*se[j]),ci_high=float(beta[j]+1.96*se[j]),
                    se_legacy=float(se_legacy[j]),p_legacy=float(p_legacy[j]),within_standardized_beta=float(standard_beta[j])))
    diag=dict(n=n,n_authors=info['m'],k=k,within_r2=1-ssr/tss,sse=ssr,tss=tss,rank=int(np.linalg.matrix_rank(G)),
              unique_unordered_pairs=info['n_pairs'],repeated_pairs=info['n_repeated_pairs'],repeated_pair_rows=info['n_repeated_pair_rows'],
              excess_rows=info['n_excess_rows'],max_rows_per_pair=info['max_pair_rows'],
              negative_variance_diagonals=bad,min_covariance_eigenvalue=float(np.linalg.eigvalsh(vc).min()))
    del sc,resid,G,bread,vc,legacy_vc,meat,legacy_meat;gc.collect();return rows,diag


def vif_from_gram(G,terms):
    d=np.diag(G);valid=np.isfinite(d)&(d>0);ix=np.flatnonzero(valid);rows=[]
    if len(ix):
        S=G[np.ix_(ix,ix)]/np.sqrt(d[ix,None]*d[None,ix]);S=(S+S.T)/2
        eig=np.linalg.eigvalsh(S);tol=max(1e-12,float(eig.max())*1e-12)
        cond=float(np.sqrt(eig.max()/eig.min())) if eig.min()>tol else np.inf
        rank=int((eig>tol).sum())
    else:S=np.empty((0,0));eig=np.array([]);cond=np.nan;rank=0
    mapping={j:k for k,j in enumerate(ix)}
    for j,t in enumerate(terms):
        if j not in mapping:rows.append(dict(term=t,vif=np.nan,auxiliary_r2=np.nan,status='constant_within_year'));continue
        m=mapping[j];other=[u for u in range(len(ix)) if u!=m]
        if other:
            r=S[m,other];R=S[np.ix_(other,other)];r2=float(r@np.linalg.pinv(R)@r)
        else:r2=0.
        if r2>=1-1e-12:vif=np.inf;status='exact_or_near_collinear'
        elif r2< -1e-8: vif=np.nan;status='numerical_failure'
        else:r2=max(0.,r2);vif=1/(1-r2);status='ok'
        rows.append(dict(term=t,vif=vif,auxiliary_r2=r2,status=status))
    return rows,dict(n_terms=len(terms),n_nonconstant=int(valid.sum()),rank=rank,standardized_within_condition_number=cond,
                     min_eigenvalue=float(eig.min()) if len(eig) else np.nan,max_eigenvalue=float(eig.max()) if len(eig) else np.nan)


def model_specs(exposure):
    # Same order as actual v4.5 full model; all reduced models keep the same
    # covariate-complete rows, even when a covariate is omitted from the model.
    a=ADC if exposure=='original' else ADJ
    anyvar='coupling_any' if exposure=='original' else 'adjusted_coupling_any'
    intensity='positive_log_adc' if exposure=='original' else 'positive_log_adc_adjusted'
    specs={}
    for m,adc,topic,abc in [('M1',0,0,0),('M2',0,1,0),('M3',0,0,1),('M4',0,1,1),('M5',1,0,0),('M6',1,1,0),('M7',1,0,1),('M8',1,1,1)]:
        specs[m]=([a] if adc else [])+[x for x in CONTROLS if (x!=TOPIC or topic) and (x!=BIB or abc)]
    specs['M9_twopart']=[anyvar,intensity]+CONTROLS
    return specs


def load_sample(c,h,scope):
    y,_=OUTCOMES[h]; adjusted=scope!='abc_exact';where=sample_where(h,adjusted)
    if scope=='common_full_calendar':where+=' AND index_year+7<=2025'
    exposures=['original'] if not adjusted else ['original','adjusted']
    terms=list(dict.fromkeys([ADC]+CONTROLS+['coupling_any','positive_log_adc']+([ADJ,'adjusted_coupling_any','positive_log_adc_adjusted'] if adjusted else [])))
    allv=[y]+terms
    expr=','.join(f'{ident(x)}-AVG({ident(x)}) OVER(PARTITION BY index_year) AS {ident("z_"+x)}' for x in allv)
    derived="CASE WHEN adc>0 THEN LN(adc) ELSE 0.0 END AS positive_log_adc, CASE WHEN adc_adjusted>0 THEN LN(adc_adjusted) ELSE 0.0 END AS positive_log_adc_adjusted"
    query=f"WITH s AS (SELECT *,{derived} FROM validation WHERE {where}) SELECT author1_id,author2_id,{expr} FROM s"
    expected=int(c.execute(f'SELECT COUNT(*) FROM validation WHERE {where}').fetchone()[0])
    if not expected:raise RuntimeError(f'Empty sample {h} {scope}')
    log(f'Load within-year sample {h} {scope}: {expected:,} rows')
    d=c.execute(query).fetchdf()
    if len(d)!=expected:raise RuntimeError('Within-year sample lost rows')
    info=actor_pair_index(d.author1_id.astype(str).to_numpy(),d.author2_id.astype(str).to_numpy())
    Y=d['z_'+y].to_numpy(dtype=np.float64,copy=True);X=d[['z_'+v for v in terms]].to_numpy(dtype=np.float64,copy=True)
    del d;gc.collect()
    if not np.isfinite(Y).all() or not np.isfinite(X).all():raise RuntimeError('Nonfinite centered regression data')
    return Y,X,terms,info,exposures


def reproduce(h,rows,diag):
    # Validate the exact ABC sample and every coefficient, not just the focal ADC.
    old=pd.read_csv(ABC/'07_main_coefficients.csv');old=old[old.model==h+'_CONTINUOUS'].set_index('term')
    oldd=pd.read_csv(ABC/'08_main_model_diagnostics.csv').set_index('model').loc[h+'_CONTINUOUS']
    new=pd.DataFrame(rows).set_index('term')
    if set(old.index)!=set(new.index):raise RuntimeError('Published ABC coefficient terms differ')
    old=old.reindex(new.index)
    result=pd.DataFrame({'term':new.index,'old_estimate':old.estimate.values,'reconstructed_estimate':new.estimate.values,
                         'old_se':old.se_dyadic.values,'reconstructed_legacy_se':new.se_legacy.values,'new_repeat_corrected_se':new.se_dyadic.values})
    result['estimate_match']=np.isclose(result.old_estimate,result.reconstructed_estimate,rtol=5e-5,atol=1e-9)
    result['legacy_se_match']=np.isclose(result.old_se,result.reconstructed_legacy_se,rtol=5e-5,atol=1e-9)
    result['old_n']=int(oldd.n);result['new_n']=diag['n'];result['old_n_authors']=int(oldd.n_authors);result['new_n_authors']=diag['n_authors']
    result['old_within_r2']=float(oldd.within_r2);result['new_within_r2']=diag['within_r2']
    csv(result,OUT/'audits'/f'{h}_abc_exact_reproduction.csv')
    if (diag['n']!=int(oldd.n) or diag['n_authors']!=int(oldd.n_authors) or not np.isclose(diag['within_r2'],oldd.within_r2,rtol=5e-5,atol=1e-9)
        or not result.estimate_match.all() or not result.legacy_se_match.all()):
        raise RuntimeError(f'{h}: original ABC model not reproduced; inspect reproduction CSV before interpretation')
    log(f'PASS: {h} reproduces original ABC N, author count, all coefficients, legacy SEs, within-R2')


def run_sample(c,h,scope):
    Y,X,terms,info,exposures=load_sample(c,h,scope); lookup={v:i for i,v in enumerate(terms)}
    all_rows=[];all_diag=[];vif_rows=[];condition_rows=[];fits={}
    for exposure in exposures:
        specs=model_specs(exposure)
        # Reproduce M8 before other models in exact ABC sample.
        order=['M8']+[x for x in specs if x!='M8']
        if scope=='common_full_calendar':order=['M8','M4','M9_twopart']
        for m in order:
            xt=specs[m];key=tuple(xt)
            if key not in fits:
                log(f'Fit {h} {scope} {exposure} {m}');sub=X[:,[lookup[t] for t in xt]]
                fits[key]=fit(sub,Y,info,xt);del sub;gc.collect()
            rr,dd=fits[key]
            if scope=='abc_exact' and m=='M8':reproduce(h,rr,dd)
            label={'hypothesis':h,'sample':scope,'exposure':exposure,'model':m,'outcome':OUTCOMES[h][0]}
            all_rows.extend({**label,**r} for r in rr);all_diag.append({**label,**dd})
        if scope!='common_full_calendar':
            for group,vs in [('full_model',specs['M8']),('three_proximity_measures',[ADC if exposure=='original' else ADJ,BIB,TOPIC]),('two_part_model',specs['M9_twopart'])]:
                sub=X[:,[lookup[t] for t in vs]];G=sub.T@sub;del sub;gc.collect()
                vr,cr=vif_from_gram(G,vs);lab={'hypothesis':h,'sample':scope,'exposure':exposure,'variable_set':group,'n':len(Y)}
                vif_rows.extend({**lab,**r} for r in vr);condition_rows.append({**lab,**cr})
    del X,Y,info;gc.collect()
    return pd.DataFrame(all_rows),pd.DataFrame(all_diag),pd.DataFrame(vif_rows),pd.DataFrame(condition_rows)


def delta_tables(coef,diag):
    rows=[];changes=[]
    for (h,s,e),d in diag.groupby(['hypothesis','sample','exposure']):
        d=d.set_index('model');a=ADC if e=='original' else ADJ
        b=coef[(coef.hypothesis==h)&(coef['sample']==s)&(coef.exposure==e)&(coef.term==a)].set_index('model')
        for reduced,full,label in [('M1','M5','ADC | basic controls'),('M2','M6','ADC | topic'),('M3','M7','ADC | ABC'),('M4','M8','ADC | topic + ABC'),('M5','M6','Topic | ADC'),('M5','M7','ABC | ADC'),('M6','M8','ABC | ADC + topic'),('M7','M8','Topic | ADC + ABC'),('M4','M9_twopart','ADC presence + intensity | topic + ABC')]:
            if not {reduced,full}<=set(d.index):continue
            r,f=d.loc[reduced],d.loc[full]
            if r.n!=f.n or not np.isclose(r.tss,f.tss):raise RuntimeError('Nested models do not use identical sample/TSS')
            delta=f.within_r2-r.within_r2;part=(r.sse-f.sse)/r.sse if r.sse>0 else np.nan
            if delta < -1e-8:raise RuntimeError(f'Nested model R2 decreased: {h} {s} {e} {reduced} {full}')
            rows.append(dict(hypothesis=h,sample=s,exposure=e,comparison=label,reduced=reduced,full=full,n=int(r.n),within_r2_reduced=r.within_r2,within_r2_full=f.within_r2,delta_within_r2=delta,partial_r2=part))
        for m in ['M5','M6','M7','M8']:
            if m not in b.index:continue
            ref=b.loc['M5'].estimate if 'M5' in b.index else np.nan
            changes.append(dict(hypothesis=h,sample=s,exposure=e,model=m,n=int(d.loc[m].n),adc_estimate=b.loc[m].estimate,
                se_dyadic=b.loc[m].se_dyadic,ci_low=b.loc[m].ci_low,ci_high=b.loc[m].ci_high,p_value=b.loc[m].p_value,
                relative_change_vs_M5=(b.loc[m].estimate-ref)/ref if ref!=0 else np.nan))
    csv(pd.DataFrame(rows),NEST/'incremental_within_r2_and_partial_r2.csv');csv(pd.DataFrame(changes),NEST/'adc_coefficient_changes_same_sample.csv')
    common=coef[(coef['sample']=='common_adjusted')&(coef.model=='M8')&(((coef.exposure=='original')&(coef.term==ADC))|((coef.exposure=='adjusted')&(coef.term==ADJ)))].copy()
    csv(common,NEST/'original_vs_adjusted_m8_identical_rows.csv')


def latex_table(df,path):
    def esc(x):return str(x).replace('\\','\\textbackslash{}').replace('_','\\_').replace('%','\\%').replace('&','\\&').replace('#','\\#')
    def fmt(x):
        if pd.isna(x):return '--'
        if isinstance(x,(float,np.floating)):return f'{x:.6g}'
        return esc(x)
    out=['\\begin{tabular}{'+'l'*len(df.columns)+'}','\\hline',' & '.join(esc(x) for x in df.columns)+r' \\','\\hline']
    out+=[' & '.join(fmt(x) for x in row)+r' \\' for row in df.itertuples(index=False,name=None)]
    out+=['\\hline','\\end{tabular}'];path.write_text('\n'.join(out)+'\n')


def tables_figures(coef,diag):
    terms=[ADC,ADJ,BIB,TOPIC,'coupling_any','adjusted_coupling_any','positive_log_adc','positive_log_adc_adjusted']
    focus=coef[coef.term.isin(terms)].copy();csv(focus,TABLE/'nested_model_key_coefficients.csv')
    selected=focus[(focus['sample']=='abc_exact') & focus.model.isin(['M5','M6','M7','M8']) & focus.term.isin([ADC,BIB,TOPIC])]
    table=selected[['hypothesis','model','term','estimate','se_dyadic','p_value']].copy();latex_table(table,TABLE/'nested_original_adc_key_coefficients.tex')
    csv(diag,TABLE/'nested_model_sample_and_fit.csv')
    for h in OUTCOMES:
        z=focus[(focus.hypothesis==h)&(focus['sample']=='abc_exact')&(focus.term==ADC)&focus.model.isin(['M5','M6','M7','M8'])].sort_values('model')
        fig,ax=plt.subplots(figsize=(7,4));ys=np.arange(len(z));valid=np.isfinite(z.ci_low)&np.isfinite(z.ci_high)
        ax.errorbar(z.estimate[valid],ys[valid],xerr=[(z.estimate-z.ci_low)[valid],(z.ci_high-z.estimate)[valid]],fmt='o',capsize=4)
        if (~valid).any():ax.scatter(z.estimate[~valid],ys[~valid],marker='x',label='Undefined CI')
        ax.set_yticks(ys,['Basic controls + ADC','+ Topic','+ ABC','+ Topic and ABC']);ax.invert_yaxis();ax.axvline(0,color='gray',linestyle='--');ax.set_xlabel('ADC coefficient (95% actor-overlap robust CI)');ax.set_title(h+' — identical complete-case sample');fig.tight_layout()
        fig.savefig(FIG/f'{h}_nested_adc_coefficient.png',dpi=250);fig.savefig(FIG/f'{h}_nested_adc_coefficient.pdf');plt.close(fig)


def selftest():
    # Direct brute force score covariance with repeated and reversed dyads.
    a=np.array(['a','b','a','c','d','e']);b=np.array(['b','a','c','d','e','f']);sc=np.array([[1.,2.],[3.,-2.],[-1.,4.],[2.,1.],[-4.,1.],[.5,2.]])
    info=actor_pair_index(a,b);corrected,legacy=sandwich_meat(sc,info);expected=np.zeros((2,2))
    for i,j in itertools.product(range(len(a)),repeat=2):
        if {a[i],b[i]} & {a[j],b[j]}:expected+=np.outer(sc[i],sc[j])
    np.testing.assert_allclose(corrected,expected);assert info['n_repeated_pairs']==1 and not np.allclose(legacy,corrected)
    rng=np.random.default_rng(2026);X=rng.normal(size=(100,3));X-=X.mean(axis=0);y=X@np.array([1.,-2.,.5])+rng.normal(size=100);y-=y.mean()
    actors=np.array([f'a{i}' for i in range(200)]);inf=actor_pair_index(actors[:100],actors[100:]);rows,diag=fit(X,y,inf,['a','b','c']);np.testing.assert_allclose([r['estimate'] for r in rows],np.linalg.lstsq(X,y,rcond=None)[0]);np.testing.assert_allclose([r['se_dyadic'] for r in rows],[r['se_legacy'] for r in rows]);
    v,cr=vif_from_gram(X.T@X,['a','b','c']);np.testing.assert_allclose([r['vif'] for r in v],np.diag(np.linalg.inv(np.corrcoef(X.T))),rtol=1e-10)
    log('PASS: OLS, VIF, repeated/reversed dyad sandwich, no-duplicate legacy equivalence')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--threads',type=int,default=16);p.add_argument('--mem',type=int,default=120);p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test:selftest();raise SystemExit(0)
    for x in [NEST,COL,TABLE,FIG]:x.mkdir(parents=True,exist_ok=True)
    c=connect(a.threads,a.mem);cs=[];ds=[];vs=[];conds=[]
    try:
        use_cache(c)
        if stage_ready('nested_models',__file__):
            log('SKIP: validated nested-model stage already complete');raise SystemExit(0)
        (OUT/'nested_models_complete.json').unlink(missing_ok=True)
        for scope in ['abc_exact','common_adjusted','common_full_calendar']:
            for h in OUTCOMES:
                co,di,vi,cn=run_sample(c,h,scope);cs.append(co);ds.append(di);vs.append(vi);conds.append(cn)
                csv(co,NEST/f'{h}_{scope}_coefficients.csv');csv(di,NEST/f'{h}_{scope}_diagnostics.csv')
        coef=pd.concat(cs,ignore_index=True);diag=pd.concat(ds,ignore_index=True)
        csv(coef,NEST/'all_nested_coefficients.csv');csv(diag,NEST/'all_nested_diagnostics.csv');csv(pd.concat(vs,ignore_index=True),COL/'within_year_vif.csv');csv(pd.concat(conds,ignore_index=True),COL/'condition_numbers.csv')
        delta_tables(coef,diag);tables_figures(coef,diag)
        files=[p for folder in (NEST,COL,TABLE) for p in folder.glob('*') if p.is_file()]+list((OUT/'audits').glob('*_abc_exact_reproduction.csv'))+list(FIG.glob('*_nested_adc_coefficient.*'))
        finish_stage('nested_models',__file__,files,inference='corrected unordered-dyad actor-overlap sandwich; legacy SE retained for comparison; normal p and 1.96 CI; n/(n-k) convention retained',sample='exact ABC matching and fixed common sample for adjusted sensitivity; full calendar window sensitivity T<=2018')
        log('PASS: all same-sample models, VIF, incremental R2, and publication tables complete')
    finally:c.close()
