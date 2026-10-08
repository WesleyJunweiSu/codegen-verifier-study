'''Bounded synthetic library/API probes. Execute probes only in restricted Docker.

No datasets, generated candidates, hidden labels, network requests or benchmark
scores. A pass demonstrates only the specific synthetic import/API operation.
'''
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time

MODULES = ('bs4', 'flask', 'flask_login', 'flask_wtf', 'flask_mail', 'gensim',
           'keras', 'Levenshtein', 'lxml', 'matplotlib', 'nltk', 'numpy',
           'openpyxl', 'pandas', 'PIL', 'pytesseract', 'pytz', 'requests',
           'sklearn', 'scipy', 'seaborn', 'statsmodels', 'werkzeug', 'wtforms',
           'regex', 'tensorflow')
OPERATIONS = ('scipy_sklearn_statsmodels', 'pandas_csv_groupby', 'seaborn_agg_png',
              'keras_dense_train', 'gensim_nltk_tokenizer', 'html_requests_prepare',
              'flask_extensions_context', 'image_text_workbook_roundtrip')
ASSETS = ('nltk_stopwords', 'tesseract_binary')
LIMITS = {'ordinary_seconds': 30, 'heavy_seconds': 90, 'total_seconds': 180}
HEAVY = {('import', 'keras'), ('import', 'tensorflow'), ('operation', 'keras_dense_train')}
CAPTURE_CHARS = 16384
ASSET_MISSING_EXIT = 77
SCOPE = ('Synthetic imports/API/assets only; does not establish that any of the '
         '48 development or 100 final benchmark tasks can be evaluated correctly.')

