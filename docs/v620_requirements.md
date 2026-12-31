# AI Character Framework v6.2.0 開発要件

2026-12-31 JST ｜ FW v6.2.0 ｜ COMPLETED / ACCEPTED / CLOSED ｜ PUBLISHED

正式受入 4/4件（100%）・未解決指摘0件。FW-620-01・02・03・04は ACCEPTED / CLOSED。FW-620-04-A・B・Cは ACCEPTED / CLOSED。FW-620-04-D1・D2・D3・Dは ACCEPTED / CLOSED。最終管理文書のcommit・pushは未実施。

[開発要件](v620_requirements.md) · [ロードマップ](v620_roadmap.md) · [タスクリスト・受入台帳](v620_tasklist.md)

## 1. 目的・根拠

VoiceMystery（VM）の生成結果を通常テキストとして取得する方式では、JSON構文不良とFW独自のテキスト加工を排除できない。FWに明示的な構造化出力機能を追加し、汎用アプリから利用可能にする。VM専用機能にはしない。

VM-6l-P2-STRUCTURED-OUTPUT-PREP調査報告書を確認済み。直近は Luna、8192トークン上限、stop、invalid_json / expected_quoted_key、1行4864列、5094文字・8304バイト。コードフェンスなし。具体的な誤記・原因・実使用量は不明。FW-620-01のFake SDK調査で、単一・分割チャンクの双方で感情タグ処理が数値配列 [1] を除去し、JSONが解析不能になる現象を再現した。VMの実失敗との因果関係は未確定。

## 2. 基点

| 項目 | 記録 |
|---|---|
| FW main（GitHub読取確認） | d6b36bf6f3fd0cda349af345a11120db247d472b |
| v6.1.1タグ（GitHub読取確認） | c50e2a469c27209cfecae1d338bd342820284df2 |
| FW-611 | ACCEPTED / CLOSED 6/6 |
| 正式ZIP | ai-character-framework_v6.1.1.zip（684ファイル、2,238,941 bytes） |
| ZIP SHA-256（既存公開記録） | 7016c1b3aea1a63e7173725b49e7334370f68a32cd6da481ebe8ef40a16456d9 |
| 公開契約 | 127名、Text Chat API 4.1、raw無効 |
| 既存受入 | Windows 1365/1365、POSIX 35/35、VM 14/14 |
| VM main（GitHub読取確認） | 0c423adb6d4db3876d131c1b194624aaa75ecaf9 |

framework/version.pyの定数はSOURCE=6.1.1、LATEST_PUBLISHED_RELEASE=6.1.0。前回の固定ソース版管理方針によるもので、今回の実装前に変更しない。正式公開版は管理記録で確認する。FW-620-01でローカルのHEAD・Index・作業ツリーと正式ZIPの実バイトを照合した。

## 3. 必須要件

| ID | 要件・判定基準 |
|---|---|
| R-01 | 公開Text Chat factoryからセッション単位で厳格なJSON Schema出力を明示選択できる。省略時は現行と同一。公開名・型・版番号は02で決定。 |
| R-02 | OpenAIの明示指定かつ対応モデル（必須はgpt-6-luna）に限定。Chat Completionsのresponse_format type=json_schema、name、schema、strict=trueを正しく伝達。任意SDK引数の中継は禁止。 |
| R-03 | スキーマを安全に検査・固定。入力の参照共有・呼出し元変更・セッション間混入を防止。JSON互換型、循環するPythonオブジェクト、非有限値、サイズ・深さ・参照・対応キーワードを設計で定義し、未対応は送信前拒否。JSON Schemaの合法なローカル参照とPython循環は区別。VMの想定する閉じたobject、array、enum、入れ子anyOf、$defs/$refを考慮し、必要範囲を02で確定。外部参照の取得は行わない。 |
| R-04 | 受信contentチャンクの順序連結をそのまま本文とする。角括弧・空白・改行・引用符・エスケープ・日本語を保持。タグ解析、感情推定用の書換え、strip、補完、修復、再直列化を構造化出力本文に適用しない。検証用の解析は原本文を変更しない。 |
| R-05 | 完了・拒否・長さ上限・フィルター・欠落終端・空本文・通信異常・取消・予期しないtool呼出しを区別し、不完全な本文を成功として返さない。stopのみを十分条件としない。delta.refusal等を観測。部分結果、履歴、usage欠測、エラー公開契約の扱いを02で確定。 |
| R-06 | 非対応provider/model、暗黙経路、raw併用、不整合設定・不正スキーマは送信前拒否。厳格指定を落とした再試行や他社fallbackを禁止。既存SDK再試行方針との関係を明文化。 |
| R-07 | 設定は初回、継続、reset_session、必要なら履歴要約・内部再生成を含む全関連経路で失われない。要約等を構造化設定から分離する場合はその範囲と理由を明示、暗黙の出力形式変更は禁止。出力上限・キャンセル・セッション分離も維持。 |
| R-08 | ask、ask_result、ask_streamの対応表と失敗契約を定義。最初の必須利用経路はask_result。未対応メソッドは送信前に明示拒否、ストリームの暫定チャンクを完了JSON扱いしない。 |
| R-09 | 既存通常会話、他provider、127公開名と呼出し形態、公開raw拒否、既存版定数・結果分類を後方互換に保つ。公開API追加に伴う差分・バージョンは02で個別承認。 |
| R-10 | スキーマや本文、認証情報をログに追加露出しない。エラー診断は必要最小限で秘密情報を除外。費用・呼出し数はFW試験枠とVMの既存枠を分離。 |

