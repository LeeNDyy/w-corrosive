"""Явный локальный режим TabPFN v2 для проверенного окружения."""
import hashlib
from io import BytesIO
from pathlib import Path
from threading import Lock
from unittest.mock import patch

import numpy as np
import sklearn
from sklearn.base import BaseEstimator, ClassifierMixin

from .analysis import InputError
from .features import FEATURE_COLUMNS, NUMERIC_FEATURES
from .validation import RANDOM_STATE

V2_CHECKPOINT_SHA256 = "cf8c519c01eaf1613ee91239006d57b1c806ff5f23ac1aeb1315ba1015210e49"
N_CATEGORICAL = len(FEATURE_COLUMNS) - len(NUMERIC_FEATURES)
_LOAD_LOCK = Lock()


def _read_checked_checkpoint(checkpoint):
    if not checkpoint:
        raise InputError("Для --model tabpfn укажите --checkpoint с локальными весами TabPFN v2")
    path = Path(checkpoint).expanduser().resolve()
    if not path.is_file():
        raise InputError(f"Локальный checkpoint TabPFN v2 не найден: {path}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != V2_CHECKPOINT_SHA256:
        raise InputError("Неверный SHA-256 checkpoint: нужны официальные веса TabPFN v2 classifier v2_default")
    return path, data


def validate_checkpoint(checkpoint):
    return _read_checked_checkpoint(checkpoint)[0]


def tabpfn_columns(X):
    X = np.asarray(X, dtype=object)
    cat = X[:, len(NUMERIC_FEATURES):len(FEATURE_COLUMNS)]
    num = X[:, :len(NUMERIC_FEATURES)]
    extra = X[:, len(FEATURE_COLUMNS):]
    if extra.shape[1]:
        return np.concatenate((cat, num, extra), axis=1)
    return np.concatenate((cat, num), axis=1)


class LocalTabPFNV2(ClassifierMixin, BaseEstimator):
    def __init__(self, *, checkpoint):
        self.checkpoint = checkpoint

    def fit(self, X, y):
        checkpoint, verified_bytes = _read_checked_checkpoint(self.checkpoint)
        try:
            import tabpfn
            import tabpfn.base
            import tabpfn.model.loading
            from tabpfn import TabPFNClassifier
        except ImportError as exc:
            raise InputError("TabPFN не установлен; создайте отдельное окружение с tabpfn==2.0.9 и scikit-learn==1.6.1") from exc
        if tabpfn.__version__ != "2.0.9" or sklearn.__version__ != "1.6.1":
            raise InputError("TabPFN v2 проверен только с tabpfn==2.0.9 и scikit-learn==1.6.1; используйте отдельное окружение")
        self.model_ = TabPFNClassifier(model_path=str(checkpoint), device="cpu", n_estimators=4,
            categorical_features_indices=list(range(N_CATEGORICAL)), random_state=RANDOM_STATE, n_jobs=1)
        # Bypass TabPFN's download-capable loader: load only the exact bytes
        # that were hashed above, even if the original path changes or disappears.
        with _LOAD_LOCK:
            def offline_loader(*args, **kwargs):
                if (kwargs.get("which") != "classifier" or kwargs.get("version") != "v2"
                        or kwargs.get("check_bar_distribution_criterion")):
                    raise ValueError("Неожиданные параметры загрузки TabPFN v2")
                model, criterion, config = tabpfn.model.loading.load_model(
                    path=BytesIO(verified_bytes), model_seed=kwargs["model_seed"])
                model.cache_trainset_representation = kwargs["cache_trainset_representation"]
                return model, criterion, config

            with patch.object(tabpfn.base, "load_model_criterion_config", offline_loader):
                self.model_.fit(tabpfn_columns(X), y)
        encoded = self.model_.preprocessor_.transformers_[0][2]
        if list(encoded) != list(range(N_CATEGORICAL)):
            raise ValueError(f"Неожиданный порядок категорий TabPFN: {encoded}")
        self.classes_ = self.model_.classes_
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(tabpfn_columns(X))
