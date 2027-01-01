"""Serialized poses store editable controls, never runtime morph fields."""
import unittest

from studio import _clean_rig_state


class StateTest(unittest.TestCase):
    def test_pose_validation(self):
        rows = [[0,0,0] for _ in range(64)]
        rows[9] = [0,12.5,-54.4]
        base = dict(angles=rows, weights=[0]*735)
        self.assertNotIn('a13', _clean_rig_state(base))
        for mode in ('isolated', 'muscle', 'linked'):
            for axis in range(3):
                saved = dict(mode=mode, axis=axis)
                clean = _clean_rig_state(dict(base, a13=saved, a13Surface='ephemeral'))
                self.assertEqual(clean['a13'], saved)
                self.assertEqual(clean['angles'], rows)
                self.assertNotIn('a13Surface', clean)
                self.assertEqual(clean, _clean_rig_state(clean))
        for invalid in (None, True, {}, dict(mode='invalid',axis=2),
                        dict(mode='muscle',axis=3),dict(mode='muscle',axis=False)):
            self.assertIsNone(_clean_rig_state(dict(base, a13=invalid)))
        self.assertIsNone(_clean_rig_state(dict(base, angles=rows[:4], a13=saved)))
