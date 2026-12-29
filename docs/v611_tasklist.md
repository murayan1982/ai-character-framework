# FW-611 — v6.1.1 開発タスクリスト

[ロードマップ](v611_roadmap.md) ｜ 同期基点 FW main `d54e5aa0387a0cdad48f9aaa674a297c9ed14c5c`、VoiceMystery main `6aee7af045f7913616536494f0e758b78334e5e7`。

FW-611 は **COMPLETED / ACCEPTED / CLOSED**。正式受入 **6/6件（100%）**、未受入 **0件**。FW-610の正式受入42/42件を維持する。最新正式公開版はv6.1.1。VoiceMysteryの移行は別途承認待ち。

| 工程 | 状態 |
|---|---|
| FW-611-01 | ACCEPTED / CLOSED |
| FW-611-02 | ACCEPTED / CLOSED |
| FW-611-03 | ACCEPTED / CLOSED |
| FW-611-04 | ACCEPTED / CLOSED |
| FW-611-05 | ACCEPTED / CLOSED |
| FW-611-06 | ACCEPTED / CLOSED |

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

## FW-611-04 正式受入

FW-611-04およびCORRECTIVE-R1はWeb独立レビューで **ACCEPTED / CLOSED**。FINDING-01〜02は **RESOLVED / CLOSED**。固定基点はFW main `1a21e8cd2514f68dd1b26f2ea7c15e466b02ae1a`、VoiceMystery main `6aee7af045f7913616536494f0e758b78334e5e7`。実FW公開APIと独立検証コードのオフライン連携を正式受入の対象とした。承認済み候補11ファイル、受入同期13ファイル、Windows隔離入力142件の同一性を照合した。

初回の `FW-611-04-review.zip`（56件、136,846 bytes、SHA-256 `dfdb6e53465d827c643d634d6268cb07587b6f10fc9df8973c4f8718b1e7c948`）には14/14 PASSの実行結果を保存した。独立レビューで遅延結果の破棄、返信選択・状態保全・再生停止の実証不足を指摘された。CORRECTIVE-R1で検証コードを修正し、全14件を最初から再実行した。正式判定は修正版の結果に基づく。

最終承認対象は `FW-611-04-CORRECTIVE-R1-review.zip`（74件、189,545 bytes、SHA-256 `a182bdcc21acca0d7e06ffe7c368711927272279227f6f17717272bcfb05a5d1`）。V01〜V07は **14/14 PASS**。試験本体と資源監視は全件合格し、模擬SDKは期待13回・観測13回。最終資源残存、実通信、実API送信、検証時の両リポジトリへの変更は各0件。

| 仕様ID | 検証内容 | 結果 |
|---|---|---|
| V01a〜c | MP3サイズ上限 | 3/3 PASS |
| V02a〜b | 形式・読取異常 | 2/2 PASS |
| V03a〜b | 削除失敗・例外優先順位 | 2/2 PASS |
| V04a〜b | 最新・履歴返信 | 2/2 PASS |
| V05a〜c | 再生停止・取消 | 3/3 PASS |
| V06 | 時間切れ | 1/1 PASS |
| V07 | 既存固定条件 | 1/1 PASS |

FINDING-01は、遅延した成功結果を共通の受渡し処理に入力し、確定済みのCANCELLED・TIMEOUTを維持したまま拒否することで解消した。遅延配信は各0件。FINDING-02は、選択したturnと要求識別子の照合、履歴・セッション状態の前後比較、別スレッドからの停止通知によるPLAYING → STOPPED → IDLEの確認で解消した。

VoiceMystery本体の実動作検証、実音声再生、実API送信、vendor更新、VoiceMysteryの移行はすべて未実施・未承認。V07では旧版・配置・固定ハッシュの不一致による導入拒否を期待結果として確認した。現行VoiceMysteryは移行待機を継続する。

**FW-611-05への引継ぎ**　承認済みロードマップと試験マトリクスに従い、既存1,241試験IDと25受入群を維持し、追加試験を分離集計する。公開ルート127名、Text Chat API 4.1、raw DISABLEDを維持し、最終候補入力を固定する。FW-611-05の試験は未実施で、開始には個別承認を要する。

再利用する検証コード、試験計画、入力manifest、試験別証跡は最終承認ZIP内の以下のパスとSHA-256で識別する。正式実行IDは `run-75f027ffc9c940bf9893e5bbb81fb795`。