# Literal synthetic examples. Config may choose only the exact fixed IDs below;
# it cannot supply Python, commands, arguments, environment variables or paths.
SNIPPETS = {
 'scipy_sklearn_statsmodels': r'''import numpy as np
from scipy.fft import fft, ifft
from sklearn.linear_model import LinearRegression
import statsmodels.api as sm
x = np.array([0., 1., 2., 3.])
y = 1. + 2. * x
assert np.allclose(ifft(fft(x)).real, x)
reg = LinearRegression().fit(x.reshape(-1, 1), y)
assert np.allclose(reg.predict([[4.]]), [9.])
fit = sm.OLS(y, sm.add_constant(x)).fit()
assert np.allclose(fit.params, [1., 2.])
print("scipy FFT, sklearn linear regression and statsmodels OLS: pass")
''',
 'pandas_csv_groupby': r'''from io import StringIO
import pandas as pd
frame = pd.read_csv(StringIO("group,value\na,1\nb,2\na,3\n"))
assert frame.groupby("group")["value"].sum().to_dict() == {"a": 4, "b": 2}
print("pandas CSV/groupby: pass")
''',
 'seaborn_agg_png': r'''from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
ax = sns.lineplot(x=[0, 1, 2], y=[0, 1, 4])
ax.figure.savefig("probe.png")
plt.close(ax.figure)
assert Path("probe.png").read_bytes().startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10]))
print("seaborn Agg PNG: pass")
''',
 'keras_dense_train': r'''import numpy as np
import tensorflow as tf
import keras
tf.random.set_seed(7)
model = keras.Sequential([keras.layers.Dense(1, input_shape=(2,))])
model.compile(optimizer="sgd", loss="mse")
x = np.array([[0., 1.], [1., 0.]], dtype=np.float32)
y = np.array([[1.], [0.]], dtype=np.float32)
assert tuple(model(x, training=False).shape) == (2, 1)
loss = model.train_on_batch(x, y)
assert np.isfinite(np.asarray(loss)).all()
assert np.isfinite(np.asarray(model(x, training=False))).all()
print("Keras Dense forward/train_on_batch: pass")
''',
 'gensim_nltk_tokenizer': r'''from gensim.models import Word2Vec
from nltk.tokenize import RegexpTokenizer
sentences = [["small", "synthetic", "example"], ["another", "small", "example"]]
model = Word2Vec(sentences, vector_size=4, min_count=1, workers=1, epochs=1, seed=7)
assert model.wv["small"].shape == (4,)
assert RegexpTokenizer(r"\w+").tokenize("small, example!") == ["small", "example"]
print("gensim Word2Vec and NLTK regex tokenizer: pass; no corpus required")
''',
 'html_requests_prepare': r'''from bs4 import BeautifulSoup
from lxml import etree
import requests
soup = BeautifulSoup("<html><p>synthetic</p></html>", "lxml")
assert soup.p.get_text() == "synthetic"
assert etree.fromstring(b"<root><n>3</n></root>").findtext("n") == "3"
prepared = requests.Request("GET", "https://example.invalid/", params={"x": "1"}).prepare()
assert prepared.url.endswith("?x=1") and prepared.method == "GET"
print("bs4/lxml in-memory parsing and requests.prepare: pass; no request sent")
''',
 'flask_extensions_context': r'''from flask import Flask, current_app
from flask_login import LoginManager
from flask_wtf import FlaskForm, CSRFProtect
from flask_mail import Mail
from wtforms import StringField
from wtforms.validators import DataRequired
from werkzeug.datastructures import MultiDict
app = Flask("synthetic_probe")
app.config.update(SECRET_KEY="public-synthetic-key", WTF_CSRF_ENABLED=False, TESTING=True)
login = LoginManager(app)
@login.user_loader
def load_user(user_id):
    return None
csrf = CSRFProtect(app)
mail = Mail(app)
class ExampleForm(FlaskForm):
    name = StringField(validators=[DataRequired()])
with app.test_request_context("/"):
    form = ExampleForm(formdata=MultiDict([("name", "synthetic")]))
    assert form.validate() and current_app.testing
assert csrf is not None and mail is not None
print("Flask/Login/WTF/Mail factory/context: pass; no server or mail send")
''',
 'image_text_workbook_roundtrip': r'''from io import BytesIO
from PIL import Image
import Levenshtein
import regex
from openpyxl import Workbook, load_workbook
buf = BytesIO()
Image.new("RGB", (2, 2), (7, 8, 9)).save(buf, format="PNG")
buf.seek(0)
with Image.open(buf) as restored:
    assert restored.size == (2, 2) and restored.getpixel((0, 0)) == (7, 8, 9)
assert Levenshtein.distance("kitten", "sitting") == 3
assert regex.findall(r"\p{L}+", "hello 12") == ["hello"]
book = Workbook()
book.active["A1"] = 7
book.save("probe.xlsx")
book.close()
loaded = load_workbook("probe.xlsx")
assert loaded.active["A1"].value == 7
loaded.close()
print("PIL/Levenshtein/regex/openpyxl roundtrip: pass")
''',
 'nltk_stopwords': r'''from nltk.corpus import stopwords
try:
    words = stopwords.words("english")
except LookupError:
    print("blocked_asset: NLTK stopwords corpus is not installed; no download attempted")
    raise SystemExit(77)
assert "the" in words
print("NLTK stopwords asset present")
''',
 'tesseract_binary': r'''import shutil
import subprocess
path = shutil.which("tesseract")
if path is None:
    print("blocked_asset: Tesseract executable is not installed; no installation attempted")
    raise SystemExit(77)
result = subprocess.run([path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, timeout=10, check=True)
assert "tesseract" in result.stdout.lower()
print(result.stdout)
''',
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_config(config):
    expected = {'schema_version', 'imports', 'operations', 'assets', 'limits'}
    if not isinstance(config, dict) or set(config) != expected:
        raise ValueError('unexpected_config_fields')
    if type(config['schema_version']) is not int or config['schema_version'] != 1:
        raise ValueError('unsupported_schema')
    for key, allowed in [('imports', MODULES), ('operations', OPERATIONS), ('assets', ASSETS)]:
        if not isinstance(config[key], list) or config[key] != list(allowed):
            raise ValueError('fixed_probe_plan_required:' + key)
    if config['limits'] != LIMITS or any(type(value) is not int for value in config['limits'].values()):
        raise ValueError('fixed_limits_required')
    return [dict(kind=kind, name=name, probe_id=kind + '/' + name)
            for kind, names in [('import', MODULES), ('operation', OPERATIONS), ('asset', ASSETS)]
            for name in names]


def probe_source(kind, name):
    if kind == 'import' and name in MODULES:
        return ('import importlib\nmodule = importlib.import_module(' + repr(name) + ')\n'
                'print("import:", module.__name__, "version:", getattr(module, "__version__", "unavailable"))\n')
    if (kind == 'operation' and name in OPERATIONS) or (kind == 'asset' and name in ASSETS):
        return SNIPPETS[name]
    raise ValueError('unknown_probe')


def validate_isolation(facts):
    if (facts.get('system') != 'Linux' or facts.get('dockerenv') is not True
            or type(facts.get('uid')) is not int or facts['uid'] <= 0
            or facts.get('no_new_privileges') != '1' or facts.get('cap_effective') != 0
            or facts.get('isolated_run') != '1'):
        raise RuntimeError('Restricted Linux Docker nonroot/no-new-privileges/cap-drop execution required')
    return facts


def require_container():
    status = {}
    if platform.system() == 'Linux' and Path('/proc/self/status').is_file():
        status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    try:
        cap = int(status.get('CapEff', '').strip(), 16)
    except ValueError:
        cap = None
    return validate_isolation({'system': platform.system(), 'dockerenv': Path('/.dockerenv').is_file(),
        'uid': os.getuid() if hasattr(os, 'getuid') else None,
        'no_new_privileges': status.get('NoNewPrivs', '').strip(), 'cap_effective': cap,
        'isolated_run': os.environ.get('VERIFIER_ISOLATED_RUN')})


def classify_result(kind, returncode, stdout, stderr, timed_out=False, cleanup_ok=True):
    if not cleanup_ok:
        return 'cleanup_error'
    if timed_out:
        return 'timeout'
    if kind == 'asset' and returncode == ASSET_MISSING_EXIT:
        return 'blocked_asset'
    if returncode == 0:
        return 'pass'
    if returncode is None:
        return 'driver_error'
    text = stdout + '\n' + stderr
    if 'ModuleNotFoundError' in text or 'ImportError' in text or 'No module named' in text:
        return 'import_error'
    if 'AssertionError' in text:
        return 'assertion_failure'
    return 'runtime_error'


def live_group_members(group_id):
    members = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / 'stat').read_text()
            fields = stat[stat.rfind(')') + 2:].split()
            if int(fields[2]) == group_id and int(fields[3]) == group_id and fields[0] != 'Z':
                members.append({'pid': int(entry.name), 'ppid': int(fields[1]), 'state': fields[0]})
        except (FileNotFoundError, ProcessLookupError):
            continue
    return sorted(members, key=lambda row: row['pid'])


