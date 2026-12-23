# Engram を導入する

**先に自分だけの記憶の保存先を決める。次にAIの接続を確認し、最後に必要な定期処理を登録する。** この手順は導入を任されたエージェントにも適用する。[English](SETUP.md)

## 変更される設定

| 対象 | 導入時に行うこと |
| --- | --- |
| Codex | 通常は `~/.codex/AGENTS.md` の Engram 区間を追加・更新し、`~/.codex/skills/dreaming` を非公開クローン内のスキルにリンク。検索担当を `~/.codex/agents/engram-search.toml` に配置 |
| Claude Code | 通常は `~/.claude/CLAUDE.md` に同じ区間を追加・更新し、`~/.claude/skills/dreaming` にリンク。検索担当を `~/.claude/agents/engram-search.md` に配置 |
| ローカル設定 | 非公開クローンの `.git/engram/config.json` に、保存先、選択したクライアントの設定フォルダ、導入した検索担当のファイルごとのハッシュ値を記録 |
| GitHub | 公開フォークから導入する場合、自分のアカウントに独立した非公開リポジトリを作成。非公開テンプレートを選んだ場合は既存の保存先を使用 |
| 定期実行 | Codex デスクトップで別途登録。新しいスキルの作成や登録は本人が採用を決めてから行う |

`CODEX_HOME` や `CLAUDE_CONFIG_DIR` があれば、その設定先を使う。[書き込む指示のひな形](install/global.md)は `<!-- engram:begin -->` と `<!-- engram:end -->` の間だけに反映する。再導入時にこの区間を置き換えるため、残したい個別指示は区間外に置く。変更前のファイルは非公開クローンの `.git/engram/backups/` に退避する。モデル、権限、フックは変更しない。

[検索担当の定義](install/engram-search.md)は同じ内容ならそのまま残す。更新できるのは、前回その場所に導入したファイルから変更がない場合だけ。別の同名スキル、別の検索担当、編集済みの定義やリンクを検出したら上書きせずに停止する。競合内容を確認してから再開する。

## 1. 保存先と環境を用意する

