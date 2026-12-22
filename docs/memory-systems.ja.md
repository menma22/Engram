# 別のAIが仕事を引き継げる記憶をどう作るか

**判断を残す記事、次回の行動を変える教訓、本人が定めたルール、繰り返せる仕事の手順を区別する。** 同じ会話から複数が生まれても、全文をそれぞれに複製せず、必要な箇所を原本出典とリンクで結ぶ。これが Engram で採った設計。

2026年12月23日調査。公開リポジトリ35件と [Andrej Karpathy の LLM Wiki 原典](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)を対象に、公式実装、実際のエージェント指示、仕様、READMEを読んだ。以下の各リンクが確認箇所。GitHubで広く参照されるものと、規模にかかわらず使い方が近いものを両方選んだ。例として調査時の表示は [Claude-Mem](https://github.com/thedotmack/claude-mem) が約12.4万、[Hindsight](https://github.com/hindsightai/hindsight) が約7.6万、[Mem0](https://github.com/mem0ai/mem0) が約7.1万スター。人気は比較対象を選ぶ手掛かりに限る。各製品を同条件で動かした性能比較は行っていない。

## 具体例で見る境界

試験中に「招待リンクは24時間で失効」と決め、後日、AIがこれを本番にも適用しようとして訂正されたとする。

| 次に答えたい問い | 読む場所 | 残す内容 |
| --- | --- | --- |
| なぜ24時間か | `knowledge/` | 試験中の決定、共有端末という理由、適用範囲と原本 |
| 次のAIは何に気を付けるか | `lessons-for-AI/` | 設定を転用する前に対象環境と決定の根拠を照合する。確かめ方と例外を添える |
| 本番で必ず守ることは何か | `project.md` | 本人が明示した案件の規約だけ。未決なら本番の値は未決のまま |
| 毎回の移行で同じ手戻りがあるか | `skills/` の既存手順と照合 | 環境間の条件を比較する作業を、証拠と成功条件付きで提案。本人が採用するまで変更しない |

上は説明用の架空例。個人の好みやAIの人格を推測する材料にしない。

## 1. 第二の脳とMarkdownの運用

LLM Wiki の原典にある原資料・更新される記事・運用規則の区別を、[記事の規則](../skills/dreaming/references/article.md)と[入口](../AGENTS.md)に当てはめた。主題別の索引と日付別の日誌は、同じ出来事を異なる方向から探すために使う。

| 参照したプロジェクト | 実物にある仕組み | Engram での判断 |
| --- | --- | --- |
| [Basic Memory](https://github.com/basicmachines-co/basic-memory/blob/main/skills/memory-reflect/SKILL.md) | 案件を指定して前回の振り返り以降を確認し、学びを対応するノートへ戻す | 朝夕の統合で案件ごとに指示と教訓の両方を点検する |
| [LifeOS](https://github.com/danielmiessler/LifeOS/blob/main/LifeOS/install/LIFEOS/TOOLS/MemoryVerify.ts) | 記録した内容を本人の発言に戻って検証し、修正を提案する | プロフィールの根拠を確認し、推測を本人の意思として保存しない |
| [ClawVault](https://github.com/buddhu/clawvault/blob/master/src/commands/context.ts#L105-L131) | 引き継ぎと計画で読む順を変更。[教訓](https://github.com/buddhu/clawvault/blob/master/templates/lesson.md)に学び、証拠、適用方法を記す | 直近の経緯は日誌から、再発防止は教訓から読む。次回の確認方法も書く |
| [QMD](https://github.com/tobi/qmd/blob/main/src/store.ts#L4596-L4634) | ファイルやフォルダに対応する文脈を検索結果へ添える | まず案件の目的を確かめる。埋め込み検索は検索漏れを測ってから検討する |
| [Khoj](https://github.com/khoj-ai/khoj/blob/master/src/khoj/processor/content/markdown/markdown_to_entries.py) | Markdownの断片に見出しや元ファイルの位置を結びつける | 引用だけを抜き出さず見出しと条件まで読む |
| [Obsidian Skills](https://github.com/obsidianmd/obsidian-skills/blob/main/plugins/obsidian/skills/obsidian-markdown/SKILL.md) | ファイルへの参照と表示名を区別する | 表示名を工夫してもリンク先は同じ正本。GitHubで読める相対リンクを維持する |
| [SilverBullet](https://github.com/silverbulletmd/silverbullet/blob/main/docs/Reference/Concepts/Linked%20Mention.md) | ページがどこから参照されたかを逆引きする | 別案件からの関連記事も案件の索引に出す |
| [Logseq](https://github.com/logseq/logseq/blob/master/src/main/frontend/components/reference.cljs) | リンク済み参照と文字列だけの言及を分けて扱う | タグ一致は候補。リンクには関係の説明を添える |
| [NicholasSpisak/second-brain](https://github.com/NicholasSpisak/second-brain/blob/main/skills/second-brain-ingest/SKILL.md) | 資料を取り込む際に旧記事と比較して矛盾を両出典付きで残す | 最新の記録が新しい決定とは限らない。未解決の食い違いを残す |
| [ddsyasas/llm-wiki](https://github.com/ddsyasas/llm-wiki/blob/main/packages/core/src/lint.ts) | 孤立、参照切れなどをコードで点検する | 構造は検査スクリプト、根拠と意味は独立した検証担当が確認する |
| [Open Knowledge Format](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) | 更新と確認の状態を区別する | 実質改訂で本人承認をリセットし、マージを本人承認に数えない |

## 2. 複数エージェントで共有する情報

| 参照したプロジェクト | 実物にある仕組み | Engram での判断 |
| --- | --- | --- |
| [OpenClaw](https://github.com/openclaw/openclaw/blob/main/docs/concepts/memory.md) | 日ごとの記録と持続する記憶を分離。[本人](https://github.com/openclaw/openclaw/blob/main/docs/reference/templates/USER.md)と[AIの振る舞い](https://github.com/openclaw/openclaw/blob/main/docs/reference/templates/SOUL.md)に別の入口 | その日の出来事を恒久的なプロフィールへ流し込まない |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent/blob/main/agent/background_review.py) | 会話を振り返り、本人情報や作業手順の改善点を調べる | 既存スキルへの訂正を先に見る。変更には本人の採用判断を挟む |
| [Claude-Mem](https://github.com/thedotmack/claude-mem/blob/main/plugin/skills/mem-search/SKILL.md) | 候補を探し、前後の経緯を確認してから選んだ記録を読む | 一覧、日付や適用条件、必要な原本の順に読む |
| [memU](https://github.com/NevaMind-AI/memU) | 複数のクライアントを共通の記憶に接続する | CodexとClaude Codeで同じ非公開クローンを使う。収集元は導入時に選ぶ |
| [EverOS](https://github.com/EverMind-AI/EverOS) | ローカルのMarkdownを異なるエージェントで共有する | 別ツールでも手元のファイルから読める構成にする |
| [Gentleman-Programming/engram](https://github.com/Gentleman-Programming/engram) | 同名の独立プロジェクト。変化する主題を安定した `topic_key` で更新する | 同じ目的の教訓は既存ファイルに集約し、UUIDと作成日時を保つ |
| [Letta](https://github.com/letta-ai/letta) | [human と persona の記憶ブロック](https://docs.letta.com/guides/core-concepts/memory/memory-blocks/)を分離する | ユーザーとAIのファイルを分け、必要な項目だけを読む |
| [Deep Agents](https://github.com/langchain-ai/deepagents/blob/main/libs/deepagents/deepagents/middleware/memory.py) | 複数の指示ファイルを順に読み込む | 読む順番を明文化する。引用や過去の会話を自動的に新しい命令にしない |
| [OpenViking](https://github.com/volcengine/OpenViking) | 資料、記憶、スキルに分け、要約と概要から原文へ進む | 短い索引、記事の要約、本文と根拠の順に絞る |

## 3. 保存と検索の仕組み

| 参照したプロジェクト | 実物にある仕組み | Engram での判断 |
| --- | --- | --- |
| [Mem0](https://github.com/mem0ai/mem0/blob/main/mem0/memory/main.py) | ユーザー、エージェント、実行を識別して記憶を扱う | 本人・AI・案件・原会話の区別を残す。別人の情報を混ぜない |
| [Graphiti](https://github.com/getzep/graphiti/blob/main/graphiti_core/edges.py) | 関係が成り立った時点と成り立たなくなった時点を表す | 過去の規約の適用終了を本文に残す。取得日時と発言日時を混同しない |
| [LangMem](https://github.com/langchain-ai/langmem/blob/main/src/langmem/knowledge/extraction.py) | 知識の追加と更新を別の操作として扱う | まず既存記事を検索し、新規・改訂・参照だけを選び分ける |
| [Cognee](https://github.com/topoteretes/cognee) | 記録を取り込み、知識の関係を作り検索に利用する | 関係を説明するリンクを優先。自動グラフ構築は保留 |
| [MemOS](https://github.com/MemTensor/MemOS) | 経験の蓄積と再利用できるスキルの管理を扱う | 一件の教訓と、仕事全体を再現するスキルの判断を分ける |
| [MemMachine](https://github.com/MemMachine/MemMachine) | 会話に由来する出来事と持続的なプロフィールを別種の記憶として扱う | 事実と希望を、今回限りの出来事から切り分ける |
| [Hindsight](https://github.com/hindsightai/hindsight) | 保存・想起・振り返りを区別する | 読み取り、朝夕の統合、週次の再検討で役割を分ける |
| [Supermemory](https://github.com/supermemoryai/supermemory) | 安定した情報と最近の活動をプロフィールに使う | 直近の情報は日誌を参照し、プロフィールの肥大化を防ぐ |
| [MCP Memory](https://github.com/modelcontextprotocol/servers/tree/main/src/memory) | 実体と方向付きの関係、観察を分ける | 「関連する」だけで済ませず、依存や判断を裏づける関係を明記する |
| [Microsoft GraphRAG](https://github.com/microsoft/graphrag) | グラフから質問に応じた文脈を作る | 案件をまたぐ検索漏れが実測されるまで、グラフ用の基盤は増やさない |

## 4. 手順化と評価

| 参照したプロジェクト | 実物にある仕組み | Engram での判断 |
| --- | --- | --- |
| [Acontext](https://github.com/memodb-io/Acontext) | 実行経験を読めるスキルファイルへ取り込む | 手順が固まってから本人に提案し、承認済みの作業だけをスキルにする |
| [Superpowers](https://github.com/obra/superpowers/blob/main/skills/writing-skills/SKILL.md) | 再利用する手法とプロジェクト固有の規約を区別し、適用を試す | 固有の制約は案件へ。スキル候補には適用条件と次回の成功判定を付ける |
| [Anthropic Skills](https://github.com/anthropics/skills/blob/main/skills/skill-creator/SKILL.md) | 使用場面、出力、評価用の例、改善の流れを記述する | 候補段階で検証方法を考え、採用後は適用する例と適用外の例を試す |
| [LongMemEval](https://github.com/xiaowu0162/LongMemEval) | 情報の更新、時間関係、答えられない問いも評価する | 変更後の取り違え、遅着情報、根拠のない断定を次の評価対象にする |
| [LoCoMo](https://github.com/snap-research/locomo) | 複数の会話にまたがる問いの正解に、根拠の発言を対応させる | 最終結論だけでなく、どの発言を根拠にしたかも確認する |

## 次に測ること

検索基盤を追加する判断は、実際の引き継ぎで詰まる箇所に合わせる。以下は評価案で、検索精度の測定結果ではない。

1. 案件名を明示せず「前回の続き」と依頼する。日誌から正しい案件と未完了タスクに戻れるか。
2. 新しい決定の後に古い会話を取り込む。現在の条件を巻き戻さず、以前の条件と理由も説明できるか。
3. 一度限りの依頼を与える。プロフィールと案件の規約を勝手に増やさないか。
4. 同じ失敗を別の日の会話で扱う。元の教訓を見つけ、IDを保って追記できるか。
5. 根拠がない質問で断定を避け、何が未確認かを説明できるか。

[エージェントの入口](../AGENTS.md) · [設計と確認条件](agent-memory.md) · [提案の選定基準](../skills/dreaming/references/skill-scout.md)
