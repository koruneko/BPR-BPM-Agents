"""Regression for curated public Gap Analyst example and Markdown output."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = AGENT_ROOT / 'gap-delivery' / 'scripts'
SAMPLES = AGENT_ROOT / 'sample-outputs'
sys.path.insert(0, str(SCRIPTS))
from generate_delivery import _validate_quality, _write_markdown_report, _verify_outputs, _write_csv, _write_roadmap
from render_report import render

class SampleOutputsRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((SAMPLES/'gap-analysis.json').read_text(encoding='utf-8'))

    def test_current_quality_contract(self):
        q=_validate_quality(self.data,'final')
        self.assertEqual(q['issues'],[],q['issues'])
        self.assertEqual(len(self.data['questions']),49)
        self.assertEqual(len(self.data['actions']),17)
        self.assertEqual(self.data['dialogue']['final_confirmation']['scope'],'overall_gap_analysis')

    def test_markdown_with_many_questions(self):
        with tempfile.TemporaryDirectory() as t:
            target=Path(t)/'gap-report.md'
            _write_markdown_report(self.data,target)
            s=target.read_text(encoding='utf-8')
            self.assertIn('Q-049',s)
            self.assertIn('NA-001',s)

    def test_checked_derived_outputs(self):
        html=(SAMPLES/'gap-report.html').read_text(encoding='utf-8')
        self.assertEqual(render(self.data),html)
        r=_verify_outputs(self.data,{
            'csv':SAMPLES/'gap-register.csv',
            'markdown':SAMPLES/'gap-report.md',
            'roadmap':SAMPLES/'implementation-roadmap.md',
        },html)
        self.assertEqual(r['issues'],[],r['issues'])

    def test_sample_action_outputs_and_acceptance(self):
        expected = {
            'ACT-014': ('現状値', '測定方法'),
            'ACT-015': ('会計システム', '二重登録', 'エラー', '再実行ログ'),
            'ACT-016': ('申請ID', '保存失敗', 'アクセス権'),
            'ACT-017': ('運用監視', '教育', '切戻し条件'),
        }
        actions = {a['id']: a for a in self.data['actions']}
        for aid, action in actions.items():
            with self.subTest(action=aid):
                self.assertEqual([action['deliverable']], action['deliverables'])
        for aid, terms in expected.items():
            with self.subTest(action=aid):
                for term in terms:
                    self.assertIn(term, ''.join(actions[aid]['acceptance_criteria']))

    def test_derivatives_match_regeneration(self):
        with tempfile.TemporaryDirectory() as t:
            for name, write in [('gap-register.csv', _write_csv),
                                ('gap-report.md', _write_markdown_report),
                                ('implementation-roadmap.md', _write_roadmap)]:
                with self.subTest(output=name):
                    target = Path(t) / name
                    write(self.data, target)
                    self.assertEqual(target.read_text(encoding='utf-8'),
                                     (SAMPLES / name).read_text(encoding='utf-8'))

    def test_input_provenance(self):
        check = json.loads((SAMPLES / 'sample-quality-check.json').read_text(encoding='utf-8'))
        hashes = {row['file']: row['sha256'] for row in self.data['source_manifest']}
        self.assertEqual(hashes, check['input_sha256'])
        self.assertEqual(set(hashes), {'process.yaml', 'to-be-process.yaml',
                                      'improvement-analysis.yaml', 'improvement-decisions.yaml'})
        for name, expected in hashes.items():
            folder = 'bpm-agent' if name == 'process.yaml' else 'bpr-agent'
            source = AGENT_ROOT.parent / folder / 'sample-outputs' / name
            # Compare the published LF content even in an autocrlf checkout.
            raw = source.read_bytes().replace(b'\r\n', b'\n')
            self.assertEqual(hashlib.sha256(raw).hexdigest(), expected, name)

    def test_verification_disclosure(self):
        v=json.loads((SAMPLES/'sample-quality-check.json').read_text(encoding='utf-8'))
        self.assertFalse(v['final_workflow_rerun'])
        self.assertFalse(v['formal_verified'])
        self.assertTrue(v['analysis_manually_adjusted_for_demo'])

if __name__=='__main__':
    unittest.main()