### 採用設計

FW-620-02およびCORRECTIVE-R1は独立レビューでAC-02-01〜06の6/6 PASSとなり、正式受入済み（ACCEPTED / CLOSED）。R1は02に含めて集計する。DESIGN-FINDING-01〜03はRESOLVED。CORRECTIVE-R2は不要。

採用設計書 [docs/v620_structured_output_design.md](v620_structured_output_design.md)（SHA-256 05e98730c532009c522bbcee8d86423df844dfec166a2e180d855b7b875f0a99）。設計書の状態表記はレビュー時点の原本を保持し、正式受入は受入台帳で管理する。

### 実装の受入記録

FW-620-03およびFW-620-03-CORRECTIVE-R1は **ACCEPTED / CLOSED**。独立レビューはAC-03-01〜06、AC-R1-01〜06ともに6/6 PASS。IMPLEMENTATION-FINDING-01〜03はRESOLVED、未解決実装指摘0件。CORRECTIVE-R2は不要。R1は03に含め、総工程数は4件とする。

Codex実測ではOpenAI SDK 2.31.0の隔離環境で関連試験295/295 PASS（追加試験累計20件、FAIL・ERROR・SKIP各0件）、公開Facade smokeはオフライン15/15 PASS。実API送信0件。独立レビューでは提出物照合、静的レビュー、修正コードのオフライン抽出試験を実施した。

公開APIは127名を維持し、Text Chat APIは4.2。公開raw生成は無効を維持。構造化出力では感情タグ除去と文字列整形を回避し、JSON本文を忠実に保持する。生成データの論理位置別の評価上限、取消・履歴・終端通知の整合性、複合異常の優先順位と結果の正規化を確認した。

受入証跡

- FW-620-03-CORRECTIVE-R1-implementation-report.md（SHA-256 a2c43877a321e5277c470e4fac3e10c9bd660f5108e5c06ad19c62a9b08a08e7）
- FW-620-03-CORRECTIVE-R1-review.zip（SHA-256 07e4710dd49bc3e0c4c1c57e3c5c172f0d736970224ceebd5236535695502c3d）。実装・試験・公開文書等の21件をmanifest.tsvと照合し、全件一致。

FW-620-03受入時点ではWindows通常全回帰・実API試験・正式配布・公開は未実施だった。

### FW-620-04-A オフライン統合検証の正式受入

FW-620-04-AおよびFW-620-04-A-CORRECTIVE-R1は **ACCEPTED / CLOSED**。独立レビューはAC-04A-01〜06、AC-04A-R1-01〜06ともに6/6 PASS。INTEGRATION-FINDING-01〜02はRESOLVED、未解決指摘0件、CORRECTIVE-R2は不要。04-A〜Dは内部承認単位で、総工程数4件・正式受入3/4件（75.0%）を維持する。

初回のWindows通常全回帰は1,386件収集、1,381件PASS、FAIL 4件、ERROR 0件、SKIP 1件、終了コード1。以下の修正後に再検証した。初回結果は履歴として保持し、最終集計に加算しない。

