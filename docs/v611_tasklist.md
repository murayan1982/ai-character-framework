# FW-611 — v6.1.1 開発タスクリスト

[ロードマップ](v611_roadmap.md) ｜ 同期基点 FW main `d54e5aa0387a0cdad48f9aaa674a297c9ed14c5c`、VoiceMystery main `6aee7af045f7913616536494f0e758b78334e5e7`。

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

## FW-611-01 正式受入

Web独立最終レビューで FW-611-01 と FW-611-01-CORRECTIVE-R2 は **ACCEPTED / CLOSED**。FINDING-01〜04 は **RESOLVED / CLOSED**。AC-01〜12は **12/12 PASS**。新規指摘0件、追加修正不要。補足作業は工程数に加算しない。

- 初回調査は旧修正と正式版の比較、契約境界、移行影響を記録した。独立レビューで証跡不足を指摘された。
- CORRECTIVE-R1は初回終了時の独立記録・逐次ログと成功ID原典の不足により BLOCKED / REVIEW_REQUIRED で停止。初回の全件PASS判定を訂正し、AC-01、02、04、05、11、12をFAILとした。
- CORRECTIVE-R2は別の調査単位で前後の証跡を取得し、復旧済み原典と保存済み配布物を照合した。初回の欠落記録は復元せず、初回・R1の提出物を保全した。最終判定はR2に基づく。

### 正式受入証跡

- FW-611-01-plan-R1.md / 21523 bytes / SHA-256 f8f25a70df1eb8772064c59288c546219341d93b1f8acf50a2dadfa2ce9f1acf
- FW-611-01-review.zip / 20567 bytes / SHA-256 229e32b340616b6ed28a727e4aa95f90dbd5d012fc1f14c1e56268dd6e6dc4b5 / 5件 / CRC・内部ハッシュ一致
- FW-611-01-CORRECTIVE-R1-review.zip / 50662 bytes / SHA-256 1b7ff8baaec081562729076c9a2660fd224f20a20537aa20e383f723bf17d33f / 7件 / CRC・内部ハッシュ一致
- FW-611-01-CORRECTIVE-R2-review.zip / 154621 bytes / SHA-256 9dc6c531eff8e82883a155b99083e89068151753fb65c375e1f23cd4de7af256 / 25件 / CRC・内部ハッシュ一致

### 指摘の解消

| 指摘 | 状態 | R2の根拠 |
|---|---|---|
| FINDING-01 | RESOLVED / CLOSED | before.json・after.jsonの全項目一致、preservation.txt、operations.jsonl |
| FINDING-02 | RESOLVED / CLOSED | 成功・期待・検出IDの原典3一覧と台帳の照合 |
| FINDING-03 | RESOLVED / CLOSED | files.tsvの10件が正式タグとバイト一致。旧試験と公開2メソッドは公式ZIPに不在 |
| FINDING-04 | RESOLVED / CLOSED | 3方向の全体差分。タグからHEADはdocs/v610_tasklist.mdのみ25追加・3削除 |

### AC最終判定

| ID | 判定 | 根拠 |
|---|---|---|
| AC-01 | PASS | 固定基点・タグ・参照・保存状態一致 |
| AC-02 | PASS | FW-610台帳、ID原典、25群、公開契約 |
| AC-03 | PASS | VMレビューZIPと受入記録 |
| AC-04 | PASS | 公式ZIP、sidecar、CRC、10件の個別照合 |
| AC-05 | PASS | 共通祖先、旧修正4件、3方向の差分 |
| AC-06 | PASS | 現行・旧修正の操作と状態比較 |
| AC-07 | PASS | 失敗・競合・秘匿の問題と未決事項 |
| AC-08 | PASS | Realtime、close、実行ガード、引渡し境界 |
| AC-09 | PASS | VoiceMysteryの呼出し・固定値・再生経路 |
| AC-10 | PASS | 既存試験・追加候補・版・配布の対応 |
| AC-11 | PASS | 前後の保全記録と許可範囲の操作ログ |
| AC-12 | PASS | R2 ZIPの再読込、CRC、内部ハッシュ、UTF-8 |

