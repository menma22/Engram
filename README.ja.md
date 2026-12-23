<p align="center">
  <img src="docs/engram.png" width="100%" alt="Engram — 神経の発光がデジタル信号へと変わる横顔">
</p>

<h3 align="center">Codex と Claude Code で共有する長期記憶</h3>
<p align="center">会話が終わっても、あのときなぜそう決めたかを、元の発言までたどれる。</p>

<p align="center">
  <a href="#使い始める">導入</a> &nbsp; · &nbsp;
  <a href="project-list.md">プロジェクト</a> &nbsp; · &nbsp;
  <a href="timeline/README.md">日誌</a> &nbsp; · &nbsp;
  <a href="skills/dreaming/SKILL.md">スキル</a> &nbsp; · &nbsp;
  <a href="README.md">English</a>
</p>

---

> **「招待リンクを24時間で失効させるって、どうして決めたんだっけ？」**
>
> 「試験導入先では受付の端末を交代で使っていたから、次の担当者が使う前にリンクを失効させたかった。決まったのは試験導入中の扱いだけで、本番の期限は未決だよ」

これは、Engram が支えたい会話の例です。結論だけを覚えていると、試験導入中の判断がいつの間にか本番の仕様になってしまいます。そこで、**誰が何を決めたか、理由は何か、どこまで適用できるか**を、元の発言や資料と一緒にたどれるようにします。

## 使い始める