- INTEGRATION-FINDING-01。tests/test_text_generation_settings_integration.pyで公開APIの第8引数structured_outputを期待値に追加し、キーワード専用・既定Noneを確認した。
- INTEGRATION-FINDING-02。tests/test_structured_output.pyのOpenAI SDK読込を試験実行時に限定し、実行終了後に試験開始前のモジュール読込状態を復元した。

両修正は試験コードのみ。製品コード・公開API契約・正式依存は変更なし。

| 最終オフライン検証（Codex実測） | 結果 |
|---|---|
| Windows通常全回帰 | 1,386件収集、対象1,385/1,385 PASS、終了コード0 |
| FAIL・ERROR | 各0件 |
| SKIP | 想定済み1件、予期しないSKIP 0件 |
| Structured Outputs | 20/20 PASS（通常回帰に含む） |
| 公開Facade smoke | オフライン15/15 PASS |
| 正式依存・環境 | 11/11 MATCH、OpenAI SDK 2.31.0、pip check PASS |

想定済みSKIPはPOSIX限定の `tests.test_voice_output_session_artifacts.VoiceOutputArtifactContractTests.test_N47b`（理由 `other OS`）。独立レビューは提出物照合、差分確認、修正前コードとの照合、通常全回帰ログの集計を実施した。Windows通常全回帰の実行はCodexによるもの。

- FW-620-04-A-CORRECTIVE-R1-report.md（SHA-256 7a11b7d2cd760f3bc789d7b571a28ad103cd3382e4a81527a2b0581e84769788）
- FW-620-04-A-CORRECTIVE-R1-review.zip（SHA-256 51a19b9c1e529bc219605d3aef404dd2ac494657722197dfedd47d7a8c62ef03）

### FW-620-04-B 限定実API試験の正式受入

FW-620-04-Bは **ACCEPTED / CLOSED**。独立レビューでAC-04B-01〜06は6/6 PASS、未解決指摘0件。04-A〜Dは内部承認単位で、総工程数4件・正式受入3/4件（75.0%）を維持する。

| Codex実測 | 結果 |
|---|---|
| Provider・モデル・SDK | openai、gpt-6-luna、OpenAI SDK 2.31.0 |
| API経路・公開生成入口 | Chat Completions、ask_result() |
| Structured Outputs | strict JSON Schema受理成功、HTTP 200 |
| 終了状態 | outcome=completed、finish_reason=stop、public_error_code=None |
| JSON解析・Schema検証・期待値照合 | 各PASS |
| 受信原文との一致 | PASS、受信16チャンク、本文14断片 |
| 呼出し | SDK create 1回、実API送信1回、再試行0回 |
| セッション解放 | PASS |

実際の返却JSON

```json
{"values":[1],"text":"確認事項[note]"}
```

実環境で受信本文の順序連結と公開結果の完全一致を確認した。感情タグ除去による改変はなく、JSONの自動修復・再直列化は行っていない。

| FW専用試験予算 | 実績 |
|---|---|
| 予算・送信前予約額 | $0.05・$0.0007749 |
| 入力見積り・最大出力 | 5,189 tokens・512 tokens |
| 実測入力・出力・合計 | 192・21・213 tokens |
| 事後概算費用・概算残額 | $0.0000297・$0.0499703 |
| 残り送信承認枠 | 0回 |

実請求額は未確認。概算残額による追加送信の承認はない。FW専用予算はVoiceMysteryのP2予算と分離して管理する。

独立レビューでは報告書と実行コードのSHA-256照合、試験コードの静的レビュー、公式モデル仕様・料金の確認、Schemaと報告JSONのオフライン再検証、事後概算費用の独立再計算を実施した。実API試験はCodexによる実測で、独立レビューでの再送信は0回。

- FW-620-04-B-live-api-report.md（SHA-256 d729a9e9463882d5525f8381598f49fbd129d919e0b3e12d4a80d85cbc854e38）
- 報告書内の実行コード（SHA-256 b1199613be957ffb3534a252cdb95074dc19509f0199b5164cfe2335f15f6d15）

VoiceMysteryは正式基点0c423adb6d4db3876d131c1b194624aaa75ecaf9、P2総予算$0.60、累計7/32回（Generator 6回、Reviewer 1回）、残り25回、累計概算予約額$0.092664、管理残額$0.507336、採用済み事件0件を維持する。

### FW-620-04-C1 配布資材準備の正式受入

