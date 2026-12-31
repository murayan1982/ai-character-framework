# AI Character Framework v6.2.0 ロードマップ

2026-12-31 JST ｜ 開発計画承認済み ｜ IN_PROGRESS

正式受入 3/4件（75.0%）・未受入1件。FW-620-01・02・03 は ACCEPTED / CLOSED。FW-620-04 は IN_PROGRESS。FW-620-04-A は ACCEPTED / CLOSED。FW-620-04-B は READY / NOT_AUTHORIZED。

[開発要件](v620_requirements.md) · [ロードマップ](v620_roadmap.md) · [タスクリスト・受入台帳](v620_tasklist.md)

## 1. 管理状態

基点：FW main d6b36bf6f3fd0cda349af345a11120db247d472b、v6.1.1 c50e2a469c27209cfecae1d338bd342820284df2

FW-611は6/6件受入済み。最新正式配布はv6.1.1。04の内部ゲートは独立工程数に加算しない。前工程受入後のREADYは着手承認待ちを示す。各工程は個別承認後に開始する。

| ID | 工程 | 現在の状態 | 開始条件 | 完了条件 |
|---|---|---|---|---|
| FW-620-01 | 現状調査・再現 | ACCEPTED / CLOSED | 計画・01着手承認、基点照合 | 調査報告AC-01-01〜08を独立レビュー・正式受入 |
| FW-620-02 | 機能・契約設計 | ACCEPTED / CLOSED | 01受入、02着手承認 | 仕様・試験表・最小変更範囲・版管理方針を独立審査・正式受入 |
| FW-620-03 | 実装・関連検証 | ACCEPTED / CLOSED | 02受入、03着手承認 | 指定変更のみ、Fake SDK・関連試験・公開契約試験を独立審査・正式受入 |
| FW-620-04 | 統合検証・正式公開 | IN_PROGRESS | 03受入、04着手承認 | 統合・配布・実試験の判定と公開後照合、正式受入・クローズ |

## 2. 後続工程への引継ぎ

FW-620-02およびCORRECTIVE-R1は独立レビューでAC-02-01〜06の6/6 PASSとなり、正式受入済み（ACCEPTED / CLOSED）。R1は02に含めて集計する。DESIGN-FINDING-01〜03はRESOLVED。CORRECTIVE-R2は不要。

採用設計書 [docs/v620_structured_output_design.md](v620_structured_output_design.md)（SHA-256 05e98730c532009c522bbcee8d86423df844dfec166a2e180d855b7b875f0a99）。設計書の状態表記はレビュー時点の原本を保持し、正式受入は受入台帳で管理する。

| ID | 対象 | 引継ぎ事項と対応結果 |
|---|---|---|
| FINDING-01 | FW-620-03 | 01の既存venvは2.32.0。03では隔離環境の正式依存版 OpenAI SDK 2.31.0 でオフライン検証を完了した。 |
| FINDING-02 | FW-620-02 | usage専用チャンクと本文チャンクの扱いを設計する。choicesが空の使用量通知と本文・終端の観測を区別し、欠測時の扱いを定める。 |
| FINDING-03 | FW-620-02 | 完了イベント、取消、reset、会話履歴、構造化出力の成功判定の整合性を設計する。中断や不完全な応答の確定・履歴反映条件を明確にする。 |

FW-620-01の追加修正要求は0件で、01のCORRECTIVE-R1は不要。FINDING-02・03は採用設計書に反映済み。FW-620-03で固定版検証と設計に沿った関連試験を完了した。

### FW-620-03の受入とFW-620-04への引継ぎ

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

### FW-620-04の後続工程

- FW-620-04-B は READY / NOT_AUTHORIZED。実API送信回数と試験予算の別途承認後、GPT-6 LunaによるStructured Outputsの実サービス受理、結果・使用量・終了理由を確認する。
- FW-620-04-C は NOT_AUTHORIZED。v6.2.0専用の配布資材を準備し、新規構造化出力モジュールの収録、正式配布ZIP・SHA-256 sidecarの作成、展開後の品質を確認する。
- FW-620-04-D は NOT_AUTHORIZED。別途の公開承認を経て正式タグ・Release公開、公開配布物の再取得照合と最終正式受入を行う。

VoiceMysteryの開発状態とP2管理枠を維持する。

## 3. 検証節約と管理

- Fake SDKによる設定伝達・忠実性・失敗分類を主軸に。通常回帰は標準方式を使用し、実API送信を禁止した環境で行う。
- FW-611で受入済みのWindows1365件、POSIX35件、VM14件は基点記録。影響外の専門検証を再実行する必要はなく、通常回帰に含まれる既存試験は除外しない。
- 既存Realtime/Motion/音声への変更は対象外。旧試験の監視要件を新規に創設しない。実際の不具合や関連差分が見つかった場合には停止・報告。
- 各工程は成果物・受入表・実行コマンドと結果・差分一覧・禁止操作の実績だけを簡潔に提出。秘密情報・生応答ログは不要。独立レビュー→利用者正式受入→必要なら受入同期→次工程承認の順。
- VM予算・受入状態は維持。FW実API枠は04の個別許可で設定する。
