"""Regression for curated public Gap Analyst example and Markdown output."""
import hashlib
import importlib.util
import json
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = AGENT_ROOT / 'gap-delivery' / 'scripts'
SAMPLES = AGENT_ROOT / 'sample-outputs'
sys.path.insert(0, str(SCRIPTS))
from generate_delivery import _validate_quality, _write_markdown_report, _verify_outputs, _write_csv, _write_roadmap
from render_report import render, grouped_questions
from copy import deepcopy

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

    def test_task_and_analysis_states_never_authorize_rollout(self):
        for state in ('ready', 'analysis_complete', 'unknown', 'ready_for_validation', 'ready_for_transition'):
            with self.subTest(state=state):
                page = render(dict(self.data, readiness={'status':state, 'reason':'本番移行は未承認'}))
                header = page.split('業務開始　', 1)[1].split('</header>', 1)[0]
                self.assertNotIn('着手可能', header)
                self.assertNotIn('分析の整理が完了', header)
                self.assertIn('未確認' if state == 'unknown' else '別途判断', header)
                self.assertIn('本番移行は未承認', page)

    def test_decision_and_action_order(self):
        report = render(self.data)
        self.assertLess(report.index('id="next-actions"'),report.index('id="questions"'))
        self.assertLess(report.index('id="decisions"'),report.index('id="gaps"'))
        self.assertIn('行動内容に合意',report)
        self.assertIn('<dt>実施担当</dt><dd>候補・未確定</dd>',report)
        self.assertNotIn('id="next-dependencies"',report)
        self.assertLess(report.index('id="appearance"'),report.index('<header'))
        self.assertNotIn('min-width:820px', report)
        data = deepcopy(self.data)
        rows = data['next_actions']
        rows.append(dict(rows[0], id='NA-002', owner_status='役割候補のみ', depends_on=[rows[0]['id']]))
        connected = render(data)
        self.assertIn('役割候補のみ・未確定', connected)
        self.assertEqual(connected.count('id="'+rows[0]['id']+'"'), 1)
        self.assertLess(connected.index('id="decisions"'),connected.index('id="next-dependencies"'))
        self.assertLess(connected.index('id="next-dependencies"'),connected.index('必須条件と、後回しにした場合の制約'))
        self.assertNotIn('作業ごとの見積</h3>',report)
        self.assertIn('<details open id="GAP-001"',render(dict(self.data,report_view='full')))
        self.assertIn('<details id="GAP-001"',report)

    def test_detail_modes_and_navigation(self):
        summary = render(self.data)
        full = render(dict(self.data, report_view='full'))
        for title in ('出典', '根拠と関連する作業'):
            self.assertIn(f'<details><summary>{title}</summary>', summary)
            self.assertIn(f'<details open><summary>{title}</summary>', full)
        self.assertEqual(full.count('<details'), full.count('<details open'))
        intro, body = summary.split('<section id="questions">')
        self.assertNotIn('先頭へ ↑', intro)
        self.assertIn('先頭へ ↑', body)

    def test_question_count_includes_analysis_only_questions(self):
        data = deepcopy(self.data)
        data['coverage']['source_question_lineage'] = []
        data['questions'] = data['questions'][:1]
        data['next_actions'][0]['question_ids'] = []
        page = render(data)
        self.assertIn('分析データの質問 1 件', page)
        self.assertNotIn('原本の質問 1 件', page)

    def test_shared_report_sources_and_instruction_limit(self):
        for script, skills in [('planning_report.py', ('gap-planning', 'gap-business-calendar')),
                               ('report_format.py', ('gap-report-format',))]:
            for skill in skills:
                self.assertEqual((SCRIPTS/script).read_bytes(), (AGENT_ROOT/skill/'scripts'/script).read_bytes())
        self.assertLessEqual(len((AGENT_ROOT/'agent-instructions.md').read_text(encoding='utf-8')), 8000)

    def test_question_grouping_preserves_differences(self):
        questions = self.data['questions']
        self.assertEqual(len(grouped_questions(questions)),27)
        q = questions[0]
        for key in ('status','impact','gap_ids','resolution','respondent_candidate'):
            self.assertEqual(len(grouped_questions([q,dict(q,**{key:'different'})])),2)
        report = render(self.data)
        for row in questions:
            self.assertEqual(report.count('id="'+row['id']+'"'),1)
        self.assertLess(report.index('id="Q-013"'),report.index('id="Q-001"'))

    def test_missing_agreement_and_empty_questions(self):
        data = deepcopy(self.data)
        data['planning_decisions']=[dict(topic='検討中',decision='<案>',status='confirmed',source=None)]
        data['questions']=[]
        data['next_actions'][0]['question_ids']=[]
        report=render(data)
        self.assertIn('個別の合意は未記録',report)
        self.assertIn('質問の登録はありません',report)
        self.assertIn('&lt;案&gt;',report)
        self.assertNotIn('<案>',report)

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
        self.assertTrue(v['final_workflow_rerun'])
        self.assertTrue(v['formal_verified'])
        self.assertTrue(v['analysis_manually_adjusted_for_demo'])

    @unittest.skipUnless(importlib.util.find_spec('yaml'), 'Sample metadata requires PyYAML')
    def test_public_sources_to_final(self):
        # Replay the curated example without rewriting its provenance or approvals.
        repo = AGENT_ROOT.parent
        cli = [sys.executable, '-B', str(SCRIPTS / 'gap_workflow.py')]
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            prep = root / 'prep'
            out = root / 'out'
            args = ['prepare', '--output-dir', str(prep)]
            for name in self.data['workflow']['prepared_from_files']:
                agent = 'bpm-agent' if name == 'process.yaml' else 'bpr-agent'
                args.extend(['--source', str(repo / agent / 'sample-outputs' / name)])
            subprocess.run(cli + args, check=True, stdout=subprocess.DEVNULL)
            subprocess.run(cli + [
                'final', '--pack', str(prep / 'source-pack.txt'),
                '--preparation', str(prep / 'workflow-preparation.json'),
                '--analysis', str(SAMPLES / 'gap-analysis.json'),
                '--output-dir', str(out), '--zip', str(root / 'report.zip')
            ], check=True, stdout=subprocess.DEVNULL)
            manifest = json.loads((out / 'verification-manifest.json').read_text(encoding='utf-8'))
            self.assertTrue(manifest['formal_verified'])
            self.assertEqual(manifest['overall_status'], 'pass')

if __name__=='__main__':
    unittest.main()