FW-620-04-C1およびFW-620-04-C1-CORRECTIVE-R1は ACCEPTED / CLOSED。独立レビューでAC-04C1-01〜06は6/6 PASS、AC-04C1-R1-01〜04は4/4 PASS。PACKAGING-FINDING-01は RESOLVED。未解決指摘0件、CORRECTIVE-R2は不要。C1・C2は内部承認単位であり、正式受入は3/4件（75.0%）。FW-620-04とFW-620-04-Cはともに IN_PROGRESS。

- 基点 `88d03f778e17089f143c418a7697c6621a89b200`。最終レビューZIPのmanifestと配布資材4件のSHA-256が一致。
- `FW-620-04-C1-CORRECTIVE-R1-report.md` のSHA-256は `af91bdda54f8d635bde18c19112bf1f06ed23238b1a4a05f78f28684715f8815`。
- `FW-620-04-C1-CORRECTIVE-R1-review.zip` のSHA-256は `893d6825194e453d784442fe3367095a5122207ce31bd471795c736d1919a964`。
- Codex実測は配布関連試験16/16 PASS、FAIL・ERROR・SKIP各0件、終了コード0。オフラインsmokeはPASS。独立再実行は15/15 PASSで、smokeはCodex実行ログを採用した。
- 親パスとファイル名の大小文字を区別しない衝突をZIP生成前に拒否。入力順序と階層にかかわらず拒否し、正常入力への影響はなかった。合成ZIPの再現性はPASS。
- 試験用合成ZIPは25件、5,274 bytes、SHA-256は `f167d4274dcf6c03bc90d46102d30633ef30006f639c841b824b52ce5b0912f4`。正式配布候補・正式配布物は未生成。
- Source Version 6.2.0、LATEST_PUBLISHED_RELEASE 6.1.1、Text Chat API 4.2。公開API 127名と公開raw生成の無効設定を維持し、v6.1.1配布資材を保全した。
- manifest識別子は `FW620_INPUT_V1`、承認情報識別子は `FW620_APPROVAL_V1`。固定Gitコミット・treeから配布入力を作成し、構造化出力関連ファイルを収録する。認証情報・一時ファイル・管理文書等を除外し、manifest・ZIP・SHA-256 sidecarを照合する。692件は静的見込みで、正式件数はC2の固定入力確定時に決定する。

### FW-620-04-C2 固定入力・配布候補の正式受入

FW-620-04-C2-PREP、FW-620-04-C2-BUILD、FW-620-04-C2-BUILD-RESUME、FW-620-04-C2、FW-620-04-Cは ACCEPTED / CLOSED。AC-C2P-01〜06は6/6 PASS、AC-C2B-01〜06は6/6 PASS。未解決指摘0件、CORRECTIVE工程は不要。FW-620-04-C1は ACCEPTED / CLOSED / PUSHED、FW-620-04-C1-CORRECTIVE-R1は ACCEPTED / CLOSED。正式受入は3/4件（75.0%）で、FW-620-04とv6.2.0開発は継続中。

- 固定入力は追跡700件、収録692件、除外8件。v6.1.1から削除0件、内容変更19件、追加8件。必須25件、条件付き13件、正式依存11/11一致。Codexの静的確認で実秘密値検出0件。Git tree SHAの独立再計算は一致。
- 初回停止原因は RESOLVED。Pythonの `-I` により同一ディレクトリのモジュール検索が制限され、ビルダー起動時にModuleNotFoundErrorが発生した。再開時は `-E -s -B` を使用して解消。製品・配布資材の変更0件。
- Codex実測は候補構築、checker、別ディレクトリに固定Git blobから入力を再配置した再構築、ZIP・sidecarのバイト単位一致、Windowsでの展開後オフラインsmokeがすべてPASS。再開時ログ6件は終了コード0。追加実API送信・追加回帰試験は各0件。
- ChatGPT Web独立検証はレビュー資料の内部ハッシュ12/12一致、候補ZIP・sidecar実バイト照合、ZIP CRC、全692件のSHA-256・サイズ・Git blob ID照合、ZIPメタデータ・パス安全性がすべてPASS。大小文字・親パス衝突0件、除外8件の混入0件。公開API127名・順序ハッシュ一致。添付候補ZIPから取得した各ファイルの実バイトを使った独立再圧縮でZIP本体がバイト単位で一致した。
- 既存正式実績はWindows通常回帰1,385/1,385 PASS、POSIX限定SKIP 1件（test_N47b）、FAIL・ERROR・予期しないSKIP各0件。関連試験295/295、配布関連試験16/16、公開Facade smoke 15/15 PASS。GPT-6 Luna実API試験1回成功。公開API127名、Text Chat API 4.2、公開raw生成無効を維持。

