"""Regression tests for the human-readable dependency view."""
import re
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gap-delivery' / 'scripts'))
from render_report import dependency_diagram, esc, natural, label


class DependencyDiagramTests(unittest.TestCase):
    def diagram(self, predecessors):
        rows = [dict(id=str(i), title='確認 <案> & 合意', depends_on=list(map(str, deps)))
                for i, deps in enumerate(predecessors)]
        root = ET.fromstring('<root>'+dependency_diagram(rows, esc, natural, label)+'</root>')
        edges = root.findall('.//path[@data-from]')
        self.assertCountEqual([(e.get('data-from'), e.get('data-to')) for e in edges],
                              [(str(j), str(i)) for i, deps in enumerate(predecessors) for j in deps])
        markers = [m.get('id') for m in root.iter('marker')]
        self.assertEqual(len(markers), len(set(markers)))
        for edge in edges:
            self.assertIn(edge.get('marker-end')[5:-1], markers)
        return edges

    def test_compact_view_keeps_all_links_and_isolated_actions(self):
        for n in (2, 3, 4):
            rows = [dict(id=str(i), title='確認', depends_on=[str(i-1)] if i else []) for i in range(n)]
            rows.append(dict(id='separate', title='独立', depends_on=[]))
            root = ET.fromstring('<root>'+dependency_diagram(rows, esc, natural, label)+'</root>')
            compact = root.find(f'.//div[@class="dep-responsive dep-cols-{n}"]/div[@class="dep-compact"]')
            self.assertIsNotNone(compact)
            self.assertIsNotNone(compact.find('.//a[@href="#separate"]'))
            edges = compact.findall('.//path[@data-compact-from]')
            self.assertCountEqual([(e.get('data-compact-from'), e.get('data-compact-to')) for e in edges],
                                  [(str(i-1), str(i)) for i in range(1, n)])

    def test_fan_out_and_merge_use_separate_ports_in_empty_gutters(self):
        edges = self.diagram([[], [0], [0], [0], [0], [1, 2, 3, 4]])
        starts, ends = set(), set()
        for edge in edges:
            x, y, c1, y1, c2, y2, end, ey, tip = map(int, re.findall(r'\d+', edge.get('d')))
            self.assertEqual((y, ey), (y1, y2))
            self.assertTrue(x < c1 <= c2 < end < tip < x+80)
            starts.add((x, y))
            ends.add((tip, ey))
        self.assertEqual(len(starts), 8)
        self.assertEqual(len(ends), 8)

    def test_crossing_skip_return_and_long_chains_keep_each_link(self):
        for graph in ([[], [], [1], [0]], [[], [0], [0, 1]], [[1], [0]],
                      [[], [0], [1], [2], [3]], [[], [0], [0], [0], [0], [0], [0]]):
            with self.subTest(graph=graph):
                for edge in self.diagram(graph):
                    self.assertEqual(edge.get('d'), 'M1 12 H43')
