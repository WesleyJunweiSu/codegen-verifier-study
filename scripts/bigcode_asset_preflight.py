'''Six isolated synthetic asset checks; no benchmark tasks or candidate changes.'''
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
try:
    import library_preflight as common  # Docker COPY name.
except ModuleNotFoundError as error:
    if error.name != 'library_preflight':
        raise
    import bigcode_library_preflight as common  # Repository module name.

TOTAL_SECONDS = 120
CASE_SECONDS = 20
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
TESSDATA = '/usr/share/tesseract-ocr/5/tessdata'
SCOPE = 'Synthetic asset/API readiness only; no model score and no claim that 48 benchmark tasks are ready.'
LOCAL_CONFIG = r'''import nltk
from nltk.downloader import Downloader
original_download = nltk.download
d = nltk.download.__self__
assert isinstance(d, Downloader)
Downloader.DEFAULT_URL = 'file:///opt/nltk_data/index.xml'
d.url = Downloader.DEFAULT_URL
d.download_dir = '/opt/nltk_data'
assert nltk.download is original_download
'''
CASES = {
 'stopwords_read': r'''import nltk
words = nltk.corpus.stopwords.words('english')
assert 'the' in words
print(json.dumps({'english_count': len(words), 'contains_the': True}))
''',
 'native_download_offline': r'''import socket
import nltk
socket.setdefaulttimeout(5)
assert nltk.download.__self__.url.startswith('https://')
result = nltk.download('stopwords')
words = nltk.corpus.stopwords.words('english')
print(json.dumps({'download_return': result, 'contains_the': 'the' in words, 'expected_native_network_failure': True}))
assert result is False and 'the' in words
''',
 'local_index_download': LOCAL_CONFIG + r'''result = nltk.download('stopwords')
words = nltk.corpus.stopwords.words('english')
print(json.dumps({'download_return': result, 'contains_the': 'the' in words, 'url': d.url, 'download_dir': d.download_dir, 'original_method_retained': nltk.download is original_download}))
assert result is True and 'the' in words
''',
 'unknown_corpus_rejected': LOCAL_CONFIG + r'''unknown = 'codegen_verifier_nonexistent_corpus_20261009'
result = nltk.download(unknown)
raised = False
try:
    nltk.download(unknown, raise_on_error=True)
except ValueError:
    raised = True
print(json.dumps({'unknown_download_return': result, 'raise_on_error_rejected': raised}))
assert result is False and raised
''',
 'tesseract_version_languages': r'''import hashlib
import subprocess
from pathlib import Path
data = Path('/usr/share/tesseract-ocr/5/tessdata')
version = subprocess.run(['tesseract', '--version'], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10, check=True).stdout
listing = subprocess.run(['tesseract', '--list-langs', '--tessdata-dir', str(data)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10, check=True).stdout
languages = sorted(line.strip() for line in listing.splitlines()[1:] if line.strip())
assets = {name: hashlib.sha256((data / (name + '.traineddata')).read_bytes()).hexdigest() for name in ('eng', 'osd', 'rus')}
print(json.dumps({'version': version, 'languages': languages, 'traineddata_sha256': assets, 'osd_recognition_executed': False, 'russian_ocr_executed': False}))
assert version.splitlines()[0].split()[:2] == ['tesseract', '5.3.0']
assert 'eng' in languages and 'osd' in languages and 'rus' in languages
''',
 'ocr_fixed_text': r'''import hashlib
from pathlib import Path
import PIL
from PIL import Image, ImageDraw, ImageFont, features
import pytesseract
font_path = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
image = Image.new('RGB', (640, 160), 'white')
ImageDraw.Draw(image).text((32, 40), 'TEST 123', fill='black', font=ImageFont.truetype(str(font_path), 64))
image.save('synthetic-ocr.png', dpi=(300, 300))
config = '--oem 1 --psm 7 --dpi 300 --tessdata-dir /usr/share/tesseract-ocr/5/tessdata'
raw = pytesseract.image_to_string('synthetic-ocr.png', lang='eng', config=config, timeout=15)
normalized = ' '.join(raw.split())
print(json.dumps({'raw_ocr': raw, 'raw_ocr_repr': repr(raw), 'normalized_ocr': normalized, 'expected': 'TEST 123', 'config': config, 'pillow_version': PIL.__version__, 'freetype_version': features.version_module('freetype2'), 'font_sha256': hashlib.sha256(font_path.read_bytes()).hexdigest(), 'png_sha256': hashlib.sha256(Path('synthetic-ocr.png').read_bytes()).hexdigest()}))
assert normalized == 'TEST 123'
''',
}


def case_source(case_id):
    if case_id not in CASES:
        raise ValueError('unknown_asset_case')
    return 'import json\n' + CASES[case_id]


