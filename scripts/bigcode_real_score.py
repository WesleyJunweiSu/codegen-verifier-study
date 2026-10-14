"""Validate sealed development transport; execute programs only inside Docker."""
import argparse,json,os,signal,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if (ROOT/'src').exists():sys.path.insert(0,str(ROOT/'src'))
from bigcode_transport import unpack,digest


def load_batch(folder,index):
    if index not in range(4):raise ValueError('invalid_batch')
    folder=Path(folder)
    enrollment=json.loads((folder/'enrollment.json').read_text())
    manifest=json.loads((folder/'manifest.json').read_text())
    if manifest['logical_task_count']!=48 or manifest['final_rows_returned']!=0 or digest(enrollment)!=manifest['enrollment_sha256']:
        raise ValueError('invalid_manifest')
    payload=json.loads((folder/('batch-%d.json'%index)).read_text())
    if payload['batch']['batch_index']!=index:raise ValueError('batch_index_changed')
    return unpack(payload,manifest['payload_sha256'][str(index)]['canonical'],enrollment)


def validate(root):
    from verifier_study.bigcode_scoring import verify_generation,batches,sha
    root=Path(root).resolve();run=root/'runs/bigcode-budget-development-20261010'
    release=json.loads((root/'configs/bigcode-scoring-release.json').read_text())
    if release['status']!='development_projection_ready':raise ValueError('release_closed')
    for name,h in release['source_sha256'].items():
        if sha(root/name)!=h:raise ValueError('source_changed:'+name)
    summary=root/release['integration_summary']
    if sha(summary)!=release['integration_summary_sha256'] or json.loads(summary.read_text())['passed'] is not True:
        raise ValueError('integration_not_verified')
    verified=verify_generation(root,run);folder=run/'score-inputs'
    enrollment=json.loads((folder/'enrollment.json').read_text())
    if enrollment!={'scope':'visible_selected_answers_only','generation_bindings':verified['bindings'],'batches':batches(verified)}:
        raise ValueError('enrollment_changed')
    manifest=json.loads((folder/'manifest.json').read_text())
    source=json.loads((root/'configs/bigcode-public-enrollment.json').read_text())
    if manifest['source_sha256']!=source['source_sha256']:raise ValueError('dataset_identity_changed')
    for index in range(4):
        if sha(folder/('batch-%d.json'%index))!=manifest['payload_sha256'][str(index)]['file']:raise ValueError('payload_file_changed')
        load_batch(folder,index)
    return manifest


def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['validate','run'])
    p.add_argument('--root',type=Path,default=ROOT);p.add_argument('--inputs',type=Path)
    p.add_argument('--batch',type=int);p.add_argument('--output',type=Path)
    args=p.parse_args()
    if args.mode=='validate':
        if os.environ.get('GITHUB_ACTIONS')=='true':
            if os.environ.get('GITHUB_RUN_ATTEMPT')!='1' or os.environ.get('GITHUB_RUN_NUMBER')!='1':
                raise ValueError('no_scoring_retries_or_second_dispatch')
            intent=json.loads((args.root/'runs/bigcode-budget-development-20261010/scoring-dispatch-intent.json').read_text())
            if intent['workflow']!='bigcode-development-score.yml' or intent['max_dispatches']!=1 or intent['batches']!=[0,1,2,3]:
                raise ValueError('invalid_dispatch_intent')
        validate(args.root);print('Source, selection seal and four development payloads verified');return
    from bigcode_synthetic_preflight import require_container
    isolation=require_container() # Refuse host execution before reading payloads.
    from bigcode_score_batch import score_batch,durable
    batch,hidden=load_batch(args.inputs,args.batch)
    args.output.mkdir(parents=True,exist_ok=True)
    durable(args.output/'runtime.json',{'batch_index':args.batch,'isolation':isolation,'max_attempts':1,'driver_seconds':2400})
    for name in ('pip-freeze.txt','pin-audit.json'):(args.output/name).write_bytes((Path('/app')/name).read_bytes())
    # Hard batch ceiling; partial durable records survive, unfinished outcomes stay unknown.
    signal.alarm(2400)
    rows,summary=score_batch(batch,hidden,args.output/'scores')
    signal.alarm(0)
    print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
