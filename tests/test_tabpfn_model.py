import hashlib
import sys
import types
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from nkt_agent.analysis import InputError
from nkt_agent.features import FEATURE_COLUMNS, NUMERIC_FEATURES
from nkt_agent.tabpfn_model import LocalTabPFNV2, N_CATEGORICAL, tabpfn_columns, validate_checkpoint


class LocalTabPFNTests(unittest.TestCase):
    def test_checkpoint_validation(self):
        with self.assertRaisesRegex(InputError, "--checkpoint"):
            validate_checkpoint(None)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "weights"
            with self.assertRaisesRegex(InputError, "не найден"):
                validate_checkpoint(path)
            path.write_bytes(b"not official weights")
            with self.assertRaisesRegex(InputError, "SHA-256"):
                validate_checkpoint(path)

    def test_order_and_missing_values(self):
        X = np.empty((1, len(FEATURE_COLUMNS)), dtype=object)
        X[:, :len(NUMERIC_FEATURES)] = np.nan
        X[:, len(NUMERIC_FEATURES):] = None
        X[0, len(NUMERIC_FEATURES)] = "unseen"
        reordered = tabpfn_columns(X)
        self.assertEqual(reordered[0, 0], "unseen")
        self.assertIsNone(reordered[0, 1])
        self.assertTrue(np.isnan(reordered[0, N_CATEGORICAL]))

    def test_fit_uses_verified_bytes_if_checkpoint_changes_and_never_downloads(self):
        calls = []
        base = types.ModuleType("tabpfn.base")
        def forbidden_loader(*args, **kwargs):
            raise AssertionError("download-capable loader called")
        base.load_model_criterion_config = forbidden_loader
        loading = types.ModuleType("tabpfn.model.loading")
        def load_model(*, path, model_seed):
            calls.append((path.read(), model_seed))
            return types.SimpleNamespace(), object(), object()
        loading.load_model = load_model
        model_package = types.ModuleType("tabpfn.model")
        model_package.loading = loading
        package = types.ModuleType("tabpfn")
        package.__version__ = "2.0.9"
        package.base = base
        package.model = model_package
        class FakeClassifier:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.preprocessor_ = types.SimpleNamespace(transformers_=[("cat", None, list(range(N_CATEGORICAL)))])
                self.classes_ = np.array([0, 1])
            def fit(self, X, y):
                # Simulate another process replacing the checkpoint after hashing.
                Path(self.kwargs["model_path"]).write_bytes(b"changed")
                base.load_model_criterion_config(which="classifier", version="v2",
                    check_bar_distribution_criterion=False, cache_trainset_representation=False,
                    model_seed=42, download=True)
                self.X = X
                return self
            def predict_proba(self, X):
                return np.tile([0.3, 0.7], (len(X), 1))
        package.TabPFNClassifier = FakeClassifier
        X = np.empty((2, len(FEATURE_COLUMNS)), dtype=object)
        X[:, :len(NUMERIC_FEATURES)] = 1.0
        X[:, len(NUMERIC_FEATURES):] = "cat"
        original = b"verified checkpoint"
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "weights"
            checkpoint.write_bytes(original)
            modules = {"tabpfn": package, "tabpfn.base": base,
                       "tabpfn.model": model_package, "tabpfn.model.loading": loading}
            with patch.dict(sys.modules, modules), \
                 patch("nkt_agent.tabpfn_model.V2_CHECKPOINT_SHA256", hashlib.sha256(original).hexdigest()), \
                 patch("nkt_agent.tabpfn_model.sklearn.__version__", "1.6.1"), \
                 patch("socket.socket.connect", side_effect=AssertionError("network used")):
                model = LocalTabPFNV2(checkpoint=str(checkpoint)).fit(X, [0, 1])
            self.assertEqual(checkpoint.read_bytes(), b"changed")
        self.assertEqual(calls, [(original, 42)])
        self.assertIs(base.load_model_criterion_config, forbidden_loader)
        self.assertEqual(model.model_.kwargs["categorical_features_indices"], list(range(N_CATEGORICAL)))
        np.testing.assert_array_equal(model.predict_proba(X)[:, 1], [0.7, 0.7])


if __name__ == "__main__":
    unittest.main()
