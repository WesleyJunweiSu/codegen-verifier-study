"""Saved-only asset audit. No subprocess probes, network or benchmark reads."""
import hashlib,json,subprocess
from datetime import datetime,timezone
from pathlib import Path
R=Path(__file__).resolve().parent
ROOT=R.parent.parent
L=R/'linux'
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
checks=[]
def check(name,value):
    checks.append({'check':name,'passed':bool(value)})
    if not value: raise AssertionError(name)
p=read(R/'protocol.json'); cfg=read(ROOT/'configs/bigcode-assets.json'); m=read(L/'manifest.json'); s=read(L/'summary.json'); rows=read(L/'case-results.json')
source='722b5c502982dc206de7d752a96cc1051b489689'
for path,expected in p['source_sha256'].items():
    check('local-source:'+path,sha(ROOT/path)==expected)
    b=subprocess.run(['git','-c',f'safe.directory={ROOT.as_posix()}','show',f'{source}:{path}'],cwd=ROOT,capture_output=True,check=True).stdout
    check('frozen-git-source:'+path,hashlib.sha256(b).hexdigest()==expected)
for key,path in [('driver_sha256','scripts/bigcode_asset_preflight.py'),('helper_sha256','scripts/bigcode_library_preflight.py'),('assets_sha256','configs/bigcode-assets.json')]: check(key,m[key]==p['source_sha256'][path])
check('case-order',m['cases']==p['cases']==[r['case_id'] for r in rows])
check('six-pass',len(rows)==s['case_count']==6 and s['status_counts']=={'pass':6} and s['all_synthetic_checks_passed'])
for r in rows:
    check('outcome:'+r['case_id'],r['status']=='pass' and r['started'] and r['exit_code']==0 and not r['timed_out'] and r['after_cleanup']==[] and r['timeout_seconds']==20 and 0<r['wall_seconds']<20)
    for kind in ['stdout','stderr']:
        info=r[kind+'_log']; path=L/info['file']
        check('log:'+info['file'],path.stat().st_size==info['bytes'] and sha(path)==info['sha256'] and path.read_text()==r[kind])
for f in m['environment']:
    path=L/'environment'/f['file']; check('environment:'+f['file'],path.stat().st_size==f['bytes'] and sha(path)==f['sha256'])
o={r['case_id']:json.loads(r['stdout']) for r in rows}
check('198-stopwords',o['stopwords_read']=={'english_count':198,'contains_the':True})
check('native-negative-control',o['native_download_offline']['download_return'] is False and o['native_download_offline']['contains_the'])
check('original-api-local-success',o['local_index_download']['download_return'] is True and o['local_index_download']['original_method_retained'] and o['local_index_download']['url']=='file:///opt/nltk_data/index.xml')
check('unknown-rejected',o['unknown_corpus_rejected']=={'unknown_download_return':False,'raise_on_error_rejected':True})
ocr=o['ocr_fixed_text']; languages=o['tesseract_version_languages']
check('fixed-ocr',ocr['raw_ocr']=='TEST 123\n' and ocr['normalized_ocr']=='TEST 123' and sha(L/'synthetic-ocr.png')==ocr['png_sha256'])
check('languages',languages['languages']==['eng','osd','rus'] and not languages['russian_ocr_executed'] and not languages['osd_recognition_executed'])
E=L/'environment'/'asset-metadata'
for f in read(E/'ocr-asset-files.json'):
    name=Path(f['file']).name
    expected=ocr['font_sha256'] if name=='DejaVuSans.ttf' else languages['traineddata_sha256'][name.split('.')[0]]
    check('ocr-file:'+name,f['sha256']==expected)
before=read(E/'pip-before.json'); after=read(E/'pip-after.json')
check('82-pip-unchanged',len(before['installed'])==82 and before['installed']==after['installed']==read(L/'environment'/'pin-audit.json')['installed'] and after['unchanged'])
check('parent-files-unchanged',before['parent_files']==after['parent_files'])
for f in after['parent_files']:
    name=Path(f['file']).name
    target=ROOT/'docker'/'bigcode-libraries'/name if name in ['requirements.txt','constraints.txt'] else L/'environment'/name
    check('parent-file:'+name,sha(target)==f['sha256'] and target.stat().st_size==f['bytes'])
idx=read(E/'debian-indexes.json'); d=cfg['debian']
check('snapshot',idx['snapshot']==d['snapshot']=='20250901T000000Z')
for key in ['inrelease','packages_xz']:
    check('archive:'+key,all(idx[key][k]==d[key][k] for k in ['url','bytes','sha256']))