def cleanup_group(proc, deadline):
    # Popen(start_new_session=True) gives this exact child its own SID/PGID.
    # Never signal the driver's group or an unrelated caller-supplied ID.
    group_id = proc.pid
    if group_id == os.getpgrp():
        raise RuntimeError('refuse_driver_group_cleanup')
    before = live_group_members(group_id)
    if before or proc.poll() is None:
        try:
            os.killpg(group_id, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=max(0.01, min(1., deadline - time.monotonic())))
    except subprocess.TimeoutExpired:
        pass
    after = live_group_members(group_id)
    until = min(deadline, time.monotonic() + 0.5)
    while after and time.monotonic() < until:
        time.sleep(min(0.02, max(0., until - time.monotonic())))
        after = live_group_members(group_id)
    return before, after


def empty_record(probe, status):
    return {**probe, 'status': status, 'started': False, 'wall_seconds': 0., 'exit_code': None,
            'stdout': '', 'stderr': '', 'output_tokens': 0, 'model_calls': 0,
            'gpu_seconds': 0, 'paid_api_calls': 0, 'process_group_before_cleanup': [],
            'process_group_after_cleanup': [], 'synthetic_only': True}


def run_probe(probe, output, deadline):
    require_container()  # Guard every execution entry, including direct callers.
    source = probe_source(probe['kind'], probe['name'])
    if deadline - time.monotonic() <= 2.:
        return empty_record(probe, 'not_run_budget')
    started = time.monotonic()
    timeout = min(LIMITS['heavy_seconds'] if (probe['kind'], probe['name']) in HEAVY
                  else LIMITS['ordinary_seconds'], deadline - started - 2.)
    result = empty_record(probe, 'driver_error')
    result.update(timeout_seconds=timeout, source_sha256=hashlib.sha256(source.encode()).hexdigest())
    stem = probe['kind'] + '-' + probe['name']
    with tempfile.TemporaryDirectory(prefix='bigcode-library-') as temp:
        work = Path(temp)
        for name in ('home', 'cache', 'tmp', 'mpl', 'keras'):
            (work / name).mkdir()
        env = os.environ.copy()
        env.update(HOME=str(work / 'home'), TMPDIR=str(work / 'tmp'), TMP=str(work / 'tmp'),
                   TEMP=str(work / 'tmp'), XDG_CACHE_HOME=str(work / 'cache'),
                   MPLCONFIGDIR=str(work / 'mpl'), KERAS_HOME=str(work / 'keras'),
                   CUDA_VISIBLE_DEVICES='-1', MPLBACKEND='Agg', PYTHONHASHSEED='0',
                   OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
                   NUMEXPR_NUM_THREADS='1', TF_NUM_INTRAOP_THREADS='1', TF_NUM_INTEROP_THREADS='1')
        out_path, err_path = work / 'stdout.log', work / 'stderr.log'
        proc = None
        timed_out = False
        try:
            with out_path.open('wb') as out, err_path.open('wb') as err:
                proc = subprocess.Popen([sys.executable, '-I', '-c', source], cwd=str(work),
                    env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                    start_new_session=True, close_fds=True)
                result['started'] = True
                result['pid'] = proc.pid
                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                finally:
                    before, after = cleanup_group(proc, min(deadline, time.monotonic() + 2.))
                    result['process_group_before_cleanup'] = before
                    result['process_group_after_cleanup'] = after
                result['exit_code'] = proc.returncode
        except Exception as error:
            result['driver_error_type'] = type(error).__name__
            if proc is not None and proc.poll() is None:
                before, after = cleanup_group(proc, min(deadline, time.monotonic() + 2.))
                result['process_group_before_cleanup'] = before
                result['process_group_after_cleanup'] = after
                result['exit_code'] = proc.returncode
        for stream, path in [('stdout', out_path), ('stderr', err_path)]:
            if path.exists():
                target = output / (stem + '.' + stream + '.log')
                shutil.copyfile(path, target)
                with path.open('r', encoding='utf-8', errors='replace') as handle:
                    result[stream] = handle.read(CAPTURE_CHARS)
                result[stream + '_log'] = {'file': target.name, 'bytes': path.stat().st_size,
                                          'sha256': sha256(path), 'excerpt_character_limit': CAPTURE_CHARS}
        result['timed_out'] = timed_out
        if 'driver_error_type' not in result:
            result['status'] = classify_result(probe['kind'], result['exit_code'], result['stdout'],
                result['stderr'], timed_out, not result['process_group_after_cleanup'])
        result['wall_seconds'] = time.monotonic() - started
    return result