1. [Use this template](https://github.com/menma22/Engram/generate) から個人アカウントに **Private** で新規作成してクローンする。または[公開フォーク](https://github.com/menma22/Engram/fork)をクローンする。[公開フォーク](https://docs.github.com/en/pull-requests/reference/forks)には個人の資料を置かない。
2. Python 3.11 以上、Git、[GitHub CLI](https://cli.github.com/) を用意する。`gh auth status` で本人のアカウントを確認する。個人所有で既定ブランチが `main` の非公開リポジトリを使い、PR作成と squash マージに必要な権限を確認する。認証情報を会話に貼らない。
3. クローンのルートで次のコマンドを実行する。定期実行からも使えるPython環境を選ぶ。

```sh
python -m pip install -r requirements.txt
python -B -X utf8 setup_engram.py plan
python -B -X utf8 setup_engram.py preview
```

`plan` は実際に変更する設定ファイルの場所、新規・追記・区間更新の別、スキルと検索担当の既存パスの有無を表示する。`preview` は仮の保存先で定期処理の文面を表示する。どちらも設定と会話履歴を変更しない。見本を定期実行に登録しない。

## 2. AIを接続する

```sh
python -X utf8 setup_engram.py start
```

片方のクライアントだけに導入する場合は `--clients codex` または `--clients claude` を付ける。`plan` と `check` にも同じ指定を使う。保存済みのChatGPT履歴も対象にする場合に限り `start` に `--chatgpt-root "保存先"` を指定する。[対応形式](skills/dreaming/references/collection.md)を確認する。オンラインのChatGPTには接続しない。

公開フォークから導入すると、既定では `~/Engram-private` を作る。同名のリポジトリやフォルダが既にある場合、上書きせず既存の非公開側を確認する。新規に別名を選ぶ場合は `--name` と `--destination` を使う。

**表示された非公開フォルダを新しいセッションで開き直す。** 次の確認でリポジトリ、設定先、リンク、検索担当の定義、定期処理の件数を照合する。

```sh
python -X utf8 setup_engram.py check
python -X utf8 setup_engram.py jobs
```

「engram-search に Engram のプロジェクト一覧を確認させて、出典を教えて」と依頼し、[入口](AGENTS.md)から自分の非公開の一覧を読めるか確かめる。[ユーザーとAIのプロフィール](profiles/README.md)は必要な項目から埋める。未設定でも使える。

長期記憶が必要なときは、通常 `engram-search` を新しい文脈で起動し（Codex は `fork_turns="none"`）、目的と原依頼の必要な部分だけを渡す。担当は[検索手順](skills/dreaming/references/search.md)に従い、結果、原典、疑いと修正候補を返す。記録は変更しないよう指示している。検索に使うシェルにはクライアントの権限設定が適用される。委譲できないときは親が同じ手順で調べる。

## 3. 定期実行を登録する

対象の会話や資料を設定済みのモデルに渡せるか、統合した内容を非公開GitHubに保存してよいかを確認する。初回のDreamは過去にさかのぼる。[対象と除外](skills/dreaming/references/collection.md)と[定期実行の定義](automations/jobs.json)を先に読む。

Codexデスクトップで[登録手順](automations/README.md)に従い、`jobs` が出力した実際の非公開クローンを使う。既存の同じ処理はIDを維持して更新し、足りないものだけを作る。設定後に6件の保存先、指示、モデル、実行時刻と次回予定を照合する。時刻は日本時間。モデルを利用できないときは代替を本人に確認する。手動利用だけの場合はここを省ける。

| 処理 | 時刻 | 結果 |
| --- | --- | --- |
| Dream | 毎日10時・20時 | 記事、AIの教訓、タスク、案件固有の指示とプロフィールを点検して統合 |
| Timeline | 毎日10時 | 前日の日誌を独立して作成 |
| Skill Scout | 毎日11時 | 前回からの会話を基に新規・改善候補を本人に提案。初回は前日11時から |
| [Curate](skills/dreaming/references/curate.md) | 毎日12時 | 意思決定と成功経験を原典と照らし、案件ごとに整理 |
| Weekly | 日曜14時 | 重複、矛盾、古い情報、リンクを点検。[案件と目標のアーカイブ](skills/dreaming/references/archive.md)は提案のみ |
| [Recall](skills/dreaming/references/recall.md) | 隔週日曜13時 | 独立したAIに引き継ぎを試してもらい、根拠と回答を照合 |

Skill Scoutは本人への提案、Recallは評価と報告まで。Recallは登録時に2週おきの指定も確認する。他の4処理は確認後に非公開PRを作成・マージする。会話原本、作業中の下書き、処理位置、InboxはGitの対象外。

## 更新・復旧・解除

- 以前の版を使っている場合、定期実行を一時停止し、旧版の処理を完了する。`.git/engram/` の `dream`・`timeline`・`weekly`・`curate` に `active.json` が残っていないことを確認する。個人の記事と設定を保ち、必要な変更だけを非公開の変更ブランチに取り込む。[既存プロジェクトの更新手順](skills/dreaming/references/projects.md)に沿って不足する項目とフォルダを追加する。PRのマージ後、手元の `main` を同期し、導入時と同じクライアントで `start` と `check` を実行する。定期処理の指示も更新する。
- 設定中に失敗した場合、保存先と既存のスキルを確認してから非公開側で再開する。作業中のデータ、`.git/engram/`、Inboxは保持する。[処理の再開方法](skills/dreaming/references/operations.md)も参照する。
- 解除する場合は定期処理を停止し、各設定ファイルの Engram 専用区間を外す。非公開側を指していることを確かめた `skills/dreaming` のリンクだけを解除する。`engram-search` はこのクローンで導入し、個別に編集していないことを確認してから外す。リンク先のスキル本体は残す。バックアップ復元時は、その後に加えた他の設定を巻き戻さないよう差分を確認する。新しいセッションで確認する。保存先と履歴はそのまま残る。
