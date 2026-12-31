# AI Character Framework v6.2.0 タスクリスト・受入台帳

2026-12-31 JST ｜ 開発計画承認済み ｜ IN_PROGRESS

正式受入 3/4件（75.0%）・未受入1件。FW-620-01・02・03 は ACCEPTED / CLOSED。FW-620-04 は IN_PROGRESS。FW-620-04-A は ACCEPTED / CLOSED / PUSHED。FW-620-04-B は ACCEPTED / CLOSED / PUSHED。FW-620-04-C は IN_PROGRESS。FW-620-04-C1 は ACCEPTED / CLOSED。FW-620-04-C2 は READY / NOT_AUTHORIZED。FW-620-04-D は NOT_AUTHORIZED。

[開発要件](v620_requirements.md) · [ロードマップ](v620_roadmap.md) · [タスクリスト・受入台帳](v620_tasklist.md)

## 1. 工程別タスクリスト・受入条件

### FW-620-01 現状調査・再現（R-01〜10の根拠）
- 現行基点・公開境界・SDK型・実際の実行経路・失敗契約・設定寿命を調査。
- Fake SDKで元のJSONと公開経路の返値を比較。タグ除去、strip等の加工の責任箇所と分割チャンク時の挙動を分離。不具合の過去試験との因果は断定しない。
- strict対応・制限の根拠、VMの必要サブセット、最小変更案と後続試験案をまとめる。
- 受入AC-01-01〜08は専用作業依頼書に定義。製品実装・実API送信は各0件。Gitリモート参照のみ実施。

独立レビューはAC-01-01〜AC-01-08の8/8 PASS。正式受入承認済み。Fake SDKで数値配列の消失と、本文がある場合に終端がlength・拒否・不明でもcompletedとなる挙動を確認した。過去のVM構文エラーの原因は未確定。

### FW-620-02 機能・契約設計
| ID | 受入条件 |
|---|---|
| AC-02-01 | opt-in factory API、型、既定、公開名、エラー、版番号・公開文書を確定。R-01/R-09 |
| AC-02-02 | provider/model許可表、Chat Completions引数、raw/暗黙経路/非対応拒否、他社fallback・retryの制約を確定。R-02/R-06 |
| AC-02-03 | 対応Schemaサブセット、サイズ・深さ、参照、検査・コピー・保持、未対応拒否、VM必要形状との比較を確定。R-03 |
| AC-02-04 | 全加工箇所の迂回、原本文・履歴・チャンク、reset/要約・内部要求・上限の扱いを確定。R-04/R-07 |
| AC-02-05 | APIメソッド別の対応・完了・空・拒否・中断・取消・異常・usage・不完全結果・ローカル形状検証の契約確定。R-05/R-08 |
| AC-02-06 | 変更許可ファイル、依存の要否、関連回帰・既存試験再利用、汎用試験データ・秘密保護、配布と最少実試験案を確定。R-09/R-10 |

設計案の不一致は修正レビュー。設計受入だけでは実装許可を含まない。

### FW-620-03 実装・関連検証
| ID | 受入条件 |
|---|---|
| AC-03-01 | 承認済み変更範囲内、公開factory/契約と設定検証、送信前拒否を試験。 |
| AC-03-02 | Fake SDKでresponse_format完全一致、strict固定、出力上限、通常設定未指定時の旧引数一致。 |
| AC-03-03 | [1]、[note]、[abc_123]、引用符、エスケープ、Unicode、前後空白・改行、チャンク分割と原本文一致。 |
| AC-03-04 | 取消、拒否（途中含む）、length、content_filter、終端なし、通信異常、空白のみ、tool呼出し、欠測usage。成功判定誤りなし。 |
| AC-03-05 | reset/継続、分離、入力スキーマ変更、履歴・要約など設計で定めた全経路、未対応メソッドの送信前拒否。 |
| AC-03-06 | 通常会話、他provider、raw拒否、公開互換性・Facade smoke・関連回帰PASS、差分明示、実API0。 |

テストは設計の受入項目に対応させる。総件数の事前固定・専用監視ランナー増設は禁止。必要な補正は同一工程でR1等として管理し、未受入のまま次工程へ進まない。

