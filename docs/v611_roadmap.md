# FW-611 — v6.1.1 保守開発ロードマップ

VM-5lで採用したTTS成果物の読取・削除機能を単一の正式配布物に統合する。v6.1.0のタグ・配布物と既存の公開契約を保全する。受入証跡は[タスクリスト](v611_tasklist.md)に記録する。

FW-611 は **IN_PROGRESS**。正式受入 **3/6件（50.0%）**、未受入 **3件**。FW-610の正式受入42/42件を維持する。VoiceMysteryは BLOCKED / WAITING_FOR_FW_V6.1.1 を継続する。

| 工程 | 状態 |
|---|---|
| FW-611-01 | ACCEPTED / CLOSED |
| FW-611-02 | ACCEPTED / CLOSED |
| FW-611-03 | ACCEPTED / CLOSED |
| FW-611-04 | READY / NOT_AUTHORIZED |
| FW-611-05 | NOT_AUTHORIZED |
| FW-611-06 | NOT_AUTHORIZED |

各工程の開始には前工程の正式受入と利用者の個別承認を要する。READYは着手許可を含まない。実装、試験、外部通信、実API送信、commit、push、タグ、Release、正式公開は明示された承認範囲でのみ実行する。VoiceMysteryの移行再開は別承認とする。

## 工程別の開始・完了条件と承認境界

| 工程 | 目的 | 開始条件 | 完了条件 | 承認境界 |
|---|---|---|---|---|
| FW-611-01 | 基点・旧修正・配布物・契約調査 | R1計画と調査範囲の承認、基点照合 | AC-01〜12、証跡、独立レビュー、正式受入 | 読取調査と許可済み照会・取得のみ。R2は限定再調査 |
| FW-611-02 | 公開契約と受入設計 | 01受入と設計着手承認 | 状態遷移、所有権、例外、失敗回収、試験表、版・配布方針の設計承認 | 設計のみ。実装は03の個別承認後 |
| FW-611-03 | 成果物アクセス・ライフサイクル統合 | 02受入と実装・試験承認 | 旧7試験と追加試験で正常・異常・競合を検証し、文書と差分を独立レビュー・受入 | 承認済みFW範囲と模擬SDKに限定 |
| FW-611-04 | VoiceMysteryオフライン互換性検証 | 03受入と隔離検証承認 | 単一候補でMP3上限、削除、停止、履歴再生経路と固定値の制約を確認し受入 | FW側の隔離検証のみ。アプリ変更は別承認 |
| FW-611-05 | 全回帰・互換性・独立最終レビュー | 04受入と検証承認 | 既存ID・追加試験・25群・公開契約を照合し、候補入力固定、独立レビュー・受入 | オフライン検証のみ。実通信0 |
| FW-611-06 | 正式配布物の作成・検証・公開 | 05受入、固定入力一致、正式作業承認 | 再現ビルド、資産照合、公開後確認、独立最終判定、台帳同期と受入 | 入力固定、ビルド、検証、タグ、Release、公開、同期を個別承認 |

## 互換性基準と正式入力の固定

### FW-611-02の正式受入と承認境界

FW-611-02とCORRECTIVE-R1はWeb独立レビューで **ACCEPTED / CLOSED**。FINDING-01〜06は **RESOLVED / CLOSED**、AC-02-01〜12は **12/12 PASS（設計審査）**。R2は不要。実装・試験の承認は別途必要。

承認済みR1原本（SHA-256）

- FW-611-02-design-R1.md ｜ `3b95228e90735b2ee6ba29baa9b59d05d7a9790a1525cec6745486088b4438d3`
- FW-611-02-test-matrix-R1.md ｜ `58d5dacf98c2b35ad0d9c48576474db3f57e1f489a221b85e923cac0720669c8`
- FW-611-02-CORRECTIVE-R1-review.zip ｜ 63,740 bytes、12件、`c190bc9c27aa17be2c2b5003485c06e86a35709b060ffa959da1d5c038bee24d`

版管理は **A案** を採用する。候補のSource Versionは6.1.1、LATEST_PUBLISHED_RELEASEは6.1.0。正式公開後は最新公開版6.1.1を受入台帳に記録し、固定済みソースの版定数、正式タグ、配布物、承認済みビルド入力を維持する。既存ルート127名とmanifest順・wildcard順を維持し、2メソッドはVoiceOutputSessionの公開契約として扱う。Text Chat API 4.1、raw DISABLEDとEngine生成前の拒否、既存境界定数を維持する。

### FW-611-03への引継ぎ

以下は着手承認後の検証事項。承認済みR1原本は保持する。

- delete_artifact()の削除予約がclose()より先なら処理を完了できること、close()が先ならRuntimeErrorとなることを明示同期で別々に検証する。
- 読取のenter失敗時にハンドル解放を確認できない場合、予約を解除しても削除を抑止し、誤削除を防ぐことを検証する。
- 試験仕様IDと実行IDの対応・集計規定にG06を含める。版依存の検証群として記録し、既存IDの二重加算を防ぐ。
- WindowsとPOSIXの実環境で親・本体の識別、置換拒否、削除条件を個別に確認する。未確認環境は対応済みと扱わない。

### FW-611-03の正式受入

FW-611-03およびPOSIX-RESUME-CORRECTIVE-R2はWeb独立レビューで **ACCEPTED / CLOSED**。FINDING-01〜03は **RESOLVED / CLOSED**。同期基点はFW main `22d3d133a24af5d969ef831e867183b26bcba518`。VM-5lの旧修正 `d5f715fcd7731cf9a52b6f1b1358dd26c4f64bfd` から、VoiceOutputSession.open_artifact() と delete_artifact() を設計R1に沿って正式に取り込んだ。セッション所有権、読取予約、削除とcloseの競合、未配信物の回収、親・本体の識別と置換拒否を検証した。