| ZIP内パス | SHA-256 |
|---|---|
| windows/contract.py | `43beb67b91d731d82c8352858d53782501717fe5b87e09cb49aaad293284f168` |
| windows/runner.py | `4edc0ac5b5106fb0f0948c6a4bfee02b3e024ff686c2255617a0abfece6e100d` |
| windows/integration.py | `46bececde6b43e1dcf3596d0cd2f05b64e43090b60a3599acd62cf4bb9ace8d9` |
| windows/monitor.py | `5ab2d24873b5c5a5a0320ac08de6ec95e84a50e6d9c3167035c9afcb9abe58fc` |
| windows/plan.json | `dbd0b09984a79dc90c5420e8ed239314973629622f373297e2b2d8e703e7ec6e` |
| input/harness.json | `3f2b54c3c98ebffa28abfb8e3b1e6b7f28e805aa17d8cdb6be96229d05f7fb30` |
| input/fw-manifest.json | `8bf70ccec8a123278d36db5c4eb7de17105be24298edc31ccb6ee32a62728169` |
| input/fw-head.json | `004bebb6a258b7ee12e8a201ce570e37d644fc7418c107b92367ca62280ed25f` |
| input/voice-mystery.json | `7f3fdeff176615ef7c8eb273d9d5f5c9b70cc3acc47c23ee6941b517ae7b051f` |
| execution.tsv | `91cb6096990ad991ac2d163057aaf3ae2dd9e257c61cbc9be5b17f37abd386f6` |
| handoff.tsv | `8f27afe3c797427cf98ea0e3bf78f64f75fe774ff62c34c9cdcbb523ba009430` |
| fixed-conditions.tsv | `a4bff05c6e407e94631161fb3e5e4d8ae3debf066561480a867b0891f606641d` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795.jsonl | `0b43d8e86f56ab5f42155c8600045de06636d055f4d66756d2acdcf570af8772` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V01a.json | `011f7f74f85a506228100bd43cbb6724cb62004a67103bf2953d662338d804ba` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V01b.json | `77233e7f72ce70249dcafdc172a28260a83c5de1dec16d3705d7bc82a18693f9` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V01c.json | `15e82ab0ceaa49f7c66a92e59657315db0a3f860ae55338d1bed2f0c9ae2d9c5` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V02a.json | `d1d582e0fc3efd9fee9e7bb161a6ac26b7c0f93601573acb0ae82b0bf40b6f44` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V02b.json | `ac106d77becdbc699b3a22e0b8df45e069379c7e01d552c8d9c062a79a91c9e5` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V03a.json | `aa7d712d65df3b46df911d7b98d0b121a7382395502fe4d2aa559748cbab5d37` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V03b.json | `0ca5effb794561deff6b444491837cc0c26a64b97a6e8eb94308db4f967fc5a9` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V04a.json | `fe506556b0c7d5d672068d9d788ab18c31342c46939fe2f0e72d4bd883390f9a` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V04b.json | `d50c2b031c8fff4e2e92a9f281288cc33b467c5bd1e39529c56bfef98985ea20` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V05a.json | `417f7ebf678c60ca00bc8c8a35566d88a8dd7da46401a4df3609e7bb73f6300c` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V05b.json | `88794ce1f45723fdab453dad40ef5e2d8e04224bae56114fda8ffd64b28dc8b9` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V05c.json | `fdb487cac52ecff91336912e02dd789c6e97fd8cf43a860a06ad138057044993` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V06.json | `f6f8fcc9823d7e7246d4b61ac7ce386807f041831de1cb00665451103151116c` |
| windows/run-75f027ffc9c940bf9893e5bbb81fb795/V07.json | `11c1f69039cba3aeea217961b24ffec3d2c6984fb5fc03beb6b52b78c286125f` |

## FW-611-05 全体回帰と配布候補の検証

2026年12月29日の開発者承認に基づき、検証方式を通常のオフライン回帰に変更した。Windowsの隔離環境で標準の unittest を使用し、既存1,241件、機能追加116件、配布検証8件の計1,365件が全件PASS。失敗、エラー、SKIPは各0件。既存IDの名称・順序を原典と照合し、欠落・重複は各0件。子プロセス45起動を照合し、外部通信・実API送信は0件。

SDKのimport時に行われるホスト名取得とIPv6ループバックの利用可否確認を遮断した。通常回帰ではこの2種類をローカルの確認操作として各11件記録した。追加監視では、既存のRealtime試験がセッションを閉じずに終了したため、試験プロセスの終了直前に35件のワーカーが稼働していた。該当する試験とRealtimeの終了処理はv6.1.0から変更されていない。全ワーカーの解放を条件とする追加監視は不合格。正式な回帰判定には今回承認された通常方式を適用した。

FW-611-03のWindows207件とPOSIX35件、FW-611-04のVoiceMystery独立互換性14件は各工程の承認済み結果を維持した。POSIX限定N47bを含むPOSIX試験と独立互換性試験は今回の回帰に再加算していない。G03代替検証3件、STRICT・OBSERVEによる全件照合、従来計画の独立最終レビューは今回未実施。既存25群の履歴は保持した。

公開ルート127名の名称・順序とwildcard export、Text Chat API 4.1、raw DISABLEDと送信前拒否、Voice Output Boundary `v5.lazy_provider_adapter` を照合した。版管理A案に従い、固定ソースのFRAMEWORK_SOURCE_VERSIONは6.1.1、LATEST_PUBLISHED_RELEASEは6.1.0。正式公開版は本台帳に記録する。

固定コミット `c50e2a469c27209cfecae1d338bd342820284df2`、tree `7061a09ae45383eb823c6cb961b16078688667fe`。配布manifestのSHA-256は `3af5bfed62aac1bf157c017ef69f661685e06f9a71921d66b84baab51331b88f`。独立2回の候補構築でZIPとsidecarが一致した。正式名のZIPも候補とバイト一致。checker、CRC、展開後の全ファイル照合、オフラインスモークはPASS。

## FW-611-06 正式公開と受入同期

2026年12月29日 20:52 JSTに [v6.1.1](https://github.com/murayan1982/ai-character-framework/releases/tag/v6.1.1) を正式公開した。タグは上記の固定コミットを指す。正式配布物は `ai-character-framework_v6.1.1.zip`、684件、2,238,941 bytes。SHA-256は `7016c1b3aea1a63e7173725b49e7334370f68a32cd6da481ebe8ef40a16456d9`。同名の `.sha256` sidecarを添付し、公開先から再取得した両ファイルが検証済みの原本とバイト一致した。

今回のリリース承認による完了条件を満たし、FW-611-05・06を正式受入とする。VoiceMysteryのvendor更新、移行、アプリ実動作、実音声再生は別工程とする。
