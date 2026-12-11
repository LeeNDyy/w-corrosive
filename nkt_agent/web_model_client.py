"""Управление локальным рабочим процессом TabPFN без сериализации модели."""
import atexit
import json
import os
from pathlib import Path
import select
import subprocess
import threading

from .analysis import InputError

ROOT = Path(__file__).resolve().parent.parent
_lock = threading.Lock()
_process = None


def stop():
    global _process
    if _process is not None:
        _process.terminate()
        _process = None


atexit.register(stop)


def classify(features, well):
    global _process
    python = Path(os.environ.get('NKT_TABPFN_PYTHON', ROOT / '.venv-tabpfn' / 'bin' / 'python')).expanduser()
    checkpoint = Path(os.environ.get('NKT_TABPFN_CHECKPOINT', Path.home() / '.local/share/w-corrosive/models/tabpfn-v2-classifier.ckpt')).expanduser()
    if not python.is_file() or not checkpoint.is_file():
        raise InputError('Сервис классификации временно недоступен')
    with _lock:
        if _process is None or _process.poll() is not None:
            threads = os.environ.get('NKT_TABPFN_THREADS', '1')
            env = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                       OMP_NUM_THREADS=threads, MKL_NUM_THREADS=threads)
            try:
                _process = subprocess.Popen([str(python), '-u', '-m', 'nkt_agent.web_classifier', str(checkpoint)],
                    cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
            except OSError as exc:
                raise InputError('Сервис классификации временно недоступен') from exc
        try:
            _process.stdin.write(json.dumps({'features': features, 'well': well}, ensure_ascii=False, allow_nan=False) + '\n')
            _process.stdin.flush()
            if not select.select([_process.stdout], [], [], 600)[0]:
                stop()
                raise InputError('Превышено время ожидания классификации. Повторите попытку позже.')
            line = _process.stdout.readline()
            if not line:
                stop()
                raise InputError('Сервис классификации временно недоступен. Повторите попытку.')
            result = json.loads(line)
        except (BrokenPipeError, OSError, ValueError) as exc:
            stop()
            raise InputError('Ошибка сервиса классификации. Повторите попытку позже.') from exc
        if 'error' in result:
            raise InputError('Не удалось выполнить классификацию выбранной записи')
        return result