### FW-620-04 統合検証・正式公開（内部ゲート）
| ID | 受入条件 |
|---|---|
| AC-04-01 | Windows通常オフライン回帰PASS、旧試験欠落・失敗・新規SKIPの有無を確認。必要なPOSIX関連だけ検証し、再利用範囲を記載。 |
| AC-04-02 | v6.2.0公開契約・既存利用の互換性、版メタデータ、依存、公開raw拒否、配布候補の固定入力、ZIP・manifest・CRC・SHA・展開・smokeを照合。 |
| AC-04-03 | 実APIは別承認の範囲で汎用小スキーマを最少回数試験（推奨1回、失敗時は自動再試行せず停止）。モデル、SDK、スキーマ、上限、費用、呼出し数、拒否/終端/原本文、検証結果を記録。未実施はNOT_RUN、必須条件の除外は利用者承認なしに行わない。 |
| AC-04-04 | 独立リリース候補レビュー、公開承認、固定コミット/タグと正式ZIP/sidecar、公開先から再取得した一致を確認。 |
| AC-04-05 | 04の結果を台帳へ正式同期、FW-620 4/4 CLOSED、次のVM移行は別承認待ち。 |

04内部では、統合オフライン検証→実API独立許可・実施→候補固定と独立レビュー→公開独立許可→公開後照合・正式受入の順。結果により調整が必要なら停止し、変更は影響範囲再検証・再承認。コミット、push、タグ、Release個別操作は承認明示まで禁止。正式な版変更も許可された工程のみ。

## 2. 受入台帳

| 工程 | 結果 | 証跡 | 承認状態 |
|---|---|---|---|
| FW-620-01 | 8/8 PASS | FW-620-01-investigation-report.md | ACCEPTED / CLOSED |
| FW-620-02 | 6/6 PASS | [CORRECTIVE-R1設計書](v620_structured_output_design.md) | ACCEPTED / CLOSED |
| FW-620-03 | 6/6 PASS・R1 6/6 PASS | FW-620-03-CORRECTIVE-R1-review.zip | ACCEPTED / CLOSED |
| FW-620-04 | 04-A 6/6 PASS・R1 6/6 PASS・04-B 6/6 PASS・04-C1 6/6 PASS・C1-R1 4/4 PASS | FW-620-04-A-CORRECTIVE-R1-review.zip・FW-620-04-B-live-api-report.md・FW-620-04-C1-CORRECTIVE-R1-review.zip | IN_PROGRESS |

調査報告書 SHA-256 4c25eb127fc8187200d548dd1a55c2c54eb471bdef6d75a57f87dcbbc4703d5e

FW-620-02およびCORRECTIVE-R1は独立レビューでAC-02-01〜06の6/6 PASSとなり、正式受入済み（ACCEPTED / CLOSED）。R1は02に含めて集計する。DESIGN-FINDING-01〜03はRESOLVED。CORRECTIVE-R2は不要。

採用設計書 [docs/v620_structured_output_design.md](v620_structured_output_design.md)（SHA-256 05e98730c532009c522bbcee8d86423df844dfec166a2e180d855b7b875f0a99）。設計書の状態表記はレビュー時点の原本を保持し、正式受入は受入台帳で管理する。

### FW-620-03の受入記録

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

### FW-620-04の後続工程

Windows通常全回帰1,385件PASS、公開Facade smokeオフライン15件PASS、04-Bの実API試験結果を再利用する。

- FW-620-04-C2 は READY / NOT_AUTHORIZED。着手承認後にC1受入記録を含む新基点を確定し、固定コミット・treeを照合する。Git blobから入力を作成し、収録一覧・SHA-256・サイズ・種別を固定する。除外条件と秘密情報の混入防止を確認し、manifestを作成する。
- 独立承認情報の確定後に承認済み配布候補を構築・検査し、独立再構築との一致と展開後のオフラインsmokeを確認する。実装担当者による候補生成承認の自己発行は禁止する。正式配布ZIP作成と正式公開は個別に承認を得る。
- FW-620-04-D は NOT_AUTHORIZED。別途承認後に正式タグ作成・GitHub Release公開、配布物の再取得とSHA-256照合、FW-620-04の最終正式受入とv6.2.0開発完了記録を行う。

## 引継ぎ事項

| ID | 対象 | 引継ぎ事項と対応結果 |
|---|---|---|
| FINDING-01 | FW-620-03 | 01の既存venvは2.32.0。03では隔離環境の正式依存版 OpenAI SDK 2.31.0 でオフライン検証を完了した。 |
| FINDING-02 | FW-620-02 | usage専用チャンクと本文チャンクの扱いを設計する。choicesが空の使用量通知と本文・終端の観測を区別し、欠測時の扱いを定める。 |
| FINDING-03 | FW-620-02 | 完了イベント、取消、reset、会話履歴、構造化出力の成功判定の整合性を設計する。中断や不完全な応答の確定・履歴反映条件を明確にする。 |

FW-620-01の追加修正要求は0件で、01のCORRECTIVE-R1は不要。FINDING-02・03は採用設計書に反映済み。FW-620-03で固定版検証と設計に沿った関連試験を完了した。