[フォーク](https://github.com/menma22/Engram/fork)して手元にクローンするか、[テンプレートから非公開リポジトリを作成](https://github.com/menma22/Engram/generate)してクローンします。Python 3.11 以降、Git、ログイン済みの [GitHub CLI](https://cli.github.com/) が必要です。

[AIの設定変更と元に戻す方法](SETUP.ja.md)を確認します。`python -B -X utf8 setup_engram.py plan` で、設定を変えずに対象のファイルを調べられます。クローンを Codex デスクトップアプリで開き、次のように依頼します。

```text
SETUP.md に従って Engram を Codex と Claude Code に導入して。
記憶は自分の非公開リポジトリに保存する。automations/README.md に従って
定期実行6件を Codex に登録し、保存先と次回の実行時刻を確認して。
```

手動で導入する場合はリポジトリのルートで実行します。

```sh
python -m pip install -r requirements.txt
python -X utf8 setup_engram.py start
```

[公開フォークは公開のままです](https://docs.github.com/en/pull-requests/reference/forks)。公開フォークで開始すると、本人の非公開リポジトリと手元の `~/Engram-private` を新たに作ります。非公開テンプレートから作った場合は、そのクローンを使います。以降は**非公開のクローンだけに個人の資料を置いてください**。

セットアップは共通スキルを両方のクライアントに登録し、グローバル指示の Engram 専用部分を更新します。一方だけなら `--clients codex` または `--clients claude` を指定します。上の2コマンドの後に、[定期実行の登録](automations/README.md)を Codex で別途行います。手動運用もできます。

**表示された非公開フォルダを新しいセッションで開き直し**、`python -X utf8 setup_engram.py check` を実行します。片方だけの場合は同じ `--clients` を付けます。収集対象は導入時に指定したプロファイルです。確認後に「Engram のプロジェクト一覧を見せて」と頼むと、接続を試せます。

## 記憶を読む、預ける、整理する

1. 過去の経緯が必要なとき、AIは[入口](AGENTS.md)から[プロジェクト一覧](project-list.md)や[日誌](timeline/README.md)を調べます。手元の情報で答えられれば、そのまま作業を進めます。
2. 後で使いたい資料は [Inbox](inbox/README.md) へ案件別にコピーします。PDFや画像などの原資料には、内容と関係を説明する記事を作ります。
3. 記憶を整理する担当が下書き、関連付け、原本との照合を行います。別の担当が変更内容と共有範囲を確認した後、非公開のPRにまとめてマージします。同期を確認してから処理済みの位置を進めます。

| 担当 | 実行時刻（日本時間） | 残すもの |
| --- | --- | --- |
| Dream | 毎日10時・20時 | 未処理の会話と資料から作る記事、人とAIのタスク |
| Timeline | 毎日10時 | 前日分の日誌と変更ファイルへのリンク。Dream とは独立して作成 |
| Skill Scout | 毎日11時 | 繰り返しや試行錯誤に再現価値がある仕事と補助手順を選び、既存の改善案と新規案を本人に提示 |
| [Curate](skills/dreaming/references/curate.md) | 毎日12時 | 意思決定と成功経験を別々の担当が確認し、一件一記事で整理 |
| Weekly | 日曜14時 | 重複や矛盾、古くなった情報、タグの揺れ、リンク切れの確認結果と、終了・長期停止した案件や目標の[アーカイブ候補](skills/dreaming/references/archive.md) |
| [Recall](skills/dreaming/references/recall.md) | 隔週日曜13時 | 別のAIが判断の更新や未決事項を含めて仕事を引き継げるか評価 |

[記憶記事](skills/dreaming/references/記憶記事のひな形.md)は具体的な目的を一つ持ちます。見出し・小見出しで論点を分け、並列の項目は箇条書きに、順序が大切な手順は番号付きリストにします。関連資料にはリンクと関係の説明を添え、その次に原本出典を書きます。

PRのマージは編集の記録です。本人が明示的に承認・却下するまで、記事の `human_approved` は `null` です。改訂時は同じファイルとIDを保ち、Gitで変化を追います。

### 次のAIが迷わないために

「なぜ24時間にしたのか」は判断の記録。「本番へ適用する前に試験中の条件を照合する」は次のAIに残す教訓。プロジェクトごとに [教訓](skills/dreaming/references/AI教訓のひな形.md) を `lessons-for-AI/` に1件1ファイルでまとめます。朝夕の統合で、本人が決めた案件のルールを `project.md` に、継続する希望とAIの役割を[プロフィール](profiles/README.md)に反映します。

案件の `skills/work/` に依頼された仕事の手順、`skills/tools/` に判断や操作の補助を置きます。複数の案件に同じ手順が使えるときは、適用範囲の合う親かルートで共有します。[配置の考え方と記憶の評価](docs/recall-and-skills.ja.md)

非公開の作業コピーで親の登録名と目的を指定すると、ひな形と索引が一度にそろいます。最上位には `--parent projects/` を指定し、目標には `--kind goal` を加えます。[作成例と更新方法](skills/dreaming/references/projects.md)

```sh
python -X utf8 skills/dreaming/scripts/create_project.py "初版の印刷" --parent "出版" --summary "初版を印刷して納品する"
```

直近の仕事には日誌、案件にはプロジェクトの入口、手順には [スキル](skills/README.md) を使います。[参照先の早見表](AGENTS.md)・[設計の考え方](docs/agent-memory.md)・[第二の脳とAI記憶の比較](docs/memory-systems.ja.md)

### データの扱い

[収集対象](skills/dreaming/references/collection.md)は手元にある Codex と Claude Code の会話です。任意で保存済みの ChatGPT 原本も指定できます。初回は過去の履歴も順に処理します。AIに渡す内容は設定したモデル提供者が処理するため、利用できる資料の範囲を先に確認してください。

会話原本、下書き、処理位置、Inbox は Git の対象外です。検証後の記事と出典、教訓、プロフィール、案件情報、保存が許された資料、日誌を非公開の GitHub に反映します。[導入と復旧](SETUP.md) · [運用手順](skills/dreaming/references/operations.md) · [記事の規則](skills/dreaming/references/article.md)

## Engram という名前

[『サイバーパンク2077』](https://cdn-s-cyberpunk.cdprojektred.com/cosplay-guides/ALT_CUNNINGHAM_COSPLAY_GUIDE_EN.pdf#page=2)では、人の記憶や人格をデジタルに写し取ったものをエングラムと呼びます。[神経科学のエングラム](https://picower.mit.edu/discoveries/engrams-mapping-and-manipulating-memories)は、経験が脳に残す物理的な記憶の痕跡です。

チャットを閉じた後、何が残ってほしいか。決めた理由。その判断が変わる条件。もう一度確かめたい、本人の言葉。

そのために、記憶は自分で読んで直せる Markdown に残します。使うAIが変わっても、自分の考えとその根拠を持っていけるように。

## 記憶を引き出す

着手を決めていない案は [ideas/](ideas/) に一案ずつ残せます。関連する案件は後から指定できます。

[検索担当とコマンド](AGENTS.md)から案件・目標、[分野別の知識](library-list.md)、[人物](people-list.md)、日誌へ進めます。人物を入口にして、別々の案件での決定とその原典も確認できます。[分け方と検査条件](docs/memory-routing.ja.md)