def save_json(path, value):
    # Write complete checkpoint through a same-directory replace.
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def copy_image_metadata(output):
    target = output / 'image-metadata'
    target.mkdir(exist_ok=True)
    records = []
    for path in sorted(set(Path('/app').glob('*.txt')) | set(Path('/app').glob('*.json'))):
        if not path.is_file() or path.is_symlink():
            continue
        if path.stat().st_size > 16 * 1024 * 1024:
            raise RuntimeError('image_metadata_size_limit')
        shutil.copyfile(path, target / path.name)
        records.append({'file': path.name, 'bytes': path.stat().st_size, 'sha256': sha256(path)})
    build_target = output / 'environment' / 'flask-mail-build'
    for name in ('source.json', 'wheel.json', 'build.log'):
        path = Path('/app/flask-mail-build') / name
        if not path.is_file() or path.is_symlink():
            raise RuntimeError('missing_flask_mail_provenance:' + name)
        if path.stat().st_size > 16 * 1024 * 1024:
            raise RuntimeError('image_metadata_size_limit')
        build_target.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, build_target / name)
        records.append({'file': 'flask-mail-build/' + name, 'bytes': path.stat().st_size,
                        'sha256': sha256(path)})
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probes', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    isolation = require_container()  # Before config read, output writes or any subprocess.
    started = time.monotonic()
    deadline = started + LIMITS['total_seconds']
    config_path = Path(args.probes)
    config = json.loads(config_path.read_text(encoding='utf-8'))
    probes = validate_config(config)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'probe-results.json').exists():
        raise RuntimeError('refusing_to_overwrite_probe_results')
    metadata = copy_image_metadata(output)
    manifest = {'schema_version': 1, 'scope': SCOPE, 'isolation': isolation,
        'python': sys.version, 'platform': platform.platform(), 'limits': LIMITS,
        'driver_sha256': sha256(__file__), 'config_sha256': sha256(config_path),
        'image_metadata': metadata, 'planned_probes': len(probes),
        'model_calls': 0, 'output_tokens': 0, 'gpu_seconds': 0, 'paid_api_calls': 0,
        'dataset_rows_read': 0, 'benchmark_tasks_executed': 0,
        'hosted_runner_cost': 'not_queried'}
    save_json(output / 'manifest.json', manifest)
    rows = []
    for probe in probes:
        row = run_probe(probe, output, deadline)
        rows.append(row)
        save_json(output / 'probe-results.json', rows)
        save_json(output / 'imports.json', [r for r in rows if r['kind'] == 'import'])
    by_kind = {kind: dict(Counter(r['status'] for r in rows if r['kind'] == kind))
               for kind in ('import', 'operation', 'asset')}
    unexpected = [r['probe_id'] for r in rows if r['status'] not in
                  ({'pass', 'blocked_asset'} if r['kind'] == 'asset' else {'pass'})]
    all_ready = all(r['status'] == 'pass' for r in rows)
    summary = {'schema_version': 1, 'scope': SCOPE, 'probe_count': len(rows),
        'status_counts': dict(Counter(r['status'] for r in rows)), 'by_kind': by_kind,
        'expected_asset_gaps': ['asset/nltk_stopwords', 'asset/tesseract_binary'],
        'blocked_assets': [r['probe_id'] for r in rows if r['status'] == 'blocked_asset'],
        'unexpected_probe_failures': unexpected, 'all_requested_probe_checks_passed': all_ready,
        'benchmark_ready': False, 'all_tasks_ready': False, 'model_accuracy_measured': False,
        'wall_seconds': time.monotonic() - started,
        'summed_probe_wall_seconds': sum(r['wall_seconds'] for r in rows),
        'started_subprocesses': sum(r['started'] for r in rows),
        'model_calls': 0, 'output_tokens': 0, 'gpu_seconds': 0, 'paid_api_calls': 0,
        'hosted_runner_cost': 'not_queried',
        'exit_policy': 'Known absent assets are recorded blocked_asset; other failures return nonzero.'}
    save_json(output / 'summary.json', summary)
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 1 if unexpected else 0


if __name__ == '__main__':
    raise SystemExit(main())
