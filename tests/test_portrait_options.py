import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from engine import views_fit
import feature_registry


class PortraitOptions(unittest.TestCase):
    def test_no_trusted_landmarks_is_json_null(self):
        model = views_fit.Model.__new__(views_fit.Model)
        model.template = np.zeros((3, 3))
        model.neck = np.zeros(3)
        model.count = 1
        model.shape = lambda theta: model.template
        view = SimpleNamespace(weights=np.zeros(3), points=np.zeros((3, 2)),
                               project=lambda *args: np.zeros((3, 2)),
                               scale=lambda: 1., pose=np.zeros(9))
        with patch.object(views_fit, 'indices', return_value=np.arange(3)), np.errstate(all='raise'):
            report = model.report(np.zeros(2), {6: view})
        row = json.loads(json.dumps(report, allow_nan=False))['views']['6']
        self.assertEqual(row['used'], 0)
        self.assertIsNone(row['landmarkMeanMm'])

    def test_feature_policy_guards_every_header(self):
        store = feature_registry.Registry(Path(__file__).resolve().parents[1])
        for key, name in [('cameraDistance', 'Distance'), ('viewShape', 'View-Shape'),
                          ('neckTilt', 'Neck-Tilt'), ('photoBlend', 'Photo-Blend'),
                          ('clearCornea', 'Clear-Cornea')]:
            row = next(r for r in store.base if r['id'] == key)
            active = key == 'cameraDistance'
            self.assertEqual((row['state'], row['on']), ('stable', True) if active else ('off', False))
            headers = {'X-Studio-' + name: '155' if name == 'Distance' else '1'}
            self.assertEqual(store.permits('/api/jobs', headers), active)
            with patch.object(store, '_read', return_value=([dict(row, state='off')], None, 0)):
                self.assertFalse(store.permits('/api/jobs', headers))
                self.assertTrue(store.permits('/api/jobs', {}))