def run_case(case_id, output, deadline):
    common.require_container()
    source = case_source(case_id)
    row = {'case_id': case_id, 'status': 'not_run_budget', 'started': False, 'exit_code': None,
           'wall_seconds': 0., 'stdout': '', 'stderr': '', 'before_cleanup': [], 'after_cleanup': []}
    if deadline - time.monotonic() <= 2:
        return row
    start = time.monotonic()
    timeout = min(CASE_SECONDS, deadline - start - 2)
    row.update(status='driver_error', timeout_seconds=timeout)
    with tempfile.TemporaryDirectory(prefix='bigcode-asset-') as tmp:
        work = Path(tmp)
        for name in ('home', 'cache', 'tmp'):
            (work / name).mkdir()
        env = dict(os.environ, HOME=str(work / 'home'), TMPDIR=str(work / 'tmp'),
                   TMP=str(work / 'tmp'), TEMP=str(work / 'tmp'), XDG_CACHE_HOME=str(work / 'cache'),
                   NLTK_DATA='/opt/nltk_data', TESSDATA_PREFIX=TESSDATA, CUDA_VISIBLE_DEVICES='-1')
        proc, timed_out = None, False
        try:
            with (work / 'stdout.log').open('wb') as stdout, (work / 'stderr.log').open('wb') as stderr:
                proc = subprocess.Popen([sys.executable, '-I', '-c', source], cwd=work, env=env,
                    stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, start_new_session=True, close_fds=True)
                row.update(started=True, pid=proc.pid)
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                finally:
                    row['before_cleanup'], row['after_cleanup'] = common.cleanup_group(proc, min(deadline, time.monotonic() + 2))
                row['exit_code'] = proc.returncode
        except Exception as error:
            row['driver_error_type'] = type(error).__name__
            if proc is not None and proc.poll() is None:
                row['before_cleanup'], row['after_cleanup'] = common.cleanup_group(proc, min(deadline, time.monotonic() + 2))
                row['exit_code'] = proc.returncode
        for stream in ('stdout', 'stderr'):
            path = work / (stream + '.log')
            if path.exists():
                target = output / (case_id + '.' + stream + '.log')
                shutil.copyfile(path, target)
                row[stream] = path.read_text(encoding='utf-8', errors='replace')[:32768]
                row[stream + '_log'] = {'file': target.name, 'bytes': path.stat().st_size, 'sha256': common.sha256(path)}
        png = work / 'synthetic-ocr.png'
        if png.exists():
            shutil.copyfile(png, output / 'synthetic-ocr.png')
        row['timed_out'] = timed_out
        if 'driver_error_type' not in row:
            row['status'] = common.classify_result('operation', row['exit_code'], row['stdout'], row['stderr'], timed_out, not row['after_cleanup'])
        row['wall_seconds'] = time.monotonic() - start
    return row


def save_environment(output, config_path):
    files = list(Path('/app/asset-metadata').rglob('*'))
    files += list(Path('/app').glob('pip*.txt')) + list(Path('/app').glob('pip*.json'))
    files += [Path('/app/pin-audit.json'), config_path]
    records = []
    for path in sorted(set(files)):
        if path.is_dir():
            continue
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 16 * 1024 * 1024:
            raise RuntimeError('invalid_asset_metadata')
        relative = path.relative_to('/app')
        target = output / 'environment' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        records.append({'file': str(relative), 'bytes': path.stat().st_size, 'sha256': common.sha256(path)})
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    isolation = common.require_container()
    start = time.monotonic()
    config_path, output = Path(args.assets), Path(args.output)
    json.loads(config_path.read_text(encoding='utf-8'))  # Provenance only, never executable input.
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'case-results.json').exists():
        raise RuntimeError('refusing_to_overwrite_results')
    manifest = {'scope': SCOPE, 'isolation': isolation, 'driver_sha256': common.sha256(__file__),
        'helper_sha256': common.sha256(common.__file__), 'assets_sha256': common.sha256(config_path),
        'cases': list(CASES), 'case_seconds': CASE_SECONDS, 'total_seconds': TOTAL_SECONDS,
        'environment': save_environment(output, config_path), 'model_calls': 0, 'dataset_rows_read': 0}
    common.save_json(output / 'manifest.json', manifest)
    rows = []
    for case_id in CASES:
        rows.append(run_case(case_id, output, start + TOTAL_SECONDS))
        common.save_json(output / 'case-results.json', rows)
    summary = {'scope': SCOPE, 'case_count': len(rows), 'status_counts': dict(Counter(row['status'] for row in rows)),
        'all_synthetic_checks_passed': all(row['status'] == 'pass' for row in rows),
        'benchmark_ready': False, 'all_tasks_ready': False, 'model_accuracy_measured': False,
        'wall_seconds': time.monotonic() - start, 'summed_case_wall_seconds': sum(row['wall_seconds'] for row in rows),
        'model_calls': 0, 'output_tokens': 0, 'gpu_seconds': 0, 'paid_api_calls': 0,
        'benchmark_tasks_executed': 0, 'hosted_runner_cost': 'not_queried'}
    common.save_json(output / 'summary.json', summary)
    print(json.dumps(summary), flush=True)
    return 0 if summary['all_synthetic_checks_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
