"""Create a standalone Japanese HTML report directly from analysis data."""
import argparse, html, json, re
from planning_report import dependency_layers, dependency_diagram, dependency_relations, validate_dependencies, dependency_summary, dependency_table
from business_calendar import schedule_diagram
from pathlib import Path

from report_format import *

GENERATOR_ID = "gap-delivery/render_report.py@6"

def validate_next_actions(data):
    rows=data.get('next_actions') or []; act_ids={a['id'] for a in data.get('actions',[])}; q_ids={q['id'] for q in data.get('questions',[])}
    ids=[a['id'] for a in rows]
    if len(ids)!=len(set(ids)): raise ValueError('Duplicate next action ID')
    by_id={a['id']:a for a in rows};visited=set();visiting=set()
    def visit(i):
        if i not in by_id: raise ValueError('Unknown next action dependency: '+i)
        if i in visiting: raise ValueError('Cyclic next action dependency: '+i)
        if i in visited:return
        visiting.add(i)
        for rel in dependency_relations(by_id[i]):
            if rel['type']=='required' and rel['gate']=='start':visit(rel['predecessor_id'])
        visiting.remove(i);visited.add(i)
    validate_dependencies(rows)
    for a in rows:
        if not a.get('first_step') or not a.get('expected_result'):raise ValueError('Next action needs first step and expected result: '+a['id'])
        if not set(a.get('related_action_ids',[])).issubset(act_ids):raise ValueError('Unknown related action: '+a['id'])
        if not set(a.get('question_ids',[])).issubset(q_ids):raise ValueError('Unknown related question: '+a['id'])
        if a.get('status')=='confirmed' and not a.get('source'):raise ValueError('Confirmed next action needs agreement source: '+a['id'])
        visit(a['id'])
    dialogue=data.get('dialogue') or {}
    if dialogue.get('status')=='completed' and (not dialogue.get('agreed_scope') or not dialogue.get('confirmation_source')):
        raise ValueError('Completed dialogue needs agreed scope and confirmation source')
    return rows

def grouped_questions(questions):
    # Only merge identical business records. Keep every original ID and reference.
    groups = {}
    for q in questions:
        key = json.dumps({k:v for k,v in q.items() if k not in ('id','source_refs')},
                         sort_keys=True, ensure_ascii=False)
        groups.setdefault(key, []).append(q)
    return list(groups.values())


def question_table(questions, selected, detail_attr=''):
    if not questions:
        return '<p>質問の登録はありません。</p>'
    rows = []
    groups = grouped_questions(questions)
    groups.sort(key=lambda group: (group[0].get('status') == 'resolved',
                                   not any(q['id'] in selected for q in group)))
    headers = ['番号・状態','確認したいこと','相談先の候補','判断が必要な理由／回答','関連する変更点']
    common = []
    omit = set()
    for i,key in [(2,'respondent_candidate'),(3,'impact')]:
        if key == 'impact' and any(q.get('status') == 'resolved' for q in questions):
            continue
        value = questions[0].get(key)
        if len(groups)>1 and value and all(q.get(key)==value for q in questions):
            omit.add(i)
            common.append('<p><strong>'+headers[i]+'（共通）　</strong>'+esc(value)+'</p>')
    for group in groups:
        q = group[0]
        resolved = q.get('status') == 'resolved'
        ids = ' '.join('<span class="id" id="'+esc(x['id'])+'">'+esc(x['id'])+'</span>' for x in group)
        refs = ''.join('<strong>'+esc(x['id'])+'</strong>'+sources(x.get('source_refs', [])) for x in group)
        marker = '<br>次の行動に関連' if any(x['id'] in selected for x in group) else ''
        answer = esc(q.get('resolution') if resolved else q.get('impact'))
        if resolved:
            answer += '<p>回答の根拠　'+esc(q.get('resolution_source') or '未記録')+'</p>'
        rows.append([ids+'<br>'+badge(q.get('status','open'))+marker,
                     esc(q.get('question'))+'<details'+detail_attr+'><summary>出典</summary>'+refs+'</details>',
                     esc(q.get('respondent_candidate')), answer, links(q.get('gap_ids') or [])])
    columns = [i for i in range(len(headers)) if i not in omit]
    return ''.join(common)+table([headers[i] for i in columns], [[row[i] for i in columns] for row in rows])