承認済み配布候補は692件、ZIP 2,286,481 bytes、展開後8,390,461 bytes、sidecar 110 bytes。正式配布物は未生成。以下のSHA-256を照合した。

| 証跡・候補 | SHA-256 |
|---|---|
| `FW-620-04-C2-PREP-report.md` | `e33ed069c8451be4bb880293b56b2c4caa48bcba6989e3bf339be54acefd28e9` |
| `FW-620-04-C2-input-manifest.json` | `28e68cc1ad9bfefa11de890fdbcc412a31c4c42e66161033a91be40e68e3b6b4` |
| `FW-620-04-C2-input-inventory.tsv` | `644c7d8225d42bdda4585f3bf1d87a07c1ecb3bfb937aea93de07e8e0e12014a` |
| `FW-620-04-C2-excluded-inventory.tsv` | `c5a3814f1947c67b830d138be6c23563714ea6c213c272760746a4ed29895086` |
| `FW-620-04-C2-PREP-review.zip` | `2e563803938a2fa8901d2424b326bef92b2080d6bd58192275e3d7c397583d9a` |
| `FW-620-04-C2-BUILD-RESUME-report.md` | `a19295489fca78d9eb8c2166ca7eb2016a66f2c4de6d5406261250d72819145d` |
| `FW-620-04-C2-BUILD-RESUME-review.zip` | `7dc6704cc82afd37d7b330b8485cb29b8cd405658490896a1b268c1ba122abb7` |
| `FW-620-04-C2-candidate-approval.json` | `ce5169bbf3b991fc6c4544b34020620bce4c2a8a6a2c626453f28a14ad57622c` |
| `candidate-build.log` | `02558ee9dad4c57cfe8b79ea5eb03bc97292f6b3a3cbfb8d8d2c393ba7980f19` |
| `pip-check.log` | `c332112142a94f4d7b778cbe038970c12b99a2d9044ddb007a2ff84b4ba65855` |
| `ai-character-framework_v6.2.0-candidate.zip` | `4ad499ca74c2424da9f21aa5bf1105718f0ea95f1ce75c33ff4462bf5a5556e3` |
| `ai-character-framework_v6.2.0-candidate.zip.sha256` | `9c74ea355785602ac705fd5f58a1c4f751a4d3abfbf10435070877fb39505a3f` |

### FW-620-04-D 最終受入・開発完了

FW-620-04-D1、FW-620-04-D2、FW-620-04-D3、FW-620-04-D、FW-620-04は ACCEPTED / CLOSED。FW v6.2.0は COMPLETED / ACCEPTED / CLOSED。正式受入4/4件（100%）、未解決指摘0件、正式公開 PUBLISHED。最終管理文書のcommit・pushは未実施で、別途承認を待つ。

#### 正式公開と配布物