check('expanded-index',idx['expanded_bytes']==d['packages_xz']['expanded_bytes'] and idx['expanded_sha256']==d['packages_xz']['expanded_sha256'])
fixed=d['roots']+d['verified_dependency_records']; check('fixed-root-records',idx['fixed_records']==fixed)
debs=read(E/'downloaded-debs.json'); check('debs-count-cost',debs['count']==len(debs['packages'])==57 and sum(r['bytes'] for r in debs['packages'])==debs['bytes']==31628256)
byname={r['name']:r for r in debs['packages']}
for f in fixed: check('pinned-deb:'+f['name'],all(byname[f['name']][k]==v for k,v in f.items()))
def dpkg(name):
    return {parts[0]:parts[1:] for line in (E/name).read_text().splitlines() if (parts:=line.split('\t'))}
b=dpkg('dpkg-before.stdout.log'); a=dpkg('dpkg-after.stdout.log')
check('base-packages-unchanged',all(a.get(k)==v for k,v in b.items()))
check('gcc-compatible',a['gcc-12-base:amd64'][0]==a['libgomp1:amd64'][0]=='12.2.0-14+deb12u1')
for r in debs['packages']:
    key=r['name'] if r['name'] in a else r['name']+':'+r['architecture']
    check('installed-deb:'+r['name'],a.get(key,[None])[0]==r['version'])
for stage in ['apt-update','apt-download','apt-install']:
    check(stage+'-success',read(E/(stage+'.json'))['returncode']==0)
n=read(E/'nltk-assets.json'); nc=cfg['nltk']
check('nltk-source',all(n['source'][k]==nc[k] for k in ['url','bytes','sha256']) and n['revision']==nc['revision'] and n['md5_for_nltk_index']==nc['md5'])
check('nltk-expanded',sum(f['bytes'] for f in n['files'])==n['expanded_bytes']==nc['unzipped_bytes']==89446 and len(n['files'])==34)
check('nltk-English',next(f for f in n['files'] if f['relative_path']=='stopwords/english')['sha256']=='f6d005956f407dbc6ea32e5ff0c7e8e6f71488d3239b9023efdc7fc139d6375b')
c=read(L/'container-inspect.json')[0]; im=read(L/'image-inspect.json')[0]; h=c['HostConfig']
check('image-identity',c['Image']==im['Id'])
for key,expected in {'NetworkMode':'none','ReadonlyRootfs':True,'CapDrop':['ALL'],'Privileged':False,'Init':True,'Memory':3221225472,'MemorySwap':3221225472,'NanoCpus':2000000000,'PidsLimit':128,'Tmpfs':{'/tmp':'rw,nosuid,nodev,size=512m'}}.items(): check('container:'+key,h[key]==expected)
check('nonroot',c['Config']['User']=='65534:65534' and m['isolation']['uid']==65534)
check('no-new-privileges','no-new-privileges' in h['SecurityOpt'] and m['isolation']['no_new_privileges']=='1' and m['isolation']['cap_effective']==0)
check('only-output-bind',len(h['Binds'])==1 and h['Binds'][0].endswith(':/output:rw'))
check('container-clean-exit',c['State']['ExitCode']==0 and not c['State']['OOMKilled'] and not c['State']['Running'])
check('workflow-identity',read(L/'job-metadata.json')['GITHUB_SHA']==source==read(L/'workflow.json')['source_commit'] and read(L/'job-metadata.json')['GITHUB_RUN_ID']=='37936827034')
check('no-benchmark-claims',not s['benchmark_ready'] and not s['all_tasks_ready'] and not s['model_accuracy_measured'])
check('zero-model-cost',all(s[k]==0 for k in ['model_calls','output_tokens','gpu_seconds','paid_api_calls','benchmark_tasks_executed']))
check('duration-sum',abs(sum(r['wall_seconds'] for r in rows)-s['summed_case_wall_seconds'])<1e-8 and s['wall_seconds']>=s['summed_case_wall_seconds'])
# Original confirmation loader checks hashes only, never task labels.
import sys
sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
from confirmation import load_config
load_config(); check('original-confirmation-hashes',True)
result={'checked_at_utc':datetime.now(timezone.utc).isoformat(),'check_count':len(checks),'all_passed':True,'checks':checks,'limits':['Saved-only consistency audit; archived deb/corpus/index payload bytes are not bundled and are not downloaded/rehashed here. Runtime builder logs/metadata plus frozen code provide their acquisition checks.','No benchmark execution, hidden-label access, independence or task-readiness claim.']}
(R/'audit.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'check_count':len(checks),'all_passed':True}))