N10aはWindowsのPath.mkdirとPOSIXのos.mkdirを使い分け、対象の作成に限って権限エラーを各1回注入した。POSIXでは名前と親FDのdevice・inodeを照合した。Windowsの隔離入力を補い、両環境で個別例外と停止時の監視記録を保存した。

| 検証区分 | 結果 |
|---|---|
| Windows本試験・R6 | 207/207 PASS |
| Windows修正影響確認（N10a・N10b） | 2/2 PASS |
| POSIX本試験 | 35/35 PASS |
| POSIX環境自己検証 | 17/17 PASS |
| Windows・POSIX統合自己検証 | PASS |
| 実通信・実API送信 | 各0件 |

各結果は実行単位で別集計し、重複する試験IDを加算しない。過去のBLOCKED、FAIL、ERROR、NOT_RUNは各試行の履歴として保持する。R6でNOT_RUNだったN47bはPOSIX本試験で合格した。

版管理は設計R1のA案を維持する。Source Version 6.1.1、LATEST_PUBLISHED_RELEASE 6.1.0、Text Chat API 4.1、公開ルート127名、raw DISABLED、Voice Output Boundary Version `v5.lazy_provider_adapter` を維持する。既存1,241試験IDと25受入群の最終回帰検証はFW-611-05で実施する。

最終承認対象は `FW-611-03-POSIX-RESUME-CORRECTIVE-R2-review.zip`（102件、241,563 bytes、SHA-256 `5299f6db8b7a1c4a442723d55ac26db989af1e4b237b3368595e48a127e34e23`）。承認済み候補11ファイルのSHA-256は同ZIPの `input/candidate.tsv` に基づく。

| 相対パス | SHA-256 |
|---|---|
| docs/public_facade.md | `011210bb591997210dcf54654d8c9a680a993dc65ea8c9a62fb9bf4eb8557276` |
| docs/voice_output_artifact_result_contract.md | `462c30a15d04dc009cb086855c9c15bf53830f2525226044776f3177cc958739` |
| framework/audio/_provider_adapter.py | `87a2577dab5912e2846c7882a60a66e57bb7668b4b6583282b336827e7b72052` |
| framework/audio/voice_output.py | `ece2e6ba9142cdbb0679795df9c59e7a8e43c13f660bf93e4a7e8b725ecd8578` |
| framework/version.py | `7cabafc7657836294aab237963f951460f45d9e6b245db68741e7cf03d122ada` |
| framework/voice_artifacts.py | `178f2956edfe901b39ccc1bc3b4b17bb58274e6baac434911b9f6da953848372` |
| tests/test_raw_text_generation.py | `2562c9f2bf88fba1d5898c289e27093c2ac7eb0bef0f81e437ffe650b52da56c` |
| tests/test_raw_text_history.py | `930b1164780ddc28484bf6e65ebbdc1e9a3b7cb547e262706321fd76d4d9e3a4` |
| tests/test_text_chat_result_integration.py | `c31ec22840cc220069f7844e8d1afefcf02e221f46eb23c87fb751c7b5cf8b1b` |
| framework/audio/_artifact_access.py | `cb8d1de323147f0f0047779979fb576baf51a15f903071d8d121796cead81029` |
| tests/test_voice_output_session_artifacts.py | `0f5801b23eb5e586b85365a9dda718a03cc45d349f90b1e4afefea7dc9e3950f` |

### FW-611-05の最終レビュー

- FW-610の承認済み成功ID一覧を基準に、既存1,241件の検出・成功IDを個別照合する。欠落・重複・失敗・エラー・スキップは各0。承認済み順序とLF SHA-256も照合する。追加試験は別一覧で件数・ID・結果を集計し、既存集合との重複を禁止する。合計件数で欠落を補えない。
- 既存25群はT610-01〜T610-25の識別子・対象範囲・判定根拠を維持し、群別に結果を記録する。T610-25は模擬試験・移行文書の範囲で判定する。過去の実サービス実績を拡張しない。
- 公開127名の名称、manifest順、wildcard順、既存の署名・既定値・結果・例外契約を照合する。Text Chat API 4.1と公開raw DISABLED、Engine生成前の拒否を維持する。
- 最終レビュー対象をコミットSHA、tree SHA、全入力の相対パス・種別・モード・サイズ・SHA-256、入力manifest自体のSHA-256で固定する。ソース、配布文書、ビルダー、検査器、設定、依存ロック、生成入力、除外規則を含め、ツール版・ビルド引数・環境条件と試験証跡を同じ候補に紐付ける。外部の承認記録に固定値を保存し、レビュー後の自己参照更新を避ける。

### FW-611-06の正式ビルドとクローズ

正式ビルド直前に隔離入力を再列挙し、05の承認記録とコミット・tree・全入力・ビルド条件を照合する。欠落、余分な入力、内容・モード・条件の差異があれば停止する。入力に影響する追加変更は新候補として固定し、影響範囲の再検証、05の全回帰・互換性検査・独立再レビュー・再承認を経てから06を再開する。設計変更は02の再承認から始める。受入同期は配布入力から分離する。

FW-611の正式クローズには、01〜06の個別受入、固定入力の一致、再現ビルド、配布物・sidecar・manifestの検証、公開承認、タグ解決先と公開済み資産の再取得照合、独立最終判定、受入台帳の同期をすべて要する。必須項目の未確認や未解決の阻害要因があればクローズを保留する。VoiceMysteryの移行再開は別承認とする。
