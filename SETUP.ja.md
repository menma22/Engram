# Engram を導入する

**先に自分だけの記憶の保存先を決める。次にAIの接続を確認し、最後に必要な定期処理を登録する。** この手順は導入を任されたエージェントにも適用する。[English](SETUP.md)

## 変更される設定

| 対象 | 導入時に行うこと |
| --- | --- |
| Codex | 通常は `~/.codex/AGENTS.md` の Engram 区間を追加・更新し、`~/.codex/skills/dreaming` を非公開クローン内のスキルにリンク |
| Claude Code | 通常は `~/.claude/CLAUDE.md` に同じ区間を追加・更新し、`~/.claude/skills/dreaming` にリンク |
| ローカル設定 | 非公開クローンの `.git/engram/config.json` に、保存先と選択したクライアントの設定フォルダを記録 |
| GitHub | 公開フォークから導入する場合、自分のアカウントに独立した非公開リポジトリを作成。非公開テンプレートを選んだ場合は既存の保存先を使用 |
| 定期実行 | Codex デスクトップで別途登録。新しいスキルの作成や登録は本人が採用を決めてから行う |

`CODEX_HOME` や `CLAUDE_CONFIG_DIR` があれば、その設定先を使う。[書き込む指示のひな形](install/global.md)は `<!-- engram:begin -->` と `<!-- engram:end -->` の間だけに反映する。既存ファイルは非公開クローンの `.git/engram/backups/` に退避する。別の同名スキルがあれば上書きせずに停止する。モデル、権限、フックは変更しない。既に専用区間を自分で編集している場合は、再導入の前に差分を確認する。

## 1. 保存先と環境を用意する

1. [Use this template](https://github.com/menma22/Engram/generate) から個人アカウントに **Private** で新規作成してクローンする。または[公開フォーク](https://github.com/menma22/Engram/fork)をクローンする。[公開フォーク](https://docs.github.com/en/pull-requests/reference/forks)には個人の資料を置かない。
2. Python 3.11 以上、Git、[GitHub CLI](https://cli.github.com/) を用意する。`gh auth status` で本人のアカウントを確認する。個人所有で既定ブランチが `main` の非公開リポジトリを使い、PR作成と squash マージに必要な権限を確認する。認証情報を会話に貼らない。
3. クローンのルートで次のコマンドを実行する。定期実行からも使えるPython環境を選ぶ。

```sh
python -m pip install -r requirements.txt
python -B -X utf8 setup_engram.py plan
python -B -X utf8 setup_engram.py preview
```

`plan` は実際に変更する設定ファイルの場所、新規・追記・区間更新の別、スキルの既存パスの有無を表示する。`preview` は仮の保存先で定期処理の文面を表示する。どちらも設定と会話履歴を変更しない。見本を定期実行に登録しない。

## 2. AIを接続する

```sh
python -X utf8 setup_engram.py start
```

片方のクライアントだけに導入する場合は `--clients codex` または `--clients claude` を付ける。`plan` と `check` にも同じ指定を使う。保存済みのChatGPT履歴も対象にする場合に限り `start` に `--chatgpt-root "保存先"` を指定する。[対応形式](skills/dreaming/references/collection.md)を確認する。オンラインのChatGPTには接続しない。

公開フォークから導入すると、既定では `~/Engram-private` を作る。同名のリポジトリやフォルダが既にある場合、上書きせず既存の非公開側を確認する。新規に別名を選ぶ場合は `--name` と `--destination` を使う。

**表示された非公開フォルダを新しいセッションで開き直す。** 次の確認でリポジトリ、設定先、リンク、定期処理の件数を照合する。

```sh
python -X utf8 setup_engram.py check
python -X utf8 setup_engram.py jobs
```

「Engram のプロジェクト一覧を見せて」と依頼し、[入口](AGENTS.md)から自分の非公開の一覧を読めるか確かめる。[ユーザーとAIのプロフィール](profiles/README.md)は必要な項目から埋める。未設定でも使える。

## 3. 定期実行を登録する

対象の会話や資料を設定済みのモデルに渡せるか、統合した内容を非公開GitHubに保存してよいかを確認する。初回のDreamは過去にさかのぼる。[対象と除外](skills/dreaming/references/collection.md)と[定期実行の定義](automations/jobs.json)を先に読む。

Codexデスクトップで[登録手順](automations/README.md)に従い、`jobs` が出力した実際の非公開クローンを使う。既存の同じ処理はIDを維持して更新し、足りないものだけを作る。設定後に各処理の保存先、指示、モデル、実行時刻と次回予定を照合する。時刻は日本時間。モデルを利用できないときは代替を本人に確認する。手動利用だけの場合はここを省ける。

| 処理 | 時刻 | 結果 |
| --- | --- | --- |
| Dream | 毎日10時・20時 | 記事、AIの教訓、タスク、案件固有の指示とプロフィールを点検して統合 |
| Timeline | 毎日10時 | 前日の日誌を独立して作成 |
| Skill Scout | 毎日11時 | 前回からの会話を基に新規・改善候補を本人に提案。初回は前日11時から |
| Weekly | 日曜14時 | 重複、矛盾、古い情報、リンクを点検。[案件と目標のアーカイブ](skills/dreaming/references/archive.md)は提案のみ |
| [Recall](skills/dreaming/references/recall.md) | 隔週日曜13時 | 独立したAIに引き継ぎを試してもらい、根拠と回答を照合 |

Skill Scoutは本人への提案、Recallは評価と報告まで。Recallは登録時に2週おきの指定も確認する。他の3処理は確認後に非公開PRを作成・マージする。会話原本、作業中の下書き、処理位置、InboxはGitの対象外。

## 更新・復旧・解除

- 以前の版を使っている場合、定期実行を一時停止し、旧版の処理を完了する。`.git/engram/` の `dream`・`timeline`・`weekly` に `active.json` が残っていないことを確認する。個人の記事と設定を保ち、必要な変更だけを非公開の変更ブランチに取り込む。[既存プロジェクトの更新手順](skills/dreaming/references/projects.md)に沿って指示欄、教訓、案件別の skills/work と skills/tools を追加する。PRのマージ後、手元の `main` を同期し、導入時と同じクライアントで `start` と `check` を実行する。定期処理の指示も更新する。
- 設定中に失敗した場合、保存先と既存のスキルを確認してから非公開側で再開する。作業中のデータ、`.git/engram/`、Inboxは保持する。[処理の再開方法](skills/dreaming/references/operations.md)も参照する。
- 解除する場合は定期処理を停止し、各設定ファイルの Engram 専用区間を外す。非公開側を指していることを確かめた `skills/dreaming` のリンクだけを解除する。リンク先のスキル本体は残す。バックアップ復元時は、その後に加えた他の設定を巻き戻さないよう差分を確認する。新しいセッションで確認する。保存先と履歴はそのまま残る。
