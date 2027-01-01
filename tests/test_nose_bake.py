"""Regression checks for duplicate shadows in the nose atlas."""
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1] / 'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    from nostril_texture import _attenuate_inner_highlight


class NoseBakeTests(TestCase):
    def test_only_bright_interior_wall_colours_are_dimmed(self):
        base = np.repeat([[160], [160], [160], [25], [160], [160]], 3, axis=1)
        depth = np.array([.55, -.2, 1.05, .55, .55, .30])
        strength = np.array([1., 1., 1., 1., 0., 1.])
        dark = np.full_like(base, 20)
        result = _attenuate_inner_highlight(base, depth, strength, dark,
                                            np.full(6, 20.), np.full(6, 140.))
        np.testing.assert_array_equal(result[0], [47, 47, 47])
        np.testing.assert_array_equal(result[1:5], base[1:5])
        self.assertTrue(np.all(result[5] > result[0]))
        self.assertTrue(np.all(result[5] < base[5]))