def decisions(data):
    agreed, pending = [], []
    for row in data.get('planning_decisions') or []:
        source = row.get('source')
        confirmed = row.get('status') == 'confirmed' and isinstance(source, str) and source.strip()
        target = agreed if confirmed else pending
        target.append('<li><strong>'+esc(row.get('topic'))+'</strong><br>'+esc(row.get('decision'))+
                      '<small>根拠　'+esc(row.get('source') or '未記録')+'</small></li>')
    dialogue = data.get('dialogue') or {}
    out = ['<section id="decisions"><h2>合意したこと</h2>']
    out.append('<ul>'+''.join(agreed)+'</ul>' if agreed else '<p>根拠を確認できる個別の合意は未記録です。</p>')
    out.append('<h3>提案・確認待ち</h3>')
    if pending:
        out.append('<ul>'+''.join(pending)+'</ul>')
    if dialogue.get('deferred_topics'):
        out.append('<h4>次回に持ち越したこと</h4>'+items(dialogue['deferred_topics']))
    elif not pending:
        out.append('<p>計画上の保留事項は未記録です。</p>')
    return ''.join(out)+'</section>'


def next_action_section(data,rows,detail_attr=''):
    dialogue=data.get('dialogue') or {}
    questions = {q['id']:q for q in data.get('questions', [])}
    actions = {a['id']:a for a in data.get('actions', [])}
    out=['<section id="next-actions"><h2>次に行うこと</h2>']
    if not rows:
        out.append('<p>次の行動は未定です。優先する変更点と相談先を確認してください。</p>')
    if len(rows)>1:
        out.append('<p>表示順は着手順を示しません。各行動の条件を確認してください。</p>')
    for a in rows:
        agreed = a.get('status') == 'confirmed'
        status = '<span class="badge green">行動内容に合意</span>' if agreed else '<span class="badge amber">合意前</span>'
        owner = {'confirmed':'確定','proposed':'候補・未確定','unassigned':'未定','役割候補のみ':'役割候補のみ・未確定',
                 '候補のみ・個人未定':'候補・未確定','役割候補のみ、個人未確定':'役割候補のみ・未確定'}.get(a.get('owner_status'),'未確認')
        out.append('<article class="next-item" id="'+esc(a['id'])+'">'+status+' '+badge(a.get('priority','unknown'))+
                   ' <span class="id">'+esc(a['id'])+'</span><h3>'+esc(a['title'])+'</h3>')
        if dependency_relations(a):
            out.append('<p class="condition">前後関係　'+dependency_summary(a,esc,links)+'</p>')
        out.append('<dl>')
        for name,value in [('最初の一歩',a['first_step']),('相談する相手',a.get('consult_with')),
                           ('実施担当',a.get('owner_candidate','')+'（'+owner+'）' if a.get('owner_candidate') else owner),
                           ('得たい結果',a['expected_result'])]:
            out.append('<dt>'+name+'</dt><dd>'+esc(value or '未確認')+'</dd>')
        out.append('</dl>')
        if a.get('reason'):
            out.append('<p><strong>目的　</strong>'+esc(a['reason'])+'</p>')
        related = [questions[i] for i in a.get('question_ids',[]) if questions[i].get('status')!='resolved']
        if related:
            out.append('<h4>この場で確認すること</h4><ul>')
            for group in grouped_questions(related):
                out.append('<li>'+esc(group[0]['question'])+' '+links([x['id'] for x in group])+'</li>')
            out.append('</ul>')
        out.append('<details'+detail_attr+'><summary>根拠と関連する作業</summary><p>'+esc(a.get('source') or '根拠は未記録')+'</p>')
        for i in a.get('related_action_ids',[]):
            out.append('<p>'+links([i])+' '+esc(actions[i].get('title'))+'</p>')
        out.append('<p>関連する質問　'+links(a.get('question_ids',[]))+'</p></details></article>')
    return ''.join(out)+'</section>'


