# FW-611 — v6.1.1 保守開発ロードマップ

VM-5lで採用したTTS成果物の読取・削除機能を単一の正式配布物に統合する。v6.1.0のタグ・配布物と既存の公開契約を保全する。受入証跡は[タスクリスト](v611_tasklist.md)に記録する。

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

### FW-611-04の正式受入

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

### FW-611-05の最終レビュー

- FW-610の承認済み成功ID一覧を基準に、既存1,241件の検出・成功IDを個別照合する。欠落・重複・失敗・エラー・スキップは各0。承認済み順序とLF SHA-256も照合する。追加試験は別一覧で件数・ID・結果を集計し、既存集合との重複を禁止する。合計件数で欠落を補えない。
- 既存25群はT610-01〜T610-25の識別子・対象範囲・判定根拠を維持し、群別に結果を記録する。T610-25は模擬試験・移行文書の範囲で判定する。過去の実サービス実績を拡張しない。
- 公開127名の名称、manifest順、wildcard順、既存の署名・既定値・結果・例外契約を照合する。Text Chat API 4.1と公開raw DISABLED、Engine生成前の拒否を維持する。
- 最終レビュー対象をコミットSHA、tree SHA、全入力の相対パス・種別・モード・サイズ・SHA-256、入力manifest自体のSHA-256で固定する。ソース、配布文書、ビルダー、検査器、設定、依存ロック、生成入力、除外規則を含め、ツール版・ビルド引数・環境条件と試験証跡を同じ候補に紐付ける。外部の承認記録に固定値を保存し、レビュー後の自己参照更新を避ける。

### FW-611-06の正式ビルドとクローズ

正式ビルド直前に隔離入力を再列挙し、05の承認記録とコミット・tree・全入力・ビルド条件を照合する。欠落、余分な入力、内容・モード・条件の差異があれば停止する。入力に影響する追加変更は新候補として固定し、影響範囲の再検証、05の全回帰・互換性検査・独立再レビュー・再承認を経てから06を再開する。設計変更は02の再承認から始める。受入同期は配布入力から分離する。

FW-611の正式クローズには、01〜06の個別受入、固定入力の一致、再現ビルド、配布物・sidecar・manifestの検証、公開承認、タグ解決先と公開済み資産の再取得照合、独立最終判定、受入台帳の同期をすべて要する。必須項目の未確認や未解決の阻害要因があればクローズを保留する。VoiceMysteryの移行再開は別承認とする。

## FW-611-05 全体回帰と配布候補の検証

2026年12月29日の開発者承認に基づき、検証方式を通常のオフライン回帰に変更した。Windowsの隔離環境で標準の unittest を使用し、既存1,241件、機能追加116件、配布検証8件の計1,365件が全件PASS。失敗、エラー、SKIPは各0件。既存IDの名称・順序を原典と照合し、欠落・重複は各0件。子プロセス45起動を照合し、外部通信・実API送信は0件。

SDKのimport時に行われるホスト名取得とIPv6ループバックの利用可否確認を遮断した。通常回帰ではこの2種類をローカルの確認操作として各11件記録した。追加監視では、既存のRealtime試験がセッションを閉じずに終了したため、試験プロセスの終了直前に35件のワーカーが稼働していた。該当する試験とRealtimeの終了処理はv6.1.0から変更されていない。全ワーカーの解放を条件とする追加監視は不合格。正式な回帰判定には今回承認された通常方式を適用した。

FW-611-03のWindows207件とPOSIX35件、FW-611-04のVoiceMystery独立互換性14件は各工程の承認済み結果を維持した。POSIX限定N47bを含むPOSIX試験と独立互換性試験は今回の回帰に再加算していない。G03代替検証3件、STRICT・OBSERVEによる全件照合、従来計画の独立最終レビューは今回未実施。既存25群の履歴は保持した。

公開ルート127名の名称・順序とwildcard export、Text Chat API 4.1、raw DISABLEDと送信前拒否、Voice Output Boundary `v5.lazy_provider_adapter` を照合した。版管理A案に従い、固定ソースのFRAMEWORK_SOURCE_VERSIONは6.1.1、LATEST_PUBLISHED_RELEASEは6.1.0。正式公開版は本台帳に記録する。

固定コミット `c50e2a469c27209cfecae1d338bd342820284df2`、tree `7061a09ae45383eb823c6cb961b16078688667fe`。配布manifestのSHA-256は `3af5bfed62aac1bf157c017ef69f661685e06f9a71921d66b84baab51331b88f`。独立2回の候補構築でZIPとsidecarが一致した。正式名のZIPも候補とバイト一致。checker、CRC、展開後の全ファイル照合、オフラインスモークはPASS。

## FW-611-06 正式公開と受入同期

2026年12月29日 20:52 JSTに [v6.1.1](https://github.com/murayan1982/ai-character-framework/releases/tag/v6.1.1) を正式公開した。タグは上記の固定コミットを指す。正式配布物は `ai-character-framework_v6.1.1.zip`、684件、2,238,941 bytes。SHA-256は `7016c1b3aea1a63e7173725b49e7334370f68a32cd6da481ebe8ef40a16456d9`。同名の `.sha256` sidecarを添付し、公開先から再取得した両ファイルが検証済みの原本とバイト一致した。

今回のリリース承認による完了条件を満たし、FW-611-05・06を正式受入とする。VoiceMysteryのvendor更新、移行、アプリ実動作、実音声再生は別工程とする。
