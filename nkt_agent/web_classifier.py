"""Локальный процесс классификатора: каузальный T03 train (без ННО) + физическая синтетика до 1000 строк (PR-AUC + порог F1)."""
import contextlib
import json
import math
import sys

import numpy as np
from sklearn.base import clone

from .analysis import DEFAULT_BOOK
from .anchor_pipeline import CAUSAL_MASKED_FEATURES
from .classification import choose_threshold
from .features import FEATURE_COLUMNS, feature_matrix, mask_features
from .physics import PHYSICS_FEATURE_NAMES, append_physics_features
from .synthetic import augment_train_physics, check_physical_invariants
from .tabpfn_model import LocalTabPFNV2
from .thinning import CRITICAL_THINNING_PERCENT
from .validation import RANDOM_STATE, prepare_data

TABPFN_CPU_MAX_ROWS = 1000


def _fit_causal_physics_tabpfn(prepared, checkpoint):
    """Обучить каузальный TabPFN v2 (без ННО) с физической синтетикой строго внутри train и OOF-порогом F1."""
    train = prepared.classification.train
    X_train_causal = mask_features(train.X, CAUSAL_MASKED_FEATURES)
    y_train = np.asarray(train.y, dtype=int)
    folds = prepared.classification.folds

    candidate = LocalTabPFNV2(checkpoint=checkpoint)
    extra_ratio = max(0.0, (TABPFN_CPU_MAX_ROWS - len(y_train)) / max(1, len(y_train)))

    oof_scores = np.full(len(y_train), np.nan)
    for fit_idx, val_idx in folds:
        X_fit_real = X_train_causal[fit_idx]
        y_fit_real = y_train[fit_idx]
        fold_target_total = min(
            TABPFN_CPU_MAX_ROWS,
            len(y_fit_real) + int(round(len(y_fit_real) * extra_ratio)),
        )
        X_fit_aug, y_fit_aug = augment_train_physics(
            X_fit_real,
            y_fit_real,
            multiplier=1,
            max_total_rows=fold_target_total,
            random_state=RANDOM_STATE,
        )
        fold_model = clone(candidate)
        fold_model.fit(append_physics_features(X_fit_aug), y_fit_aug)
        oof_scores[val_idx] = fold_model.predict_proba(
            append_physics_features(X_train_causal[val_idx])
        )[:, 1]

    if folds and not np.isnan(oof_scores).any():
        oof_metrics, target_met = choose_threshold(y_train, oof_scores, objective='defense')
    else:
        oof_metrics = {'threshold': 0.5}
        target_met = False

    X_final, y_final = augment_train_physics(
        X_train_causal,
        y_train,
        multiplier=1,
        max_total_rows=TABPFN_CPU_MAX_ROWS,
        random_state=RANDOM_STATE,
    )
    if len(X_final) > len(y_train):
        violations = check_physical_invariants(X_final[len(y_train):])
        if violations:
            raise ValueError(f'Нарушение физических инвариантов синтетики: {violations[0]}')

    candidate.fit(append_physics_features(X_final), y_final)
    stats = {
        'train_real_rows': int(len(y_train)),
        'train_synthetic_rows': int(len(X_final) - len(y_train)),
        'train_total_rows': int(len(X_final)),
        'physics_features_count': len(PHYSICS_FEATURE_NAMES),
    }
    return candidate, oof_metrics, target_met, stats


def serve(checkpoint):
    model = prepared = threshold = target_met = oof_metrics = train_stats = None
    for line in sys.stdin:
        try:
            request = json.loads(line)
            with contextlib.redirect_stdout(sys.stderr):
                X = append_physics_features(
                    mask_features(feature_matrix(FEATURE_COLUMNS, [request['features']]), CAUSAL_MASKED_FEATURES)
                )
                if model is None:
                    prepared = prepare_data(DEFAULT_BOOK)
                    model, oof_metrics, target_met, train_stats = _fit_causal_physics_tabpfn(prepared, checkpoint)
                    threshold = oof_metrics['threshold']
                score = float(model.predict_proba(X)[0, 1])
            if not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError('Модель вернула недопустимую оценку')
            result = {
                'model': 'TabPFN v2',
                'training_mode': 'causal_t03_physics_hybrid6',
                'physics_features_count': train_stats['physics_features_count'],
                'causal_excluded_features': list(CAUSAL_MASKED_FEATURES),
                'train_real_rows': train_stats['train_real_rows'],
                'train_synthetic_rows': train_stats['train_synthetic_rows'],
                'train_total_rows': train_stats['train_total_rows'],
                'score': score,
                'class': int(score >= threshold),
                'threshold': threshold,
                'objective': 'defense',
                'primary_metric': 'PR-AUC (AP)',
                'threshold_metric': 'F1',
                'oof_pr_auc': oof_metrics.get('average_precision_pr_auc'),
                'oof_f1': oof_metrics.get('f1'),
                'oof_precision': oof_metrics.get('precision'),
                'oof_recall': oof_metrics.get('recall'),
                'oof_roc_auc': oof_metrics.get('roc_auc'),
                'critical_thinning_percent': CRITICAL_THINNING_PERCENT,
                'target_met': target_met,
                'training_well_group': request['well'].strip() in set(prepared.classification.train.groups),
            }
        except Exception as exc:
            print('Classifier error:', type(exc).__name__, exc, file=sys.stderr, flush=True)
            result = {'error': 'Не удалось выполнить классификацию записи'}
        print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)


if __name__ == '__main__':
    serve(sys.argv[1])