- [AI Character Framework v6.2.0](https://github.com/murayan1982/ai-character-framework/releases/tag/v6.2.0) はRelease ID 505256694。公開日時は2026-12-31 11:08:51 UTC、2026-12-31 20:08:51 JST。Draft false、Pre-release false、Latest Release true。
- 注釈付きタグ `v6.2.0` のSHAは `ea85a503d33b6014420faea99ee6ec9aae87293d`。リリース対象は固定配布入力コミット `bea7d86ba27561331cfdb1fe9108b50341db50cb`、tree SHA `8c22e297a93a68ef2a4ec1694f9a38071ee7d40b`。管理文書同期の基点は `d2c0858a951f83ef99b628cdd5c965010b2c32a4`、tree SHA `9f5f61e08d286a968e45c7b23f0b15fb313ddbd8`。
- 正式ZIPは692件、2,286,481 bytes、展開後8,390,461 bytes。sidecarは100 bytes。固定入力・manifest・候補・正式配布物と再取得ファイルを保全した。
- Codexは正式ZIPと候補ZIPのバイト単位一致を確認し、Draftと公開先からそれぞれ2件を再取得して正式配布物と全バイトを照合した。ChatGPT Web独立レビューはGitHub APIのアセットダイジェストと添付実バイトを照合し合格。v6.1.1 Releaseを保全した。

| 正式配布物・証跡 | SHA-256 |
|---|---|
| `FW-620-04-D1-formal-build-report.md` | `973e27b81d0b9d39b7c1a66090142920ec90b3a66a70f5471ee80df65e9f33a7` |
| `FW-620-04-D1-review.zip` | `1a6f93a875da2b1d02fa94c2946514352acd2d54fc53f4f43ed7e489dfd25552` |
| `FW-620-04-D1-formal-approval.json` | `2920aaaa3cdd6b91485020b6537a1d6c1c70377041717f96780eacc6ff616021` |
| `ai-character-framework_v6.2.0.zip` | `4ad499ca74c2424da9f21aa5bf1105718f0ea95f1ce75c33ff4462bf5a5556e3` |
| `ai-character-framework_v6.2.0.zip.sha256` | `1b332ceef14089e74c2b2651b8b36724f3c69350da74501f7e04c45aa726686e` |
| `FW-620-04-D2-release-publication-report.md` | `dad657d56e4328ccacc401b5914bce657079933e970c6ca78c438a78b1380ea6` |
| `FW-620-04-D2-review.zip` | `32a02c1c00dd2d15ff840f705e6726c579e3a1619d0b8861d2ffec0bef6a4211` |
| `FW-620-04-C2-input-manifest.json` | `28e68cc1ad9bfefa11de890fdbcc412a31c4c42e66161033a91be40e68e3b6b4` |

#### 最終検証実績

- FW-620-01は8/8 PASS、FW-620-02・03は各6/6 PASS。FW-620-04-A・B・C1・C2-PREP・C2-BUILD・D1・D2は各6/6 PASS。D1・D2は独立レビュー合格。CORRECTIVE工程と初回停止・修正の履歴は各工程の受入記録に保持する。
- 関連試験295/295、Structured Outputs試験20/20、公開Facade smoke 15/15、配布関連試験16/16はすべてPASS。GPT-6 Luna実API試験は1回成功。
- Windows通常回帰は収集1,386件、有効試験1,385/1,385 PASS。想定SKIPはPOSIX限定test_N47bの1件。FAIL・ERROR・予期しないSKIP各0件。v6.2.0のPOSIX通常回帰、実音声・Realtime・Motion専用再検証は未実施。

#### 確定仕様・試験費用

Source Version 6.2.0、Text Chat API 4.2、公開API127名と順序を維持。OpenAI SDK 2.31.0。Structured OutputsはOpenAI・GPT-6 Luna向けの明示的オプトインで、strict JSON Schemaと `ask_result()` を使用する。JSON原文を保持し、感情タグ除去・文字列整形・自動修復・補完・再直列化を行わない。取消・拒否・不完全応答・通信異常を処理し、非対応モデル・設定は送信前に拒否する。Text Chatプロファイル4.0・4.1の復元互換性と公開raw生成の無効設定を維持した。

正式配布物内の `LATEST_PUBLISHED_RELEASE` は入力固定時点の6.1.1。GitHub上のLatest Releaseはv6.2.0。製品コードと正式配布物は固定時の内容を保全した。

FW専用予算は$0.05。実API送信1回、再試行0回、送信前予約額$0.0007749。入力192、出力21、合計213 tokens。事後概算費用$0.0000297、概算残額$0.0499703、残り送信承認枠0回。実請求額は未確認。VoiceMysteryのP2予算とは分離する。

#### VoiceMysteryへの引継ぎ

FW v6.2.0の正式公開によりFW対応待ち条件は解消。VoiceMysteryの正式基点は `0c423adb6d4db3876d131c1b194624aaa75ecaf9`、現行FWはv6.1.1。正式受入62/83件（74.7%）、Phase 6は11/12件（91.7%）。Python通常回帰499/499 PASS、C#通常回帰49/49 PASSを維持する。

P2管理枠は総予算$0.60、累計7/32回（Generator 6回、Reviewer 1回）、残り25回、累計概算予約額$0.092664、管理残額$0.507336、採用済み事件0件。管理枠を初期化せず引き継ぐ。

1. FW v6.2.0への移行を調査する。
2. 未同期の構造化出力準備調査結果を正式反映する。
3. 正式vendorを差し替える。
4. GeneratorにStructured Outputsを設定する。
5. 現行14キーのJSON Schemaを定義する。
6. 既存検証・Reviewer・採用処理を維持する。
7. Schemaを含む入力見積りと予算管理を確認する。
8. オフライン検証・通常回帰を実施する。
9. 別途承認後にP2実モデル試験を再開する。


#### 計画時の推奨候補
- factoryに既定Noneのキーワード専用設定（例 structured_output）を追加し、名前・スキーマを受け取る。strictは常時true。公開rawの解禁ではない。
- 現行OpenAI Chat Completions streaming SDK経路を活用し、構造化本文専用の非加工経路とする。
- ask_resultを必須、ask/ask_streamは互換性・完了保証・工数で02にて決定。未対応とする場合は既定通常経路の契約を維持し、構造化セッションでのみ送信前明示拒否。
- 構文・形状のローカル再検証をどこまでFWが保証するか、依存追加の要否も02で決める。失敗を成功扱いしない規則を優先し、公式対応サブセットとアプリ側検証を区別。

## 4. 対象外

旧式JSON modeの新規公開、Google/xAI等の構造化対応、Responses API全面移行、音声/Realtime/Motionの専用開発、raw解禁、自動JSON修復、VM固有スキーマ・ゲーム変更は今回必須対象外。追加する場合は別途設計承認。

## 5. 検証方針

変更関連のFake SDK・契約試験、通常オフライン回帰、公開Facade smoke、配布整合を基本とする。既存受入済みPOSIX・VM互換性結果は影響分析を前提に再利用（新バージョンを検証したと偽らない）。別専用監視基盤・大規模ランナーを作らない。POSIX固有影響があれば必要分だけ再検証。実APIは04で別許可、汎用小スキーマで最少回数・上限と費用を事前提示、異常試験はFakeで行う。変更・依存差分により必要な回帰を選び、未実施と理由を明示。

## 6. VM再開条件

FW v6.2.0正式公開・受入後、別承認で移行調査→vendor更新→Generator限定設定→14キー生成スキーマ→関連・通常回帰→P2再開。Reviewer、既存構文・意味・公平性・漏洩・到達性・採用検証は維持。schemaの入力トークンを含め予約・上限を再評価。VMの62/83、Phase6 11/12、Python499、C#49、P2 7/32（Generator6/Reviewer1）、残25、総予算$0.60、予約$0.092664、残$0.507336、採用0を初期化しない。調査の正式VM台帳同期は未実施、別承認。

## 7. 参照

- [FW main](https://github.com/murayan1982/ai-character-framework/commit/d6b36bf6f3fd0cda349af345a11120db247d472b)
- [FW v6.1.1](https://github.com/murayan1982/ai-character-framework/releases/tag/v6.1.1)
- [VM main](https://github.com/murayan1982/VoiceMystery/commit/0c423adb6d4db3876d131c1b194624aaa75ecaf9)
- VM-6l-P2-STRUCTURED-OUTPUT-PREP-investigation-plan.md（FW-620-01で実バイト照合済み、SHA-256 e67bf81d5f6f07af506964b5be8275e00ef754f3e2c44f161dd03b25dace74cd）
- [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)、[Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)（2026-12-31閲覧、完了かつ拒否でない応答の対応スキーマ準拠、異常応答と業務制約は別処理）

- FW-620-01-investigation-report.md（独立レビュー8/8 PASS、SHA-256 4c25eb127fc8187200d548dd1a55c2c54eb471bdef6d75a57f87dcbbc4703d5e）

## 引継ぎ事項

| ID | 対象 | 引継ぎ事項と対応結果 |
|---|---|---|
| FINDING-01 | FW-620-03 | 01の既存venvは2.32.0。03では隔離環境の正式依存版 OpenAI SDK 2.31.0 でオフライン検証を完了した。 |
| FINDING-02 | FW-620-02 | usage専用チャンクと本文チャンクの扱いを設計する。choicesが空の使用量通知と本文・終端の観測を区別し、欠測時の扱いを定める。 |
| FINDING-03 | FW-620-02 | 完了イベント、取消、reset、会話履歴、構造化出力の成功判定の整合性を設計する。中断や不完全な応答の確定・履歴反映条件を明確にする。 |

FW-620-01の追加修正要求は0件で、01のCORRECTIVE-R1は不要。FINDING-02・03は採用設計書に反映済み。FW-620-03で固定版検証と設計に沿った関連試験を完了した。