## 既存互換性の維持条件

FW-610の正式受入42/42件を維持する。成功ID集合の原典は FW-610-9a-FINAL-VERIFICATION-review.zip（545,941 bytes、77件、SHA-256 `91fd750f744a667a8559ed2391b8261514b9e3ca62d084e9eaf38a34a9f14c59`）。success.txt、expected.txt、discovery.txtは各1,241件、重複0、順序一致。末尾LFを含むLF SHA-256は `1d037eb5f34c6155f15a9fc7b21bbd01ffe3ca73fcc78ada4aeeaf4d3cb3d940`。FW-610台帳886行と一致する。

既存1,241 IDの検出・成功集合と順序を維持し、追加試験は別集計する。T610-01〜25の識別子と受入範囲を維持する。T610-25は模擬試験・移行文書に限定する。公開127名の名称、manifest順、wildcard順、既存契約、Text Chat API 4.1、raw DISABLEDとEngine生成前の拒否を維持する。

## FW-611-01からFW-611-02への引継ぎ記録

v6.0.0の後に追加された旧修正 `d5f715fcd7731cf9a52b6f1b1358dd26c4f64bfd` は正式タグ `a1a32f3d2facefbb5bbc5c35cfe2ca1979cca5b4` に未統合。VoiceOutputSession.open_artifact() と delete_artifact() の公開契約、所有権とID再構築、読取中の削除、closeとの競合、例外時のパス秘匿、Realtimeの世代失効との境界を設計判断に引き継ぐ。

旧修正では未配信成果物の削除失敗時にFalseを確認していない。残存時の通知・再試行・責任分担、メソッドとmanifestの関係、Source Versionと関連定数、固定入力と再レビュー条件は02の設計審査に引き継いだ。VoiceMysteryはv6.0.0＋VM-5l追加差分を維持し、正式公開と別途承認を待つ。

## FW-611-02 正式受入

同期基点はFW main 66c97748c8bda4528d8a578b99893ce597710c51、VoiceMystery main 6aee7af045f7913616536494f0e758b78334e5e7。初回設計への指摘6件をCORRECTIVE-R1で修正し、独立レビューで正式承認を得た。補足作業は工程数に加算しない。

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

### 設計審査の記録

- FINDING-01〜06は順に、回収不能時の責任、公開ストリームの寿命、終端確定と回収権、ファイル同一性、版管理、試験マトリクスの具体化について解消した。
- AC-02-01〜12は各PASS。R1 ZIPのacceptance.mdに判定表、findings.mdに対応表、changes.diffに初回との差分を収録。設計審査の判定であり、実装・試験の実績は含めない。
- セッション単位の所有権、引渡しとcloseの確定順序、未配信物の有限回収、既存の終了契約を維持する。正式受入済みの設計と試験仕様に基づく実装はFW-611-03の個別承認後に開始する。

## FW-611-03 正式受入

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

### 検証履歴

- Windowsの過去の停止記録は各レビューZIPに保存した。CORRECTIVE-R3は27 PASS・1 ERROR・180 NOT_RUN、R4は208 NOT_RUN、R5は63 PASS・1 FAIL・144 NOT_RUN。各一覧にはPOSIX限定のN47bを含む。R6のWindows対象207件が全件合格し、Windows側の指摘を解消した。
- POSIX初回は環境未準備でBLOCKED / REVIEW_REQUIREDとなり、35件がNOT_RUN。POSIX-ENVでWSL2とUbuntu 24.04.5 LTSの環境を構築し、ENV-CORRECTIVE-R1で報告文書と依存原典の証跡を補足した。
- POSIX-RESUMEは10 PASS・N10aの1 FAIL・24 NOT_RUNで停止した。CORRECTIVE-R1でN10aの故障注入先を修正したが、Windows隔離入力の欠落により統合自己検証でERRORとなり、Windows影響確認2件とPOSIX本試験35件はNOT_RUNとなった。
- CORRECTIVE-R2では修正済み候補を固定し、WindowsとPOSIXの両方で自己検証を完了した。Windows影響確認とPOSIX本試験を最初から実行し、試験本体と資源監視の両方で合格した。