def next_dependencies(rows):
    if not any(dependency_relations(a) for a in rows):
        return ''
    out=['<section id="next-dependencies">']
    next_graph=dependency_diagram(rows,esc,natural,label)
    for old,new in [('dep-title','next-dep-title'),('dep-desc','next-dep-desc'),('dep-arrow','next-dep-arrow'),('data-action','data-next-action'),('data-from','data-next-from'),('data-to','data-next-to')]:
        next_graph=next_graph.replace(old,new)
    next_graph=next_graph.replace('対応の依存関係','次の行動の前後関係')
    out.append('<h2>次の行動の前後関係</h2><p>着手前の必須条件と、確定・実施前までに必要な条件を区別します。任意の確認を後回しにする場合は、制約を確認してください。</p>'+next_graph)
    out.append(dependency_table(rows,esc,links,table))
    return ''.join(out)+'</section>'


def dialogue_notes(dialogue):
    out=['<h3>対話で確認した範囲</h3><p>'+badge(dialogue.get('status','in_progress'))+'</p>',
         '<p>'+esc(dialogue.get('agreed_scope') or '未確認')+'</p><p>'+esc(dialogue.get('summary') or '')+'</p>']
    if dialogue.get('confirmation_source'):out.append('<p class="muted">整理内容を確認した根拠: '+esc(dialogue['confirmation_source'])+'</p>')
    if isinstance(dialogue.get('final_confirmation'),dict):
        confirmation=dialogue['final_confirmation']
        out.append('<p class="muted">最終整理への了承を求めた質問: '+esc(confirmation.get('prompt',''))+'</p><p class="muted">その回答: '+esc(confirmation.get('response',''))+'</p>')
    return ''.join(out)

def readiness_badge(status):
    # Task readiness and analysis progress do not establish rollout approval.
    if status == 'blocked':
        return badge('blocked')
    return badge({'ready_for_validation':'検証準備済み・開始は別途判断',
                  'ready_for_transition':'移行準備済み・開始は別途判断',
                  'unknown':'未確認'}.get(str(status), '別途判断'))


