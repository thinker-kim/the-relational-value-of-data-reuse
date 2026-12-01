from pathlib import Path
import os, sqlite3, json, time
ROOT=Path(os.getenv('ADC_ROOT',str(Path(__file__).resolve().parents[1]))).resolve()
def P(path): return ROOT/path
def conn_db(name):
 p=P('raw/openalex/'+name);p.parent.mkdir(parents=True,exist_ok=True)
 c=sqlite3.connect(str(p),timeout=180)
 c.execute('PRAGMA journal_mode=WAL');c.execute('PRAGMA busy_timeout=180000');return c
def q(p):return "'"+str(p).replace("'","''")+"'"
def duck(threads=8,mem=48):
 import duckdb
 tmp=P('staging/duckdb_spill');tmp.mkdir(parents=True,exist_ok=True)
 c=duckdb.connect();c.execute(f'SET threads={threads}');c.execute(f"SET memory_limit='{mem}GB'");c.execute(f'SET temp_directory={q(tmp)}');return c
def dump(obj,name):
 p=P(name);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,indent=2,ensure_ascii=False,default=str))
def log(s):print(time.strftime('%F %T'),s,flush=True)
