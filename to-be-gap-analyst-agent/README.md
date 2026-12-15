# To-Be Gap Analyst Agent

Microsoft 365 Copilotで、**現在の業務（As-Is）と採用済みの改善後業務（To-Be）を比較し、変更点から次の行動を決める**Agentです。

## 何ができる？

単なる差分一覧にとどまらず、業務・システム・データ・人とスキル・役割・ルール・管理・測定の観点からGapを整理します。利用者と対話し、優先するNext Action、最初の一歩、相談する役割、判断の前後関係を具体化してレポートにまとめます。

## 使い方

1. [ルートREADMEの導入手順](../README.md#利用を開始する方法)に従い、[To-Be Gap Analyst Agent ZIP](../To-Be%20Gap%20Analyst%20Agent.zip)を導入するか、[Instructions](./agent-instructions.md)と5つのSkillをAgent Builderに登録します。
2. BPM/BPRで作成した**主要4ファイル**（下表）を渡して、As-IsとTo-BeのGap分析を依頼します。
3. Agentが提示するGap・優先候補・Next Actionを確認し、重視する成果や今回の範囲、最初に取る行動を対話で整理します。
4. 今回の行動整理に合意すると、正式レポートの作成・検証へ進みます。日程は希望する場合だけ追加します。
5. 生成されたレポートと検証結果を確認します。確認事項や実施条件が残っていても、次の行動を決めた段階で対話を完了できます。

### HTMLの読み方

最初に「次に行うこと」と「合意したこと」を照らし合わせ、担当や条件に未確認の点がないか確認します。配色は右上の「自動」「ライト」「ダーク」で切り替えられます。

前後関係がある場合は、行動一覧の下にある図と条件表で、どこまで先に進められるかを確認します。線が交差する場合は到着先ごとに分けて表示します。同じ番号は同じ行動を指すため、重複して実施する必要はありません。狭い画面では、表の各行が項目名付きの縦表示に切り替わります。

### 最初の依頼例

```text
次の4ファイルをもとに、As-IsとTo-BeのGapを分析してください。
- process.yaml
- to-be-process.yaml
- improvement-analysis.yaml
- improvement-decisions.yaml

重要な変更点と、まず誰と何を確認・決定・準備すべきかを整理したいです。
```

BPRの引き継ぎ用ZIPを受け取った場合は、展開した3ファイルにBPMの原本を加えて渡します。改善分析の `analysis_id` と採否記録の `source_analysis_id` が一致することを確認してください。同じファイル名で別の版がある場合は特に注意が必要です。

4ファイルを個別に渡せない場合は、`gap-delivery` の `gap_workflow.py prepare` で作成した原文パック（`source-pack.txt`）も使用できます。案件ごとにファイル名を区別し、内容は変更せず、添付の原文パックだけを使うよう依頼してください。

## 入力と成果物

| 入力ファイル | 内容 |
|---|---|
| BPMの `process.yaml` | 現在の業務（As-Is） |
| BPRの `to-be-process.yaml` | 改善後の業務（To-Be） |
| BPRの `improvement-analysis.yaml` | 改善案・根拠・未確認事項 |
| BPRの `improvement-decisions.yaml` | 改善案の採否・条件 |

**主な成果物：** `gap-analysis.json`、`gap-register.csv`、詳細レポート（Markdown・HTML）、実行ロードマップ、依存関係図、検証結果、成果物ZIP。

As-Isがない場合の比較は暫定扱いです。また、レポートが完成しても**業務の実装・受入・本番移行が完了したことにはなりません**。

## 処理の流れ

1. 原本を索引化し、改善採否・質問・参加者・Task・Flowの対応を準備
2. As-Is / To-Beの意味の差分と影響を分析
3. 優先するNext Action・依存関係・持ち越す確認事項を対話で整理
4. 了承後、原本との照合・品質検証を行い、正式成果物を一括生成

正式生成は登録済み `gap-delivery/scripts/gap_workflow.py` を使います。検証に失敗した成果物は正式版として提供しません。Agent Builder上でのすべての自動実行を保証するものではないため、プレビューでの検証が必要です。

## 構成ファイル

| ファイル / フォルダー | 役割 |
|---|---|
| [agent-instructions.md](./agent-instructions.md) | Agent全体のInstructions |
| [bpr-gap-analysis](./bpr-gap-analysis/) | As-Is / To-Beと原本の照合、Gap分析 |
| [gap-planning](./gap-planning/) | 優先度、次の行動、実行順の整理 |
| [gap-business-calendar](./gap-business-calendar/) | 希望された日本の営業日日程 |
| [gap-delivery](./gap-delivery/) | 原本準備、検証、レポートとZIP生成 |
| [gap-report-format](./gap-report-format/) | レポート形式と表示処理 |
| [REBUILD_NOTES_v3.md](./REBUILD_NOTES_v3.md) | v3の変更内容とローカル検証の記録 |
| [sample-outputs](./sample-outputs/) | 架空の経費精算業務によるGap分析サンプル（HTML・JSON・CSV・Markdown・ロードマップ） |

各Skillの詳細はフォルダー内の `SKILL.md` と同梱コードを参照してください。

## 開発者向け：CLIによる検証

Windows と Linux で同じ入力ファイルを照合できるよう、`source-pack.txt` と `source-index.json` の改行を LF に統一しています。原本ファイルの SHA-256 は変換前のバイト列から計算し、パック内に記録します。旧版で Windows 上の作業を開始した場合は、元の作業を残して別の出力先で `prepare` をやり直し、新しいテンプレートに分析内容を反映してください。

このフォルダーで `python -m unittest discover -s tests` を実行すると回帰テストが動きます。PyYAML がある環境では、公開 YAML 4 件と編集済みの架空の分析例を使って `prepare` から `final` まで検証します。テストは分析例に記載された了承内容の真偽や、Copilot 上の対話を検証するものではありません。

Agent BuilderへのSkill登録にはCLI操作は不要です。以下はローカルでワークフローを確認する際の例です（Pythonと4つのYAML原本を用意してください）。

```bash
python gap-delivery/scripts/gap_workflow.py prepare \
  --source process.yaml \
  --source to-be-process.yaml \
  --source improvement-analysis.yaml \
  --source improvement-decisions.yaml \
  --output-dir ./work

# work/gap-analysis.template.jsonを分析・対話結果で更新し、
# 検証対象のwork/gap-analysis.jsonを作成してから実行します。
python gap-delivery/scripts/gap_workflow.py final \
  --analysis ./work/gap-analysis.json \
  --pack ./work/source-pack.txt \
  --preparation ./work/workflow-preparation.json \
  --output-dir ./work/delivery \
  --report-view preserve \
  --zip ./work/gap-analysis-final.zip
```

標準の `preserve` は分析データの表示設定を引き継ぎます。すべての詳細を開いて印刷する場合は `--report-view full` を指定してください。

検証が不合格の場合は、実際のエラーに基づいて原本・分析データの不整合を修正してください。独自の生成コードで検証を回避しないでください。

## 注意事項

根拠のない効果・見積・責任者を作らず、未確認事項は明示します。利用者が入力した業務内容はレポートにも含まれるため、顧客資料・個人情報をPublicリポジトリへPushしないでください。導入条件は[ルートREADME](../README.md)を参照してください。