def render(data):
    next_actions=validate_next_actions(data); full_view=data.get('report_view')=='full'; detail_attr=' open' if full_view else ''
    gaps=data.get('gaps',[]);actions=data.get('actions',[]);questions=data.get('questions',[])
    validate_dependencies(actions)
    pending=[q for q in questions if q.get('status')!='resolved'];resolved=[q for q in questions if q.get('status')=='resolved']
    readiness=data.get('readiness',{});coverage=data.get('coverage',{})
    title=data.get('title') or data.get('process_name') or '業務改善に向けた差分と実施計画'
    out=['<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="generator" content="'+GENERATOR_ID+'"><title>'+esc(title)+'</title><style>'+CSS+'</style></head><body><main>']
    out.append('<fieldset class="display-mode" id="appearance"><legend>配色</legend><label><input id="theme-auto" type="radio" name="theme" checked> 自動</label><label><input id="theme-light" type="radio" name="theme"> ライト</label><label><input id="theme-dark" type="radio" name="theme"> ダーク</label></fieldset>')
    out.append('<header id="overview"><div><p>業務改善レポート　／　変更点と実施計画</p><h1>'+esc(title)+'</h1></div>'+
               '<div>'+badge(data.get('status','unknown'))+' <span>業務開始　'+readiness_badge(readiness.get('status','unknown'))+'</span></div></header>')
    sections=[('next-actions','次の行動'),('decisions','合意と保留'),('questions','質問'),('gaps','変更点'),('actions','実施項目'),
              ('roadmap','順序と日程'),('analysis-context','分析範囲'),('evidence','根拠'),('identifier-guide','用語')]
    out.append('<nav aria-label="レポート内の移動">'+''.join('<a href="#'+k+'">'+v+'</a>' for k,v in sections)+'</nav>')
    out.append('<div class="brief">'+next_action_section(data,next_actions,detail_attr)+decisions(data)+'</div>')
    intro = ''.join(out)
    out = [next_dependencies(next_actions)]
    out.append('<aside class="callout"><strong>業務開始の判断</strong><p>'+esc(readiness.get('reason') or '準備状況は未確認です。')+
               '</p>分析や行動への合意だけでは、作業の完了や本番移行の承認を示しません。</aside>')
    out.append('<div class="counts">')
    for target,name,n in [('gaps','変更点',len(gaps)),('actions','実施項目',len(actions)),
                          ('questions','未解決の論点',len(grouped_questions(pending))),('questions','回答済みの論点',len(grouped_questions(resolved)))]:
        out.append('<a href="#'+target+'">'+name+' <b>'+str(n)+'</b> 件</a>')
    out.append('</div>')
    selected = {i for a in next_actions for i in a.get('question_ids',[])}
    out.append('<section id="questions"><h2>確認すること</h2><p>分析データの質問 '+str(len(questions))+
               ' 件を '+str(len(grouped_questions(questions)))+' 件に整理しました。同じ内容・状態・相談先などを持つ質問は番号を併記し、次の行動に関連する未解決の質問を先に示します。</p>'+
               question_table(questions,selected,detail_attr)+'</section>')
    critical = [g for g in gaps if g.get('priority')=='critical']
    if critical:
        out.append('<section><h2>最優先の変更点</h2><div class="cards">')
    for g in critical:
        out+=['<article class="card critical">'+badge(g.get('priority'))+'<h3><a href="#'+esc(g['id'])+'">'+esc(g['title'])+'</a></h3><p>'+esc(g.get('delta'))+'</p><p class="muted">'+esc(g['id'])+'</p></article>']
    if critical:
        out.append('</div></section>')
    out+=['<section id="gaps"><h2>現在から、どのように変わるか</h2><p class="muted">全体を比較したあと、各項目を開くと必要な対応・確認方法・根拠を読めます。</p>']
    out+=[table(['変更点・優先度','現在の業務','変更後の業務','必要な対応'],[[links([g['id']])+'<p><strong>'+esc(g['title'])+'</strong></p>'+badge(g.get('priority')),esc(g.get('as_is')),esc(g.get('to_be')),esc(g.get('delta'))] for g in gaps])]
    for g in gaps:
        out+=['<details'+detail_attr+' id="'+esc(g['id'])+'"><summary>'+esc(g['id'])+'　'+esc(g['title'])+'</summary><div class="compare"><div><strong>現在の業務</strong><p>'+esc(g.get('as_is'))+'</p></div><div><strong>変更後の業務</strong><p>'+esc(g.get('to_be'))+'</p></div></div><h4>必要な対応</h4><p>'+esc(g.get('delta'))+'</p><h4>優先度の理由</h4><p>'+esc(g.get('priority_reason'))+'</p>'+gap_decision_context(g)+'<h4>完了を確認する条件</h4>'+items(g.get('acceptance_criteria',[]))+'<p>関連する対応: '+links(g.get('action_ids',[]))+'</p><p>関連する質問: '+links(g.get('question_ids',[]))+'</p><h4>根拠資料</h4>'+sources(g.get('source_refs',[]))+'</details>']
    out+=['</section><section id="actions"><h2>実施することと、着手条件</h2><p>ACTはGapを埋めるために必要な対応の全体です。直近の一歩であるNAとの関連は「次に行うこと」の「根拠と関連する作業」で確認できます。</p>']
    out+=[table(['対応・優先度','担当候補と状態','前後関係・必要な段階','作成・確認するもの'],[[links([a['id']])+'<p><strong>'+esc(a['title'])+'</strong></p>'+badge(a.get('priority')),esc(a.get('owner_candidate'))+'<p class="muted">'+label(a.get('owner_status','unknown'))+'</p>'+badge(a.get('start_status','unknown')),dependency_summary(a,esc,links),items(a.get('deliverables') if a.get('deliverables') is not None else a.get('deliverable'))] for a in actions])]
    for a in actions: out+=['<details'+detail_attr+' id="'+esc(a['id'])+'"><summary>'+esc(a['id'])+'　'+esc(a['title'])+'</summary><h4>着手するための条件</h4>'+items(a.get('entry_conditions',[]))+'<h4>完了を確認する条件</h4>'+items(a.get('acceptance_criteria',[]))+'<p>関連する変更点: '+links(a.get('gap_ids',[]))+'</p></details>']
    out+=['</section><section id="roadmap"><h2>進める順序と日程</h2><p class="muted">優先度は重要さです。着手、確定、実施で必要な条件は異なります。下の段階図と実行順は検討の目安で、一律に前段階のすべての完了を待つ意味ではありません。</p><div class="flow" aria-label="段階の全体像">']
    phases=data.get('roadmap',[])
    for i,p in enumerate(phases,1):
        if i>1: out.append('<span class="next" aria-hidden="true">→</span>')
        out.append('<article><small>段階 '+str(i)+'</small><strong>'+esc(re.sub(r'^\d+[.．]\s*','',p.get('phase',p.get('title',''))))+'</strong><p>'+links(p.get('action_ids',[]))+'</p></article>')
    out+=['</div><p class="muted">上図は全体像です。各段階で先に進められる範囲と必須条件は、次の図と表で確認してください。同じ担当が重なる場合は調整が必要です。</p><details'+detail_attr+'><summary>すべての対応の依存関係を図で見る</summary><p>この図はACTの対応全体の前後関係です。直近の一歩よりも広い範囲を扱います。<a href="#identifier-guide">番号と前後関係の説明</a>も確認してください。</p>'+dependency_diagram(actions,esc,natural,label)+dependency_table(actions,esc,links,table)+'</details>']
    if any(a.get('duration_business_days') is not None or a.get('estimate_source') for a in actions):
        out.append('<h3>作業ごとの見積</h3>'+table(['対応','所要日数（営業日）','見積の根拠'],[[links([a['id']]),esc(a.get('duration_business_days') if a.get('duration_business_days') is not None else '未定'),esc(a.get('estimate_source') or '見積・回答を確認してから設定')] for a in actions]))
    out.append(schedule_diagram(data,actions,esc,label,links,table))
    sequence=data.get('execution_sequence') or []
    if sequence: out.append('<h3>対話で整理した実行順</h3>'+table(['順序','作業のまとまり','対応','理由・着手条件'],[[esc(p.get('order')),esc(p.get('name'))+'<br>'+badge(p.get('status','proposed')),links(p.get('action_ids',[])),esc(p.get('reason'))] for p in sequence]))
    out.append('<h3>段階ごとの着手・完了条件</h3><div class="steps">')
    for i,p in enumerate(data.get('roadmap',[]),1): out+=['<article class="step"><span class="number">段階 '+str(i)+'</span><h3>'+esc(re.sub(r'^\d+[.．]\s*','',p.get('phase',p.get('title',''))))+'</h3><h4>始める条件</h4>'+items(p.get('start_condition', p.get('entry_conditions', [])))+'<h4>次へ進む条件</h4>'+items(p.get('transition_condition', p.get('exit_conditions', [])))+'<p>'+links(p.get('action_ids',[]))+'</p></article>']
    out.extend(['</div></section>',analysis_context_section(data),identifier_guide(data)])
    out+=['<section id="evidence"><h2>使用した資料と、確認した範囲</h2>']
    out.append('<p class="meta">分析ID　'+esc(data.get('analysis_id'))+'　版　'+esc(data.get('analysis_version'))+'</p>')
    out.append(dialogue_notes(data.get('dialogue') or {}))
    out+=[table(['資料','版','読み取った範囲'],[[esc(s.get('file')),esc(s.get('version',s.get('process_version',s.get('analysis_version','記載なし')))),esc(s.get('read_range',s.get('read_status','未確認')))] for s in data.get('source_manifest',[])])]
    out+=['<h3>分析で確認したこと</h3>'+items(data.get('verification',{}).get('performed',[]))+'<h3>まだ実施していない確認</h3>'+items(data.get('verification',{}).get('not_performed',[]))+'<h3>利用上の留意点</h3>'+items(data.get('verification',{}).get('limitations',[]))+'</section><footer>必要な判断と実施内容を検討するための資料です。担当者の確定や業務開始の承認は、関係者で確認してください。<a class="back" href="#overview">先頭へ ↑</a></footer></main></body></html>']
    back = '<a class="back" href="#overview">先頭へ ↑</a>'
    return intro + ''.join(out).replace('</section>',back+'</section>')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--analysis',required=True);p.add_argument('--output',required=True);p.add_argument('--title');a=p.parse_args()
    data=json.loads(Path(a.analysis).read_text(encoding='utf-8-sig'))
    if a.title: data['title']=a.title
    Path(a.output).write_text(render(data),encoding='utf-8')
