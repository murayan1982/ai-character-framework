# AI Character Framework v6.1.0 ｜ タスクと受入試験

2026-12-28 · Phase 4 COMPLETED / ACCEPTED / CLOSED · Phase 5 COMPLETED / ACCEPTED / CLOSED · Phase 6 COMPLETED / ACCEPTED / CLOSED（3/3） · Phase 7 COMPLETED / ACCEPTED / CLOSED（5/5） · Phase 8 COMPLETED / ACCEPTED / CLOSED（4/4） · Phase 9 COMPLETED / ACCEPTED / CLOSED（2/2） · [要件](v610_requirements.md) / [ロードマップ](v610_roadmap.md)

全42件。正式受入42/42件（100%）、未承認0件。Phase 0〜9の全工程が完了し、FW-610は COMPLETED / ACCEPTED / CLOSED。最新公開版は6.1.0。公開rawはDISABLED。受入試験25/25群は各受入範囲でPASS。

| ID | 成果・確認内容 | 状態 |
|---|---|---|
| FW-610-0a | 基点とタグを照合し比較範囲を記録 | ACCEPTED |
| FW-610-0b | facadeから各エンジンまでの固定値と本文処理を追跡 | ACCEPTED |
| FW-610-0c | DRCの実経路と3アプリの版固定・利用APIを一覧化 | ACCEPTED |
| FW-610-0d | openai 2.31.0、google-genai 1.70.0と各社公式仕様で引数・上限・推論分・終了理由・usage・再試行・タイムアウトを照合 | ACCEPTED |
| FW-610-0e | WindowsのHEAD・origin/main・タグ・差分・既存テスト基点を記録 | ACCEPTED |
| FW-610-1a | 必須要件と試験対応の合意 | ACCEPTED |
| FW-610-1b | 対象外とアプリ責務の合意 | ACCEPTED |
| FW-610-2a | factoryの引数・検証順・例外を確定 | ACCEPTED |
| FW-610-2b | 要求単位の内部ストリーム、履歴、fallback、終端順を確定 | ACCEPTED |
| FW-610-2c | 終了理由・usage・失敗時本文の対応を確定 | ACCEPTED |
| FW-610-2d | 既存API、型、イベント、各アプリの差分を評価 | ACCEPTED |
| FW-610-2e | Fake入力と期待結果、回帰コマンドを確定 | ACCEPTED |
| FW-610-2g | モデル別引数、明示値優先、料金差、アプリ移行契約を2f前に整理 | ACCEPTED |
| FW-610-2f | D1〜D7を独立レビューし採否と残課題を記録 | ACCEPTED |
| FW-610-3a | セッション設定と送信前検証 | ACCEPTED |
| FW-610-3b | facade・factoryの伝達と既定値維持 | ACCEPTED |
| FW-610-3c | OpenAI引数の伝達 | ACCEPTED |
| FW-610-3d | Geminiの作成・再作成時の設定保持 | ACCEPTED |
| FW-610-3e | Grok引数の伝達 | ACCEPTED |
| FW-610-3f | 既定ルート両方の対応可否と伝達 | ACCEPTED |
| FW-610-3g | 3社のカタログと既定モデル解決を更新。3c〜3fと同時に整合確認 | ACCEPTED |
| FW-610-3h | モデル別の推論・温度・上限を送信直前まで検証 | ACCEPTED |
| FW-610-4a | 要求・試行単位の内部結果を分離 | ACCEPTED |
| FW-610-4b | 終了理由の正規化 | ACCEPTED |
| FW-610-4c | usageの個別欠損処理 | ACCEPTED |
| FW-610-4d | TextChatResultと成功判定の統合 | ACCEPTED |
| FW-610-5a | rawの本文保持と3メソッドの整合 | ACCEPTED |
| FW-610-5b | Geminiの追加要約抑止 | ACCEPTED |
| FW-610-6a | rawの直接指定限定・FW自動再送と切替の禁止・履歴隔離 | ACCEPTED |
| FW-610-6b | interrupt・reset・closeの競合処理 | ACCEPTED |
| FW-610-6c | 公開イベントと安全な例外分類 | ACCEPTED |
| FW-610-7a | 通信禁止のFake総合試験 | ACCEPTED |
| FW-610-7b | v6.0.0既存回帰と基点比較 | ACCEPTED |
| FW-610-7c | 公開API一覧・遅延import検証 | ACCEPTED |
| FW-610-7d | アプリ呼び出しの互換性検証 | ACCEPTED |
| FW-610-7e | 別途承認されたモデルだけ実測 | ACCEPTED |
| FW-610-8a | README・API一覧・契約文書の同期 | ACCEPTED |
| FW-610-8b | 既存会話と長文生成の移行例 | ACCEPTED |
| FW-610-8c | 配布候補の版・内容・ハッシュ照合 | ACCEPTED |
| FW-610-8d | 両アプリの移行案内と料金・動作差を記録。アプリ改修は別承認 | ACCEPTED |
| FW-610-9a | 差分と試験証跡の独立最終レビュー | ACCEPTED |
| FW-610-9b | 個別承認後の公開とタグ・配布物照合 | ACCEPTED |

## 受入試験案

Phase 7の総合試験は全25群とも NOT_RUN。改訂T610-15は6a、T610-17は6b、T610-19は6cの各受入範囲でオフライン合格。詳細設計2fの追加条件を各試験群に含める。通信禁止のFakeを使用し、3社共通項目は各社形式で実施。raw の期待値は詳細設計2fと2026-12-20の方針B改訂に従う。経路と切替は改訂後のD3を優先する。

| ID | 条件と期待結果 |
|---|---|
| T610-01 | 既存位置引数で生成し上限1,000と従来の感情処理を確認 |
| T610-02 | 明示Noneでも省略時と同じ引数・経路 |
| T610-03 | 0、負数、bool、文字列、浮動小数、既知超過、不正モードは送信0回 |
| T610-04 | 対応を模した3社で8,192が正しい引数に一度だけ設定される |
| T610-05 | characterの既定chatで両経路に同値。共通上限65,536と65,537を確認。片方が非対応なら送信前に失敗 |
| T610-06 | 会話1,000と生成8,192を交互・並行に実行し干渉なし |
| T610-07 | stopと非空本文だけraw成功。空白のみはempty_response |
| T610-08 | lengthなら閉じたJSONでも失敗。成功本文・完了イベントなし |
| T610-09 | 拒否、フィルター、中断、未知、終端欠損を別々に注入し要件表と照合 |
| T610-10 | usage全欠損、部分欠損、0を区別し合計を推算しない |
| T610-11 | 本文なしの終端と後続usageのみのチャンクで理由と使用量を保持 |
| T610-12 | [1]を各文字境界で分割しrawの返却内容が一致 |
| T610-13 | [smile]を含む文字列をrawで保持しcharacterでは従来処理 |
| T610-14 | 前後空白、改行、日本語を含む非空本文が完全一致 |
| T610-15 | rawは直接指定のみ。既定ルートをSDK生成前に拒否。直接指定ではFW生成試行最大1回、受信前後とも自動再送・切替0回。失敗履歴を混入させない |
| T610-16 | Geminiの11ターン目にrawで要約要求0回、会話は従来どおり |
| T610-17 | 例外・割り込み・close競合後に二重完了や遅延通知がない |
| T610-18 | 成功後に失敗・resetを挟み前回の理由、usage、部分履歴が混入しない |
| T610-19 | 偽の秘密値と本文を例外に埋め、公開診断・追加メタデータへの流出0件 |
| T610-20 | DRCの署名選択とprovider省略時のask文字列、既存3メソッド、Fake、manifest、SDKなしimport、イベント順、Voice・Motion・Realtime回帰を比較 |
| T610-21 | 既定4キー、providerのみ、chat、codeを比較。Grokの同名2役がnoneとlowに分かれ、明示値を上書きしない |
| T610-22 | 固定SDK 2.31.0 と偽のHTTP transportでLunaの送信JSONを捕捉。max_completion_tokensが1,000または8,192でmax_tokensとtemperatureは不在。none指定と非none時の禁止引数除外を確認 |
| T610-23 | Geminiはmax_output_tokens、Grokはmax_completion_tokensのみ。Grokのnoneとlowを識別し、他社専用設定の混入なし。非対応値は送信0件。SDK受理とサーバー受理を区別 |
| T610-24 | DesktopMinaで未指定・空白・明示・旧版固定を模擬。新版ではOpenAI既定がLuna。デモでは生成呼び出し0件 |
| T610-25 | VoiceMysteryで未指定・空白・明示・他社のモデル欠落を模擬。会話は1,000、生成のみ試験値8,192。両アプリの旧名設定・料金差・配布手順を照合 |

## 証跡の残し方

タスクごとに基点SHA、対象ファイル、試験ID、実行コマンド、合否と未実施件数、残課題、レビュー判断、承認範囲を記録する。実行不能は NOT_RUN とし、合格数に含めない。認証情報、生応答、実プロンプトは証跡に含めない。


## 受入台帳 ｜ 2026-12-16

- 0a・0b・0e は前回の独立レビュー判断を同期。main 4b1856cbc614226cbfef046f892282f5b5e57871、v6.0.0タグのコミット 61e15f62d1ecc5faee016abae82200f8de56c5dd。Windows報告では追跡差分・ステージ差分0、未追跡は第2稿3件のみ。第2稿のSHA-256は全件一致。第3稿の配置確認は別。
- 0c・0d はロードマップの静的調査と要件書の公式仕様照合を受入。Grokの絶対最大値は未確定。対応範囲の採否は2a・2g、固定SDKの送信形式は3h、実配備の動作確認は別枠。実サービスの対応を認定していない。
- Windows Python 3.12.0。D-01 既定openai 2.49.0、D-02 venv openai 2.32.0、D-03 venv google-genai 1.72.0。固定値は2.31.0と1.70.0。双方pip check成功。依存未変更。
- v6.0.0の828件合格は過去の記録。今回の実行・収集は0。将来の比較対象は scripts/run_v600_unit_tests.py と現行互換の検証。実接続operatorと過去の証跡用smokeの一括実行は含めない。
- 1a・1b は第3稿の配置報告後、利用者の承認により受入。機能16件、非機能9件と対象外範囲を確定。Windowsでの第3稿のハッシュは未照合。
- 2a〜2e・2gは[詳細設計](v610_api_design.md)に集約。2fは第4稿を要修正と判定。第5稿の詳細設計末尾にD1〜D7と試験の追加条件を記録。第5稿の修正案を利用者が承認。2a〜2gの7件を設計として受入。実装、環境変更、実API送信、Git操作、公開は未承認。

## Phase 2 完了記録

2026-12-16 ｜ FW-610-2a〜2g ACCEPTED / CLOSED ｜ 14/42件。Phase 3〜9は28件未承認。次は FW-610-3a READY / NOT_AUTHORIZED。

D1〜D7の最終判断は詳細設計の2fを参照。受入は設計記録に限定する。Windows側の第5稿・受入版のハッシュ、Gitへの反映、動作検証は未確認。本版では実装、依存変更、実API送信、コミット、push、公開を行っていない。

## Phase 3 受入記録

2026-12-16 ｜ FW-610-3a ACCEPTED / CLOSED ｜ 基点 `8ef8ef478a70636f41c2084444d98ff17a68b8c6`

| レビュー済みファイル | SHA-256 |
|---|---|
| `framework/text_generation_settings.py` | `aa44dde21b03a51c9de43a1f279bd10e1ced2b2a32f03976f1077beee98439c6` |
| `tests/test_text_generation_settings.py` | `5663447bac911b7bcf7a10a03de1e7a9ee4152a9ba7d2a7569122abca5773ee7` |

不変の内部設定モデル `TextGenerationSettings` で出力上限の明示指定を追跡する。入力値検証と解決済み上限の検証を分け、内部例外もそれぞれ `InvalidGenerationSettings` と `UnsupportedGenerationLimit` に分離した。

新規単体11/11 PASS、既存回帰828/828 PASS、全回帰839/839 PASS。独立レビューの単体試験は10/10 PASS。ルート公開APIは127件を維持し、新規モジュールのimport時にSDKがロードされないことを確認した。実API送信は0件。

### T610-01〜06 の単体検証範囲

| 試験 | 内部設定で確認した内容 | 未実施の統合検証 |
|---|---|---|
| T610-01 | 省略時は1,000、character | 既存位置引数と感情処理 |
| T610-02 | Noneと省略は同じ設定。明示1,000とは区別 | 送信引数と経路の一致 |
| T610-03 | 不正な上限・モードと既知上限超過を拒否 | 送信経路での呼び出し回数 |
| T610-04 | 明示8,192を保持 | 3社の送信引数への反映と回数 |
| T610-05 | 65,536と128,000の各上限で一致時は許可、1超過は丸めず拒否 | 両経路への同値伝達と片方が非対応の場合の送信前拒否 |
| T610-06 | 1,000と8,192の設定を交互・並行に生成して分離を確認 | 実セッションでの設定分離 |

公開Facadeへの接続は後続タスクで行う。次は FW-610-3b READY / NOT_AUTHORIZED。

### FW-610-3b 受入記録

2026-12-16 ｜ FW-610-3b・CORRECTIVE-R2 ACCEPTED / CLOSED ｜ 基点 `8b1c2878445bf37646dac2993b3f228c185ba96f`

| レビュー済みファイル | SHA-256 |
|---|---|
| `framework/facade.py` | `8fe9a504569efe328aca27490f0b3b46047672c0a0f44c7810e047eb10abe418` |
| `llm/factory.py`（作業ツリー・CRLF） | `aeb1c20604a623fa89fd5f3c6045f3659759168aada7c82e807fd3f015b35246` |
| `llm/factory.py`（Git index・LF） | `a09b964075ddde4054a89069337986f7759b436f6799e07cf2cbcbc63890dd90` |
| `tests/test_session_compatibility_control_b.py` | `8799fe5d0fc890f5b711962b6257aa3be2c1dfb92dbd27c9a830ec74d4599965` |
| `tests/test_text_generation_settings_integration.py` | `aa71561a5581d541aa533b1957226439f44a334a0e94ce2f1acb5697bba62bef` |

公開factory `create_text_chat_session` にキーワード専用の `max_output_tokens` と `response_mode` を追加し、セッションごとに不変の `TextGenerationSettings` を保持する。直接経路と既定ルートの全候補をSDK生成前に検証し、未対応の明示上限やrawを拒否する。設定を外した暗黙の再試行は禁止。ルート公開APIは127件、SDKは遅延importを維持した。

- R1 ｜ 既存署名テストの期待引数に2行だけ追加。既存assertの削除・緩和なし。
- R2 ｜ エンジン構築時の例外型の不一致を修正前に24ケースで再現し、修正後に解消。既存経路ではValueErrorのみFacadeProviderErrorに変換し、他の例外は従来どおり伝播する。新規設定経路では固定メッセージのFacadeProviderErrorに変換する。
- 新規統合14/14 PASS、3a単体11/11 PASS、全回帰853/853 PASS。独立レビュー13/13 PASS（依存部分を分離）。実API送信0件。

#### FW-610-3b の検証範囲

| 試験 | 確認済み（オフライン） | 未実施 |
|---|---|---|
| T610-01 | 既存4位置引数、既定1,000、旧factory呼び出し | 実生成時の感情処理 |
| T610-02 | Noneと省略で同じ設定・既定経路 | 実SDK送信引数の一致 |
| T610-03 | 不正入力をリソース読込前に拒否。未対応・上限超過時のエンジンロード0回 | 実エンジンの送信境界 |
| T610-04 | 直接経路で対応Fakeへ明示8,192を伝達 | 実プロバイダーへの設定反映と3社の実SDK送信引数・回数 |
| T610-05 | 既定ルートの両Fakeに同一設定を伝達。65,536を許可し、65,537や片方のraw非対応を両候補の生成前に拒否 | 本番モデル別の能力解決 |
| T610-06 | Fakeで並行作成したセッションの設定分離 | 実生成時の履歴・結果分離 |
| T610-19 | 不正入力と新規設定の構築例外で偽の秘密値・本文を公開メッセージに含めない | 生成中の診断・追加メタデータ |
| T610-20 | 公開署名、旧呼び出し、Fake、manifest、SDK未ロード、既存回帰 | DRCなど個別アプリとの統合 |

raw本文処理、終了理由、usageの取得は未実施。Phase 3 IN_PROGRESS。次は FW-610-3c READY / NOT_AUTHORIZED。

### FW-610-3c 受入記録

2026-12-16 ｜ FW-610-3c ACCEPTED / CLOSED ｜ 基点 `04e075be407a45c751cd4c752fc663e89d197209`

| レビュー済みファイル | Git blob SHA-256（LF） |
|---|---|
| `llm/openai_engine.py` | `639fd301a3335c14d4e067c7e55ba87a0222b9095bd26649f6bbbe677665628b` |
| `llm/factory.py` | `fb4b4c8d58bf3a4aed9808514514f55efe88cad48308416ec8e1769cd1e56b85` |
| `tests/test_openai_generation_settings.py` | `942eed1b007103dce80ec5d8610586fde5df6ffb8f9d2f15ed679975bf322873` |

provider が `openai`、model が `gpt-6-luna` に完全一致する場合に出力上限を有効化した。Lunaでは省略・None時の1,000トークンと明示値1、1,000、8,192、128,000を `max_completion_tokens` に渡し、128,001以上は送信前に拒否する。`reasoning_effort="none"` を指定し、`temperature` と `max_tokens` は送信しない。

既存OpenAIモデルの送信形式と既定モデルを維持した。交互・並行送信でセッション設定の分離を確認し、リセット後も設定を保持する。SDKの遅延importとルート公開API127件を維持した。

- Codexのオフライン検証 ｜ 新規10/10 PASS、既存回帰853/853 PASS、全回帰863/863 PASS。レビュー済み3ファイルのSHA-256一致。実API送信0件。
- ChatGPT Webの正式レビュー結果（提供記録） ｜ 独立抽出テスト6/6 PASS。
- 送信引数の確認はFake SDKまで。実プロバイダー通信、実SDKとの送信互換性、Gemini、Claude、rawモード、既定モデル切替の検証は未実施。

#### FW-610-3g への申し送り

既定モデル変更時に以下のテストの期待値を再確認・更新する。

- `test_production_rejects_extensions_before_loading`
- `test_capabilities_are_exact_and_provider_specific`
- `test_rejection_before_engine_load`

Phase 3 IN_PROGRESS。次は FW-610-3d READY / NOT_AUTHORIZED。

### FW-610-3d 受入記録

2026-12-16 ｜ FW-610-3d ACCEPTED / CLOSED ｜ 基点 `1e2a164ec928c936638dfaf30a0397117aa38b0f`

| レビュー済みファイル | Git blob SHA-256（LF） |
|---|---|
| `llm/gemini_engine.py` | `c355ac1ec6b6d03a67fcfe85e0b68fe698b6d710352c0f0a8959bca1b6a33e4a` |
| `llm/factory.py` | `e7d2e8f82087b2f0b8056c11ca112a8ae3cf2836ee75251f092a670a0d4b3e50` |
| `tests/test_text_generation_settings_integration.py` | `9b4d36dda5a4e2576907c6b6ca23ba9d32a9d170fb89d0e2a7d1179a372d551d` |
| `tests/test_gemini_generation_settings.py` | `a0021eae96053a4a646abe29c844048004810402d1bcd30730eca0f532c01852` |

provider が `google`、model が `gemini-3.1-flash-lite-preview` に完全一致する場合に、セッション別の出力上限を `max_output_tokens` に渡す。省略時は1,000トークンを維持し、明示値1、1,000、8,192、65,536に対応した。65,537以上と未知モデルへの明示上限は送信前に拒否する。

初回チャット作成時に設定を反映し、`reset_session` 後と11ターン目の気分要約後も設定を保持する。セッション間の設定分離を確認した。既存の `temperature`、`system_instruction`、感情処理、ストリーミング、SDKと秘密情報の遅延import、ルート公開API127件、OpenAI Lunaの既存能力と既定モデルを維持した。

既定のGemini → Grok経路では、Grokが明示上限に未対応のため、明示上限の指定を両エンジンの生成前に拒否する。

- Codexのオフライン検証 ｜ 新規11/11 PASS、既存回帰863/863 PASS、全回帰874/874 PASS。レビュー済み4ファイルのSHA-256一致。実API送信0件。
- ChatGPT Webの正式レビュー結果（提供記録） ｜ 独立抽出・追加試験8/8 PASS。気分要約失敗時の設定保持を含む。
- 実Gemini SDKのシリアライズ、実サービスでの上限受理、Grokへの明示上限伝達、既定fallback両候補への設定反映、rawモード、終了理由、usageの検証は未実施。

#### FW-610-3e への申し送り

Grok対応時に既定経路の両候補への明示上限伝達を検証し、以下のテストの期待値を再確認する。

- `test_production_rejects_extensions_before_loading`
- `test_default_route_checks_grok_before_loading_gemini`

Phase 3 IN_PROGRESS。次は FW-610-3e READY / NOT_AUTHORIZED。

### FW-610-3e 受入記録

2026-12-16 ｜ FW-610-3e ACCEPTED / CLOSED ｜ 基点 `28f4a8f045c5a107d6d4d77c9b8ae101c387e2b3`

| レビュー済みファイル | Git blob SHA-256（LF） |
|---|---|
| `llm/factory.py` | `71043eb9ada050b03b90b5a46c2360a738e81e99fa6524caa4e003101160f920` |
| `llm/grok_engine.py` | `7332be9dc9206a64c320e8c5801ab486372c56c19494a8564ec03a7ba55cdeb1` |
| `tests/test_grok_generation_settings.py` | `b5d6cfd3ea3a04f5fbf2c0bf7d4e288b674ddaf5ea0ce2eaa6dee46b57ff0d9b` |

provider が `xai`、model が `grok-4.3` に完全一致する場合に、セッション別の出力上限を `max_completion_tokens` に渡す。省略時は1,000トークンを維持し、明示値1、1,000、8,192、65,536、128,000に対応した。128,001以上は送信前に拒否する。D1に基づくFWの初期対応範囲は1〜128,000。上限は暫定値で、実サービスの絶対最大値は未確認。

Grok 4.3の直接指定ではカタログの登録順にかかわらず `reasoning_effort` を省略する。旧Grokモデルと未知モデルは省略時の `max_tokens=1000` を維持し、明示上限を拒否する。現行の `grok_fast` は旧モデルのため、既定のGemini → Grok経路でも明示上限を両エンジンの生成前に拒否する。

既存の `temperature`、system instruction、ストリーミング、感情処理、会話履歴を維持した。セッション間の設定分離と `reset_session` 後の設定保持を確認した。SDKと秘密情報を遅延importし、新規経路の例外情報を保護した。設定を除外した暗黙の再送はない。ルート公開API127件、OpenAIとGeminiの既存能力、既定モデルを維持した。

- Codexのオフライン検証 ｜ 新規13/13 PASS、既存回帰874/874 PASS、全回帰887/887 PASS。レビュー済み3ファイルのSHA-256一致。実API送信0件。
- ChatGPT Webの正式レビュー結果（提供記録） ｜ 独立抽出・追加試験8/8 PASS。出力上限境界、旧モデル互換性、不正設定の事前拒否、並行セッション分離、SDK失敗時の送信回数、タイムアウト時の例外型維持を含む。
- 実SDKシリアライズ、実サービスでの上限受理、既定fallback両候補への設定反映、カタログ役割別のnone / low送信、rawモード、終了理由、usageの検証は未実施。

#### FW-610-3f〜3h への申し送り

3fでは対応済みモデルを使って既定経路の両候補への設定伝達と事前検証を確認する。3hでは固定SDKの送信引数を検証する。3gのカタログと既定モデルの更新時には、以下を含む既存テストの期待値を再確認する。

- `test_production_rejects_extensions_before_loading`
- `test_default_route_checks_grok_before_loading_gemini`
- `test_facade_preflight`
- `test_default_route_without_limit`

Phase 3 IN_PROGRESS。次は FW-610-3f READY / NOT_AUTHORIZED。

### FW-610-3f 受入記録

2026-12-16 ｜ FW-610-3f ACCEPTED / CLOSED ｜ 基点 `e74c125e132224b17d03e208a3577c65c436e56d`

| レビュー済みファイル | Git blob SHA-256（LF） |
|---|---|
| `tests/test_default_route_generation_settings.py` | `b88b58d633e46c71cb988bacb3a179dd615311754aa464011dab66fba234b9c7` |

既定のGemini → Grok経路をオフラインで統合検証した。テスト用カタログで一時的に `gemini-3.1-flash-lite-preview` と `grok-4.3` を組み合わせ、公開Facadeから実際のfactory、両Engine、FallbackLLMを通して両社のFake SDKで送信引数を確認した。本番コード変更0件、既存テスト変更0件。

共通対応範囲は1〜65,536。省略・Noneでは1,000を維持し、明示値1、1,000、8,192、65,535、65,536を両候補に同じ値で伝達した。65,537以上と、片方または両方が明示上限に非対応の場合は送信前に拒否した。不正設定時は両エンジンと両SDKクライアントの生成が各0回だった。

primary成功時のfallback送信は0回。本文生成前にprimaryが失敗すると同じ上限をfallbackに渡し、両候補の失敗時に追加再送はなかった。直接指定時の暗黙の切替もなかった。公開 `reset()` 後と11ターン目の気分要約によるチャット再作成後の設定保持、3セッションの交互・並行利用時の設定分離を確認した。

現行本番カタログの `grok_fast` は旧モデルのため、既定経路では省略・Noneの既存動作を維持し、明示上限を引き続き拒否する。本番カタログの更新は3gで実施予定。

- Codexのオフライン検証 ｜ 新規統合11/11 PASS、既存回帰887/887 PASS、全回帰898/898 PASS。レビュー済みテストのSHA-256一致。実API送信0件。
- ChatGPT Webの正式レビュー結果（提供記録） ｜ 独立統合試験11/11 PASS。独立環境ではルートパッケージの公開関数にFacade実体を直接割り当てて検証した。
- 実SDKのシリアライズ、実サービスでの上限受理、本番カタログ更新後の両経路への設定反映、Grokのカタログ役割別推論設定、rawモード固有のfallback条件、終了理由、usageの検証は未実施。

#### FW-610-3g への申し送り

既定モデルとカタログの更新時に、3a〜3eからの申し送りに加えて以下のテストの期待値を再確認する。旧モデルを明示指定した場合の互換性検証は維持する。

- `test_production_defaults`
- `test_production_rejects_explicit_limits`

Phase 3 IN_PROGRESS。次は FW-610-3g READY / NOT_AUTHORIZED。

### FW-610-3g 受入記録

2026-12-16 ｜ FW-610-3g ACCEPTED / CLOSED ｜ FW-610-3g-CORRECTIVE-R1 ACCEPTED / CLOSED ｜ 基点 `06db22d9da95fc04aeda342d665d519a2a826e6e`

| レビュー済みファイル | Git blob SHA-256（LF） |
|---|---|
| `framework/facade.py` | `05c0fca3c0da08840d44e23d6c7fb47d2f79555e65e01a32ca04007366ddeb77` |
| `llm/builder.py` | `b84984ba057f55f82bbffd6c5fbba4a1dc45e12df947784c4e44b39c5fb1b6e5` |
| `llm/factory.py` | `feedb011d3c4dc3b0c2f694256390e4b5c8252c9d1f5bc27a96219b0dbef396a` |
| `llm/grok_engine.py` | `66e23b2e58f4519c5fe8ae3f813af969bae04c1905590793e360cb67991db155` |
| `registry/llm.py` | `80257abfcbe7715424dee5a407975f03ed5b5ee8a42baee29c3af99594c273c3` |
| `scripts/smoke_public_facade.py` | `b9a277e101cd22305c3f46f3d8fe69d15534abef7caca5bb9beba2c1bd4bf99a` |
| `tests/test_default_route_generation_settings.py` | `6671e5db0d74e4f12eef5844c1312ae94ff10739bb0366488260c67421a88482` |
| `tests/test_gemini_generation_settings.py` | `05f30a2bcf8903e1f42ecf61ce5fa6b5a7129afe59eff5e629f9e78739535be0` |
| `tests/test_grok_generation_settings.py` | `9e0785e237bef89b1e47b157107a71100c27f3bf53fceb4cbeb0025d066a6ea7` |
| `tests/test_llm_catalog_migration.py` | `2b2b83e4b151349601f50a579af4f92ab5614c3d7f2affa5a1b831f905042a00` |
| `tests/test_openai_generation_settings.py` | `96054837941b3b30a044ab9c7deeda038eae2bf4488a910993181676e8fe18f8` |
| `tests/test_text_generation_settings_integration.py` | `8c3c2833152f09984c56b9ee19889ede95e7d2e2fcd4502fa6572d050b0272af` |

既存4キーを維持し、`openai_fast` は `gpt-6-luna`、`gemini_fast` は `gemini-3.1-flash-lite`、`grok_fast` と `grok_reasoning` は `grok-4.3` に移行した。既定ルートは chat（gemini_fast → grok_fast）、code（grok_fast → gemini_fast）を維持した。

providerのみの指定では登録順に依存せず既定キーを明示的に解決する。Grokの推論設定は `grok_fast` で `reasoning_effort=none`、`grok_reasoning` で `reasoning_effort=low` とし、モデル直接指定時は省略する。Gemini正式版の出力上限能力を追加し、旧Previewの能力も維持した。旧モデルの明示指定は自動置換しない。既定経路の両候補に同じ上限を渡し、共通上限65,536を維持した。65,537以上は事前に拒否し、設定を外した暗黙の再送はない。

ルート公開API127件、公開factory署名、TextChatSessionInfo公開フィールド、既存位置引数の互換性を維持した。RouterLLMを遅延importし、registry静的検証時に秘密情報とSDKを読み込まないことを確認した。音声入力モデルは変更していない。

#### scripts/smoke_public_facade.py の期待値

- Scope Amendment R1 APPLIED ｜ BLOCKER-01 RESOLVED ｜ OpenAI既定モデルを `gpt-6-luna` に更新した。
- Scope Amendment R2 APPLIED ｜ BLOCKER-02 RESOLVED ｜ 既存公開契約に合わせて `supports_close` を `True` に更新した。
- 合計追加2行、削除2行。既存検証の削除・緩和なし。

#### CORRECTIVE-R1

- FINDING-01 RESOLVED ｜ DEFAULT_LLM_KEYSの誤設定で別providerへ解決される問題を修正した。独立した既定キー対応契約と解決後のprovider一致を検証する。異なるproviderへの割当、Grok既定役割の誤り、必須providerキー欠落、不正キー型、カタログエントリのprovider不一致をSDKクライアント生成前に拒否する。正当な直接モデル指定には干渉しない。
- FINDING-02 RESOLVED ｜ 前回報告本文のコード改行差によるハッシュ差異を再現した。修正後の `tests/test_llm_catalog_migration.py`（15,147 bytes、304行、LF、15テスト）はChatGPT Webで実ファイルを直接照合し、SHA-256の完全一致を確認した。

#### 検証結果と申し送り

- Windows側の実行報告 ｜ 既存回帰898/898 PASS、3g初回新規統合11/11 PASS、CORRECTIVE-R1追加4/4 PASS、3g統合15/15 PASS、逆順15/15 PASS。公開API127件を含む複合試験と全回帰913/913 PASS。公開Facade smoke PASS、live LLM checkのみ意図どおりSKIP。レビュー済み12ファイルのSHA-256一致。実API送信0件。
- ChatGPT Webの正式レビュー結果（提供記録） ｜ 独立環境で公開関数にFacade実体を直接割り当て、独立抽出統合試験14/14 PASS、遅延import追加確認PASS。
- 未検証 ｜ 固定SDKによるHTTP送信JSONのシリアライズ、実サービスでのモデル名と上限値の受理、Grok推論設定とtemperatureの実サービス互換性、SDK内部の通信再試行、実サービスの絶対最大出力値、rawモード、終了理由、usage、DesktopMinaとVoiceMysteryへの新FW適用。

Phase 3 IN_PROGRESS。次は FW-610-3h READY / NOT_AUTHORIZED。固定SDKの送信引数を検証する。

### FW-610-3h 受入記録

2026-12-16 ｜ FW-610-3h ACCEPTED / CLOSED ｜ 基点 `91415b40a3dd4a33c236a4389c184ccc0549cd9f`

| レビュー済みファイル | Git blob SHA-256（LF） |
|---|---|
| `tests/test_llm_sdk_serialization.py` | `bf2896546c619300b5c9fb97c339fae50ca89545e5c72c2ad8f3e6a7d04a5cbf` |

現行FWの対応範囲で正式受入とした。OpenAI SDK 2.31.0とGoogle GenAI SDK 1.70.0を使用し、GrokはOpenAI互換経路を通した。実SDKがシリアライズした送信JSONをFake HTTP transportで捕捉し、Fake HTTP応答からFWで本文を取得した。実プロバイダー通信なし。

- OpenAI ｜ `gpt-6-luna` の既定解決・直接指定で `max_completion_tokens` に省略時1,000、明示8,192と128,000を伝達した。`reasoning_effort=none` を送り、`temperature` と `max_tokens` はキー自体を除外した。128,001はHTTP送信前に拒否し、旧モデル直接指定の互換性も維持した。
- Gemini ｜ 既定の `gemini-3.1-flash-lite` で `max_output_tokens` を `generationConfig.maxOutputTokens` に変換し、省略時1,000、明示8,192と65,536を伝達した。65,537はHTTP送信前に拒否した。reset後も8,192を保持し、旧Preview直接指定の互換性と他社専用引数の非混入を確認した。
- Grok ｜ `grok-4.3` の `max_completion_tokens` に省略時1,000、明示8,192と128,000を伝達した。`grok_fast` は `reasoning_effort=none`、`grok_reasoning` は `reasoning_effort=low`、モデル直接指定ではキーを除外した。128,000はFW側の暫定対応上限。128,001はHTTP送信前に拒否し、旧Grokの送信形式を維持した。
- 既定fallback ｜ 上限8,192でGemini成功時のGrok送信は0回。GeminiがHTTP 503を返すとFWが同じ8,192をGrokへ渡し、両候補のHTTP要求は各1回だった。65,537では両候補とも0回。SDK内部再試行とFWのfallbackを区別するため、テスト専用にOpenAI互換経路は `max_retries=0`、Geminiは `attempts=1` とした。
- 隔離と通信防止 ｜ テストごとに独立したPython子プロセスへ環境変数を限定して引き継ぎ、Fake認証情報とFake HTTP transportを使用した。socket接続、名前解決、Google認証情報の自動取得を遮断し、SDKクライアントの終了とpatch・通信防止ガードの復元を確認した。

#### 検証結果と受入範囲

- Windows側の実行結果 ｜ 固定SDKの送信JSON生成を確認した。新規8/8 PASS、逆順8/8 PASS、既存回帰913/913 PASS、全回帰921/921 PASS。公開Facade smoke PASS、live LLM checkのみ意図どおりSKIP。レビュー済み実ファイルのSHA-256一致。本番コード変更0件、既存テスト変更0件、実API送信0件。
- ChatGPT Webの正式レビュー結果（提供記録） ｜ 独立環境では対象固定SDKが未導入のため、HTTP捕捉処理とJSON検証ロジックを対象に追加試験を実施し、9/9 PASS。
- 未検証 ｜ T610-22のLuna非none推論設定は現行FWがnone固定で本番経路が存在しないため、受入範囲外とした。実サービスによるモデル・上限値の受理、Grokの推論設定とtemperatureの実サービス互換性、本番SDK既定の通信再試行回数、実認証・実通信・実サービス応答は未確認。

### Phase 3 完了記録

2026-12-16 ｜ Phase 3 COMPLETED / ACCEPTED / CLOSED

正式受入8/8件。回帰テストは開始前828件から完了時921件へ93件増加した。全体進捗は全42件中ACCEPTED 22件、NOT_AUTHORIZED 20件（52.4%）。

- FW-610-3a ｜ セッション設定と送信前検証
- FW-610-3b ｜ Facade・factoryの設定伝達と既定値維持
- FW-610-3c ｜ OpenAI出力上限対応
- FW-610-3d ｜ Geminiの作成・再作成時の設定保持
- FW-610-3e ｜ Grok引数の伝達
- FW-610-3f ｜ 既定ルート両方の対応可否と伝達
- FW-610-3g ｜ 3社のカタログと既定モデル解決の更新
- FW-610-3h ｜ 固定SDKによる送信直前の引数検証

3社でセッション別の出力上限指定に対応し、既定1,000トークンと既定fallback両経路の上限を保持した。既定モデルを移行し、Grokの役割別推論設定を含めてモデル別に送信引数を選択する。不正設定は送信前に拒否し、固定SDKで送信JSONを検証した。既存公開API127件と後方互換性を維持した。

Phase 3の受入は、実プロバイダーへの接続確認やv6.1.0全体のリリース承認を意味しない。

#### Phase 4 への申し送り

Phase 4 READY / NOT_AUTHORIZED。次は FW-610-4a READY / NOT_AUTHORIZED（要求・試行単位の内部結果を分離）。

Phase 4以降に、要求と個別試行の結果分離、終了理由の取得・正規化、出力上限到達・拒否・中断・理由不明の識別、usage取得、rawモードと固有のfallback条件、部分応答の取り扱い、利用アプリへの新FW適用、実プロバイダー検証、リリース準備を引き継ぐ。

### FW-610-4a 受入記録

2026-12-17 ｜ FW-610-4a ACCEPTED / CLOSED ｜ 基点 `251f11f89d190bd5d6d48812b49e5b96d73c8361`

| レビュー済みファイル | Git blob SHA-256（LF） |
|---|---|
| `framework/_text_generation_result.py` | `70611d8cc538d9fefe5348d5633f68b5e52978ee708648b7cbf6ecd6f344b2c8` |
| `framework/facade.py` | `244f15cdc1a33ee96e76fae5f40c2af2903da470d1c74b0882d0fbdbfcc29536` |
| `llm/fallback_llm.py` | `c38a72fe546f85ae6305aa62e8a272c8bc835c09e385bbeee642e23eff1f8705` |
| `llm/openai_engine.py` | `8550c4b3a3666c4e88fa47f2ae784a5a81303de6440d48a777342a4fc3cc2942` |
| `llm/gemini_engine.py` | `c8d826fbeb1afd13a8f92426650cc6e93ed58d016f7b6710b79862550108bb90` |
| `llm/grok_engine.py` | `7682978cfff88ee03841c15b1a150d7b8a4bd56310c6e81e4790b8060c33107e` |
| `tests/test_text_generation_attempts.py` | `3a76cf354c5f794b61e31ef4e4c98fe5d89ad37512cc392ae0cc7a240762cfc2` |

公開3入口の生成呼び出しを各1要求として扱い、既存のSessionId・TurnId・GenerationIdと要求内の試行番号で結果を分離した。各試行のタグ処理前本文、未正規化の終了情報・usage、実行状態を不変のスナップショットにし、最終試行の欠損を先行試行の値で補わない。reset・close後の旧試行からの遅延観測を破棄し、例外や途中終了でも収集器を解放する。

#### 修正の正式受入

- FW-610-4a-CORRECTIVE-R1 ACCEPTED / CLOSED ｜ FINDING-01 RESOLVED。OpenAI・Grokのusage付き空choicesでも既存characterの失敗判定とfallback条件を維持した。FINDING-02 RESOLVED。直接指定の旧Engineに新たなcloseを転送せず、解放時例外の公開伝播を防いだ。
- FW-610-4a-CORRECTIVE-R2 ACCEPTED / CLOSED ｜ FINDING-03 RESOLVED。ルート内のprimary・fallbackでは処理中の旧Engineを解放する。解放時例外だけを隔離し、基点で発生していた意図しないfallback起動と例外詳細の出力を防ぐ変更を正式受入範囲に含めた。通常の生成例外と切替条件は維持した。

#### 検証結果と申し送り

- Windows側のオフライン検証 ｜ 新規32/32 PASS（4a 18件、R1 7件、R2 7件）、既存回帰921/921 PASS、全回帰953/953 PASS。公開Facade smoke PASS、live LLM checkのみ意図どおりSKIP。ルート公開API127件、`TextChatResult` 既存6フィールドを維持。実API送信0件。
- ChatGPT Webの正式レビュー結果（提供記録） ｜ 独立再実行32/32 PASS、追加の単独FallbackLLM検証4/4 PASS。
- T610-06・T610-18 ｜ 4aでは1,000と8,192の交互・並行要求および失敗・resetを挟む連続要求での内部結果分離に限って受け入れた。正規化後の終了理由・usage、rawの部分履歴隔離を含む後続の統合検証は未実施。
- 4b以降の未実施事項 ｜ 終了理由の正規化、usageの個別欠損処理、公開結果と成功判定の統合、raw本文と固有のfallback条件、履歴の復元、通知・中断・closeの競合制御、実プロバイダー検証。

Phase 4 IN_PROGRESS。正式受入23/42件（54.8%）、未承認19件。次は FW-610-4b READY / NOT_AUTHORIZED（終了理由の正規化）。

### FW-610-4b ｜ 終了理由のプロバイダー間正規化

2026-12-17 ｜ FW-610-4b ACCEPTED / CLOSED ｜ FW-610-4b-CORRECTIVE-R1 ACCEPTED / CLOSED

基点 `c2091c82871e66ab28ac0867f39386062e7b1e92`。実装・試験は変更許可範囲内の以下6ファイルに限定した。CORRECTIVE-R1は4bの修正工程として扱い、タスク数に加算しない。

| レビュー済みファイル | LF正規化SHA-256 |
|---|---|
| framework/_text_finish_reason.py | e865935e706cca2617cf83c3aef3a0015cd13ef29a320ab548943cf64c5592e2 |
| framework/_text_generation_result.py | b0f34468d0d00ff077bc7730de0da880b4af720e692bd969e2dee3d1bf6dc30b |
| llm/openai_engine.py | 274115cc4160a0f2c513e934c4d9fe231c3d7a0016d33a19c300abce31107ca6 |
| llm/gemini_engine.py | c504707378de62a02dad99eadead02ed76738daa207c70134aa230d47f756c6b |
| llm/grok_engine.py | 029a51aeeeb21039a47686520ea71cc13762910359f9d1fd5a4ac722b4e126a6 |
| tests/test_text_finish_reason.py | af91c2993df077dc67deda78690be2e2d8d39034c3fda2e8751896b42bcc3b6b |

#### 受入内容

- OpenAI、Gemini、Grokの終了理由を内部共通値 `stop`、`length`、`refused`、`content_filter`、`interrupted`、`error`、`unknown` で扱う。4aの要求・試行分離と不変スナップショットを維持した。
- 安全性フィルター、明示的な拒否、不整合（矛盾・未知値・未対応ツール要求）、一貫したstopまたはlengthの順に優先する。中間チャンクの欠損は矛盾とせず、理由が欠損したままならunknownとする。
- プロバイダー由来の理由を保持し、試行状態を反映した理由と分離した。completedでは観測結果を採用し、stop観測後のSDK例外を含むfailedはerror、cancelledはunknownとする。cancelledからinterruptedを推測しない。

#### CORRECTIVE-R1

- FINDING-01 RESOLVED ｜ 候補index切替時の不整合を元のindexへの復帰後も保持する。先に観測した安全性フィルター・拒否を優先し、stop・lengthだけでは確定せずunknownとする。従来のcharacter本文は維持した。
- FINDING-02 RESOLVED ｜ Geminiの選択候補に含まれる明示的なfunction_callを、本文取得前に未対応の続行要求として検出する。
- FINDING-03 RESOLVED ｜ OpenAI・Grokのdelta取得例外時も取得可能な終了理由とusageを保持し、従来の例外伝播を維持する。

#### 検証記録

- Windows Codex ｜ 既存正式受入回帰953/953 PASS。初回4b試験16件とCORRECTIVE-R1追加8件で4b関連24/24 PASS。既存回帰に含まれる4a関連32/32 PASS。全回帰977/977 PASS、公開Facade smoke PASS。公開API127件、TextChatResult既存6フィールドを維持。実API送信0件。
- ChatGPT Web独立再レビュー ｜ 最新6ファイルのSHA-256は6/6一致。関連モジュールを抽出し、公開入口にFacade実体を割り当てて実行した。4a関連独立抽出試験32/32 PASS、4b関連独立抽出Fake試験22/22 PASS、独立抽出回帰合計54/54 PASS。独立追加試験8/8 PASS、AC-4b-01〜09は9/9 PASS。FINDING-01〜03 RESOLVED、未解消指摘0件。
- 固定google-genai SDKの2試験、全977件の回帰、完全な公開Facade smokeはWindows側で検証した。ChatGPT Webの独立実行範囲には含めない。

#### 受入範囲と次工程

FR-610-06およびT610-07・T610-09・T610-11のうち、内部終了理由の取得・正規化に対応する範囲のみ正式受入とする。4aまでの既存受入範囲は変更しない。

未実施・未検証 ｜ usageの個別欠損・0・不正値の正規化、公開TextChatResultへの終了理由・usage追加、rawモード固有の成功判定・本文処理・fallback条件、履歴復元、通知・中断・reset・closeの競合制御、明示的なinterrupted判定、実サービスとの通信による互換性検証。

Phase 4 IN_PROGRESS。正式受入24/42件（57.1%）、未承認18件。次は FW-610-4c READY / NOT_AUTHORIZED（usageの個別欠損処理）。

### FW-610-4c ｜ usageの個別欠損処理

2026-12-17 ｜ FW-610-4c ACCEPTED / CLOSED ｜ 基点 `2a05d8569b0aecebff5af5240d1f254c18351127`

#### 正式受入前の照合

| レビュー済みファイル | LF正規化SHA-256 |
|---|---|
| framework/_text_usage.py | 8d8991c0c81b64ed1f7bc505aaba8123b222b820f5ff6256b9b04e86784b9a98 |
| framework/_text_generation_result.py | 58a0b9b4ee69a8f68ed44247075f175ef9f46b13f8862b0af0e949424358ecd7 |
| tests/test_text_usage.py | d5d2a76146d20aac6efd3b472f72bdfa617a81d3f03b5f006754e0af4a8ede1a |

AC-4c-12 PASS。Windows作業ツリーの3ファイルが承認値と完全一致し、指定外差分は0件。実装・オフライン検証の実行記録、Fakeによる通信遮断、公開Facade smokeのlive検証スキップを照合し、実API送信0件を確認した。

#### 受入内容

- 内部専用の不変型 `_TextUsage` を追加した。入力・出力・合計にはOpenAIとGrokの `prompt_tokens`・`completion_tokens`・`total_tokens`、Geminiの `prompt_token_count`・`candidates_token_count`・`total_token_count` をそれぞれ対応付ける。
- `type(value) is int and value >= 0` の値だけを採用し、明示的な0と欠損を区別する。全項目欠損なら `usage=None` とする。項目ごとに最後の有効値を保持し、後続の欠損・不正値では消去しない。加算、逆算、最大値採用、独自補完を行わず、推論量などの二重加算を防ぐ。
- 要求・試行・セッションごとに分離し、失敗・取消時も確定時点までの観測値を保持する。先行試行の値を引き継がない。4a・4bと各修正工程の契約を維持し、不変スナップショットの確定後は遅延観測を破棄する。公開API127件とTextChatResult既存6フィールドを維持した。

#### 検証記録

- Windows Codex ｜ 既存正式受入回帰977/977 PASS、4c新規試験18/18 PASS、全回帰995/995 PASS。公開Facade smoke PASS、live LLM checkは意図どおりSKIP。実API送信0件。
- ChatGPT Web独立レビュー ｜ 関連モジュールを抽出し、公開入口をFacade実体に割り当てて検証した。4a関連32/32 PASS、4b関連22/22 PASS、4c独立再実行18/18 PASS、独立抽出回帰合計72/72 PASS。4b独立追加試験再実行8/8 PASS、4c独立追加試験8/8 PASS、独立実行総数88/88 PASS。修正指摘0件、実API送信0件。AC-4c-01〜11 PASS。AC-4c-12は上記の残存照合成功後にPASSとした。
- 固定SDKを必要とする4bの2試験、全995件の回帰、完全な公開Facade smokeはWindows側で検証した。ChatGPT Webの独立実行範囲には含めない。

#### 受入範囲と次工程

FR-610-08、T610-10、T610-11のうち、内部usageの取得・保持・正規化に対応する範囲のみ正式受入とする。空choicesのusage専用チャンクは従来のcharacter失敗動作を維持し、取得済みusageを内部結果に保持する範囲で受け入れた。4a・4bの既存受入範囲は変更しない。

未実施・未検証 ｜ 公開TextChatUsage型の追加、TextChatResultへのfinish_reason・usage追加、公開結果と成功判定の統合、raw本文処理、raw経路のusage専用終端チャンクの正常処理、raw固有のfallback条件、履歴復元、通知・中断・reset・closeの競合制御、実サービスとの通信による互換性検証。

Phase 4 IN_PROGRESS。正式受入25/42件（59.5%）、未承認17件。次は FW-610-4d READY / NOT_AUTHORIZED（TextChatResultと成功判定の統合）。

### FW-610-4d ｜ TextChatResultと成功判定の統合

2026-12-17 ｜ FW-610-4d、FW-610-4d-CORRECTIVE-R1 ともに ACCEPTED / CLOSED。FINDING-01〜03 は RESOLVED。R1 は4dに含めて計上。

基点 `b4c0fbd1112aa217b255ed5761f6368ef539364c`。ChatGPT Webで初回・R1両レビューZIPのSHA-256が一致。WindowsでR1と作業ツリーの6/6件が一致。

| レビュー済みファイル | SHA-256（LF正規化） |
|---|---|
| framework/text_chat_result.py | 9cb32e92775e1f21376f8605fdce137830b0427aa547d3e9fc35afef49928ff4 |
| framework/facade.py | 6eb8a2fdb4e29a074dfcdf16bde2936fb7b0d1276ae22bb7ee875a3171f950f5 |
| framework/_text_result_policy.py | 4b564d2d0fb66e68f4a696f326ed3c57403685da824fdf1c2be816c4b885b940 |
| tests/test_text_generation_attempts.py | 19c1c009fc739c4502c51a55640b436e5d376d08501a8f2b8878c29d3acac0f8 |
| tests/test_text_usage.py | 3006f9e9b54b89fdc9e7bf7bc516ddfd0614549271454facd60c1d00eb40d3be |
| tests/test_text_chat_result_integration.py | eb04f836363ff9c72400dfd6a47024c2c7793ef8f508ad4a62b60a87a59cdd6c |

#### 受入内容

- TextChatResultにキーワード専用の finish_reason（既定 unknown）と usage（既定 None）を追加。旧6位置引数、__match_args__、旧6項目による等価性・hash・repr、9種類のoutcome、既存3生成メソッド、interruptedのretryable=Trueを維持。fields/asdict/astupleは8項目。
- 公開TextChatUsageは結果モジュールのみで公開し、内部型から独立した不変値型とした。0を含む非負の厳密なintを保持し、欠損・不正値・boolは項目ごとにNone、全欠損なら結果のusage=None。最終試行からのみ転記し、再集約・再送信なし。
- 要求ごとに確定したスナップショットを渡し、標準経路と既存の上書き・旧Fake経路を分離。失敗・取消時も観測値を保持し、観測不能時はunknown/None。要求間・セッション間・再入時の混入を防ぎ、characterの本文、成功判定、fallback条件、通知を維持。
- rawは内部の純粋判定のみ。stopかつ非空本文で成功し本文を無加工で返す。length、未知理由、矛盾、tool等は失敗。拒否、フィルター、明示的中断、close、異常終了も判定し、非成功時はtext=None。公開raw経路は無効。
- R1 FINDING-01：拒否・content_filter・lengthの観測後に異常終了した場合はretryable=False。SDK例外を優先し観測済みusageを保持。
- R1 FINDING-02：ask/ask_streamの動的な上書きを尊重し、不要なFake SDK呼び出しを防止。標準経路に戻った後も観測を維持。
- R1 FINDING-03：追加2項目が既定値なら旧コンストラクターを呼び、旧6項目のみを受けるTextChatResult派生クラスの生成メソッド互換性を回復。再実行なし。
- 4a〜4cの内部観測、Engine、factory、ルート公開API127件と順序、TextChatSessionInfo 18項目、FW source 6.0.0、Text Chat API 4.0、SDK・秘密情報の遅延importを維持。実API送信0件。

#### 検証記録

- Windows初回は既存995/995＋新規48/48で1043/1043 PASS。R1修正前は追加3メソッドの11条件で8 failures / 3 errors（subtest単位）を再現。初回4dの48件はPASS。
- Windows修正後はR1新規3/3、4d合計51/51、4a 32/32、4b 24/24、4c 18/18 PASS。既存995/995を含む全回帰1046/1046 PASS、failure/error/skip各0。公開Facade smoke PASS、live checkは意図的SKIP、実API送信0件。
- ChatGPT Web初回はZIPと6ファイルのハッシュ、既存4ファイルへの差分再適用結果が一致。既存2テストの期待値変更が限定範囲内と確認。独立抽出再実行118/118 PASS、追加検証で3件を指摘。
- ChatGPT Web再レビューはR1差分6/6・基点差分4/4の再適用が一致。初回48試験メソッドに変更なし。修正対象4ファイル、累計6ファイルが一致。初回実ソースに追加3試験を適用して8 failures / 3 errorsを再現し、修正後は11条件すべて解消。独立抽出再実行121/121 PASS（4a 32、4b 22、4c 18、4d 49）。別途、前回独立追加試験4/4と動的メソッド比較2条件もPASS。通信遮断、実API送信0件。
- 固定SDKを要する4bの2試験、完全なルートパッケージを要する4dの2試験、全1046件の回帰と完全な公開Facade smokeはWindowsのみで実行。Webでは公開順序を静的照合。
- Windows検証とWeb静的レビュー・独立検証の総合判定でAC-4d-01〜15全条件PASS。本同期での再回帰成功と作業ツリー・index・コミットblobの照合一致を確定条件とする。

#### 受入範囲と後続検証

- FR-610-07 / T610-08はrawの打ち切りを成功扱いしない内部純粋判定に限定。T610-07、09、10、11、20等も4dの内部判定、公開結果型、既存character互換性、公開契約維持の範囲に限る。
- raw本文蓄積、実経路でのタグ・空白・改行の完全保持、公開ask/ask_stream/ask_resultのraw動作、16 MiB保護と通知、usage専用終端チャンクのraw正常処理、Gemini補助要求抑止、raw固有fallbackと履歴復元、明示的中断・reset・closeの競合、公開イベントと安全例外の全体統合は後続。raw全体の受入はPhase 6統合確認まで保留。
- 外部アプリとの完全な互換性、旧版pickle復元、実プロバイダー互換性・実上限・課金実測、API版4.1同期、公開・配布、移行文書更新は未検証または未実施。旧v5.1 smokeの既存不整合候補は静的指摘のみで今回の修正・実行なし。

### 2026-12-17 ｜ Phase 4 COMPLETED / ACCEPTED / CLOSED

FW-610-4a〜4dは各CORRECTIVE工程を含め4/4件 ACCEPTED / CLOSED。正式受入26/42件（61.9%）、未承認16件、重複タスクID0件。同期時の再実行成功をもって全回帰1046/1046 PASS、公開Facade smoke PASS、ルート公開API127件維持、実API送信0件を確定。

Phase 5 READY / NOT_AUTHORIZED。次は FW-610-5a READY / NOT_AUTHORIZED（rawの本文保持と3メソッドの整合）。タスク表はNOT_AUTHORIZEDを維持。raw公開経路は受入対象外。Phase 5以降の実装・実サービス検証・リリースは別途承認が必要。

## Phase 5 受入記録

### FW-610-5a ｜ rawの本文保持と3メソッドの整合

2026-12-20 ｜ ユーザー正式受入同期承認日。FW-610-5a、FW-610-5a-PREFLIGHT、FW-610-5a-CORRECTIVE-R1 は ACCEPTED / CLOSED。FINDING-01〜03 は RESOLVED。PREFLIGHTとR1は5aに含めて計上。

基点 `509e1f2d4ee2d7113ac11306c0553c3b2dcde5be`。R1レビューZIPのSHA-256は `1765f31edfe9a01bc2eb3a1545b045c439fa7fbcc95c5e63e598ef95ae5b3188`。WindowsとChatGPT Webでハッシュ一致、14エントリーの整合性PASS。Windowsで作業ツリーとZIPの7/7件がLF正規化後に一致。

| レビュー済みファイル | SHA-256（LF正規化） |
|---|---|
| framework/_text_generation_result.py | fb4a0fcc8d01d601eb17ad49a89fc97e8f95d3fc42f8a748a634de8495411978 |
| framework/facade.py | 38d4c92374d8f3cb373cb6ad82d44cc0f895ffecf1f99f868777e4d7d0e7f3c8 |
| llm/openai_engine.py | b5417f669ac6309636fb1b54f8772c7e87df4686a17baf345612c5d37469c5d5 |
| llm/gemini_engine.py | c60c8f76f4e185811de3aa5f1f422dec6ef4bcadf5c6d4be46be2346d9e89bc4 |
| llm/grok_engine.py | a51a5c375ca2b2a2ce82d96b2ca17d2c77a1530c503acf98f67be2e2552aa46d |
| framework/_raw_text_buffer.py | 33fd491d92a0841d6412f7012ce622b27101a37ba0887696995924a66f40d6b8 |
| tests/test_raw_text_generation.py | ab53fa66c3f6092619ca1f3b5ae6f5de8ef9f7d7533465fa6e08e6f2fbeff6a5 |

R1で編集したのは framework/_text_generation_result.py と tests/test_raw_text_generation.py のみ。残り5件は初回とバイナリ一致。既存1046試験と初回64試験を維持。

#### 受入内容

公開rawは無効。本番factoryは `raw=False` を維持。内部経路または試験で能力を差し替えた単一試行を対象とする。

- ask_result、ask、ask_streamの3入口で事前検証し、非対応・能力不一致・旧Engine・上書き・不適合route等を送信前に拒否。characterへの自動降格、FW追加送信、fallbackなし。
- OpenAI/Grokは無加工delta、Geminiは選択候補の構造化text partsのみを使用し、thoughtと未選択候補を除外。感情タグ、JSON、前後空白、改行、日本語、特殊文字をそのまま保持。SDK送信引数を維持し、追加要約・気分補正なし。
- 試行ごとに本文を厳密なUTF-8で蓄積し、16 MiBの実バイト境界（−1、境界、+1）を検証。不正文字列、超過、異常終了では本文を破棄し、受信した事実を保持。上限は本文だけに適用。
- 4a〜4dの終了理由・usage・純粋判定を再利用。stop後の末尾usageを観測し、自然終端と必要なSDK解放の後に確定。成功時だけask_resultとaskが全文を返し、ask_streamは全文を一度だけyield。SDK解放だけの例外を含む非成功時は本文と成功通知を出さず、安全な結果または例外を返す。
- 基本取消、要求分離、遅延観測の破棄、情報保護を確認。履歴は試行内に隔離し、成功時も実履歴に確定しない。複数ターンと履歴確定は後続で受け入れる。

#### R1の修正

- FINDING-01 ｜ OpenAI/Grokのdelta欠損と明示Noneを区別し、Geminiの不正prompt_feedbackを拒否。合法な末尾形式を維持し、stop後も不正構造なら本文・成功通知なしで安全に失敗。
- FINDING-02 ｜ Geminiは同一チャンクの選択候補の終了情報と明示tool情報を本文取得・検証前に観測。本文不正、overflow、独立したfeedback getter異常でも取得可能な終了証拠とusageを保持。本文の二重蓄積・getterの重複取得なし。
- FINDING-03 ｜ 不正index・候補切替の事実を試行内で保持し、元indexに戻った後も通信・解放異常ではretryable=False。未選択候補の本文と終了証拠を採用せず、通常の本文受信前の一時障害ではretryable=Trueを維持。

#### 検証記録

- Windows初回 ｜ 既存1046＋新規64＝1110/1110 PASS。R1修正前は初回64試験PASS、追加3メソッドの12条件で12 subTest failures / 0 errors。
- Windows R1 ｜ 6メソッド追加。5a 70/70、4a 32/32、4b 24/24、4c 18/18、4d 51/51、全回帰1116/1116 PASS。failures/errors/skipped各0。公開Facade smoke PASS、live LLM checkは意図的SKIP、実API送信0件。
- Web初回 ｜ 独立抽出183/183 PASS（Phase 4関連121＋5a 62）。独立追加3メソッドの12条件でFINDING-01〜03を再現。
- Web R1 ｜ 最新・初回のハッシュ各7/7一致、変更禁止5件のバイナリ一致、R1差分再構成7/7、基点差分再適用5/5。初回64試験の維持、追加6メソッドと修正前再現時点の67メソッドのハッシュ一致を確認。
- Web R1 ｜ Python 3.12.16で独立抽出189/189 PASS（Phase 4関連121＋5a 68）。前回の独立追加3メソッドの12条件PASS。Windows追加再現3メソッドも同条件で実ソースを比較し、修正前12 subTest failures、修正後12条件PASS。残存指摘0件。通信遮断、実API送信0件。
- 完全なルートパッケージや固定SDK環境が必要な6試験（4b 2、4d 2、5a 2）、全1116件の回帰、完全な公開Facade smokeはWindowsで検証。AC-5a-01〜16はWindowsオフライン検証とWeb実ソース照合・独立再レビューを合わせ、同期時の再回帰・ハッシュ・Git照合成功をもって正式受入を確定。

#### 公開契約と受入範囲

ルート公開API127件と順序、TextChatResult 8フィールドと既存6位置引数、TextChatSessionInfo 18項目、FW source 6.0.0、Text Chat API 4.0を維持。SDK・秘密情報等の遅延ロード、BaseLLM抽象契約、factory・モデルカタログ、4d純粋判定、既存characterとの互換を維持。公開raw能力はDISABLED。

T610-07〜14、T610-18〜20等のうち、内部raw単一試行・本文保護・3入口の整合・既存互換・情報保護に対応する範囲のみ受入。既存受入範囲と受入試験案25群の状態を維持。未実施の統合試験は対象外。

- 後続 ｜ 5bでGemini複数ターン（11ターン目等）の追加要約抑止、6aでraw固有fallback条件・部分受信時の切替禁止・成功履歴確定・復元・再構築、6bでinterrupt/reset/close競合制御、6cで公開イベントと安全な例外分類の最終統合。公開rawの全体受入と有効化は別途承認。
- NOT_VERIFIED ｜ 実プロバイダー結果・usage・実上限・課金、SDK内部HTTP retry、実通信切断と正常終端の完全識別、SSE [DONE]の独立確認、プロセス総メモリ上限、サーバー側即時取消・課金停止、完全な外部アプリ統合。
- 旧v5.1 smokeの既存不整合候補は未修正・未実行。API版同期、リリース、配布、移行文書は後続。

Phase 5 IN_PROGRESS（1/2件）。正式受入27/42件（64.3%）、未承認15件、重複タスクID0件。次工程 FW-610-5b READY / NOT_AUTHORIZED（Geminiの追加要約抑止）。

### FW-610-5b ｜ Geminiの追加要約抑止

2026-12-20 ｜ FW-610-5b ACCEPTED / CLOSED ｜ 基点 `762951669229b112cc70d4b21d4fa6c8afbc814a`

5bの実装は試験追加のみ（A1/M0/D0）。本番コードの変更なし。実装時と独立レビュー時に基点の保護対象10/10件が一致。同期時の編集は台帳のみで、残る9参照とレビュー済み試験は不変。

| レビュー済みファイル | SHA-256（LF正規化） |
|---|---|
| tests/test_gemini_raw_no_summary.py | 87d9da37d51f1cc45399fb28ec66bdab48fae0527bf0d707649433f0b979094c |

レビューZIP（7,248 bytes）のSHA-256は `17ab01fbd490197bc9d93146608775714cee1357e5b29766d454d46676771e08`。WindowsとChatGPT WebでZIP・試験のハッシュ一致、5/5エントリー整合性PASS。Windowsで収録試験と作業ツリーのバイナリ一致も確認。

#### 受入内容

FR-610-11 / T610-16のうち、FW内部のraw追加要約抑止と従来characterとの互換性をオフラインで確認。実Facade・実GeminiEngineと通信禁止のFake SDK、偽資格情報を使用。raw試験時だけ既知モデルの能力を差し替え、5aで分離した `GeminiEngine._open_raw_stream` をそのまま使用した。

| 検証系列 | chat作成 | 生成 | 関係性要約 |
|---|---:|---:|---:|
| rawのask_result、ask、ask_stream（各入口で同一セッション21要求、各系列） | 22 | 21 | 0 |
| rawのcounter 10/20と非Normal mood（3入口計6系列、各系列） | 2 | 1 | 0 |
| rawのreset前後各11要求 | 24 | 22 | 0 |
| rawの送信時・部分受信後の例外と次の新規要求（各系列） | 3 | 2 | 0 |
| rawの独立2セッション交互実行（各11要求、合計） | 24 | 22 | 0 |
| characterの通常会話21要求 | 3 | 21 | 2 |
| characterの11番目の要約失敗 | 2 | 11 | 1 |
| 本番能力での公開raw拒否（通常・preview各モデル） | 0 | 0 | 0 |

- raw連続要求では初期chat 1件と試行chat 21件を分離。11・21番目を含む全要求で本文を無加工で保持し、設定を維持。ask_streamは自然終端・解放後に全文を1回だけ返し、ask_resultは終了理由と末尾usageを保持。
- counterとmoodに既存値を設定しても元chat・counter・moodは不変で、入力に気分prefixなし。resetは生成・要約を伴わず元chatを再作成し、設定と要求の分離を維持。
- 両例外とも自動再送なし。失敗時は本文を返さず、既存の安全判定と取得済みストリームの解放を維持。呼び出し側が明示した次の要求は成功。出力上限8192と65536の交互実行でも設定・本文・usage・元chat・counter・moodは相互に干渉しない。
- characterは11・21番目の生成直前だけ旧chatに要約を要求してchatを再作成（SDK送信計23回）。counterは10→1に戻り、気分prefix、感情タグ処理、モデルとconfigを維持。要約失敗時もNormalで再作成し通常生成を継続。
- 本番の公開raw能力はDISABLED。不対応時はSDK client初期化前に拒否。

#### 検証記録

- Windows提出記録 ｜ 編集前1116/1116、新規10/10、編集後1126/1126 PASS（4a 32、4b 24、4c 18、4d 51、5a 70を含む）。failure/error/skip各0。公開Facade smoke PASS、live LLM checkは意図的SKIP、実API送信0件。
- ChatGPT Web独立レビュー ｜ 指定10メソッド、UTF-8、末尾改行、末尾空白なしを確認。通信禁止環境で基点から抽出したモジュールと収録試験を使用し、抽出回帰199/199 PASS（前回189＋新規10）。5bの10メソッドを呼出回数記録付きで再実行し、全系列で表の期待値と一致。実API送信0件。
- Web追加独立検証 ｜ characterの21番目の要約失敗時の非Normal→Normal復帰、rawの非Normal mood・counter設定からのreset後生成、rawの3入口混在と11・21番目の失敗後の要求で3/3 PASS。Web内のみで実施し、リポジトリと正式回帰数には追加しない。
- 完全なルートパッケージや固定SDK環境に依存する6試験、全1126件の回帰、完全な公開Facade smokeはWindowsで検証。Windows提出記録とWeb実ソース静的照合・独立再実行によりAC-5b-01〜10は全件PASS。残存指摘0件、CORRECTIVE不要。同期時の再回帰とハッシュ・Git照合成功をもって確定。

#### 公開契約と受入範囲

公開API127件と順序、TextChatResult 8フィールドと旧6位置引数、TextChatSessionInfo 18項目、FW source 6.0.0、Text Chat API 4.0、SDK・秘密情報の遅延import、既存character処理、モデルカタログ、4a〜4d・5aの契約を維持。

5a以前の受入範囲と受入試験案25群の総合状態を維持。公開raw全体の受入・有効化は対象外。実プロバイダー、SDK内部HTTPリトライ、実usage・課金、実通信終了とSSE [DONE]の識別、履歴確定・復元・再構築、raw固有fallback、ライフサイクル競合、公開イベントと安全な例外分類の最終統合、外部アプリ互換性、API版同期、公開・配布は後続または未検証。

### 2026-12-20 ｜ Phase 5 COMPLETED / ACCEPTED / CLOSED

FW-610-5a・5bは2/2件 ACCEPTED / CLOSED。5a-PREFLIGHTと5a-CORRECTIVE-R1は5aに含み、5a FINDING-01〜03はRESOLVED。Phase 0〜5の正式受入28/42件（66.7%）、未承認14件、重複タスクID0件。

同期時の再実行成功をもって全回帰1126/1126 PASS、公開Facade smoke PASS、公開API127件維持、実API送信0件を確定。Phase 5の受入は本文保護・3入口の整合・Gemini追加要約抑止の範囲に限り、公開raw能力はDISABLEDを維持。

Phase 6 READY / NOT_AUTHORIZED。次工程 FW-610-6a READY / NOT_AUTHORIZED（部分受信時の切替禁止と履歴隔離）。タスク表ではNOT_AUTHORIZEDを維持。6a以降の実装、実サービス検証、raw有効化、公開・リリースには別途承認が必要。

### 2026-12-20 ｜ FW-610-6a-DESIGN-REVISION（方針B、設計変更記録）

旧T610-15「rawの受信前障害では許可条件下で切替。部分受信後はfallback呼出0回」の切替許可側は未達（NOT_MET）のまま置き換える。旧条件の合格・免除には数えない。6a-FALLBACK-PREFLIGHTは調査として完了。最終例外と原因の一致だけでは先行するHTTP送信を排除できず、要求全体の未送信証明はNOT_PROVEN。v6.1.0のrawではFW自動切替を提供しない。過去の受入記録中のraw切替予定はこの変更で更新する。

改訂T610-15はNOT_RUN。後続のDIRECT-ONLY検証では次を確認する。

- provider省略、None、modelのみ、既定routeを使用するrawを拒否。両候補の能力を試験限定でraw対応にしてもfactoryはFacadeProviderError、Engine・SDK生成と送信は各0回。直接構築された非対応セッションも生成前に拒否する。
- 対応3社の直接指定を3入口で検証。providerだけの既定解決と明示モデルを区別する。正常時もFW生成試行は1回、成功履歴は1組だけ。接続前障害、送信不明、空白を含む部分受信、終了・usageのみ、取消、解放失敗でもFW再送・切替は0回。SDK内部試行は別計数。
- 非成功時は本文を公開せず、失敗した入力・応答を次要求へ持ち越さない。履歴復元不能時は生成送信0回。reset・closeによる履歴消去を維持。T610-05のcharacter既定経路とT610-18の隔離を回帰確認する。

本記録による受入件数・実装状態の変更なし。HISTORYは中間受入済み。FW-610-6a全体の受入、公開rawの有効化は別途判断する。

### 2026-12-20 ｜ FW-610-6a ACCEPTED / CLOSED

基点 `9d22fea9b1749ebc7e0ab43bf790998b8a730f09`。PREFLIGHT、HISTORY、FALLBACK-PREFLIGHT、DESIGN-REVISION、DIRECT-ONLYを6aの内訳として受け入れた。独立したタスクは追加しない。

- 方針Bを採用。旧T610-15の切替許可側はNOT_MET、要求全体の未送信証明はNOT_PROVENのまま。FALLBACK-PREFLIGHTの受入は調査結果に限る。v6.1.0のraw自動切替は対象外。
- FR-610-10・改訂T610-15は6aのオフライン範囲でPASS。試験限定で両候補をraw対応にしてもprovider省略・None・空文字・modelのみ等をSDK生成前に拒否。修正前に再現した10条件すべてで修正後のEngine・SDK生成0。直接指定3社・3入口でFW生成試行は要求ごとに最大1回。受信前後を問わずFW自動再送・候補切替0。characterの既定経路は維持。
- 確定済み履歴だけを試行ごとに復元し、成功結果と履歴を同じ排他区間で確定。失敗・取消時に部分履歴を混入させず、復元不能時は生成前に拒否。T610-05・18は既定経路の回帰と履歴隔離の範囲で確認。
- Windowsの通信遮断下で既存1,126件＋HISTORY 26件＋DIRECT-ONLY 9件＝全回帰1,161/1,161 PASS。失敗・エラー・skip各0。公開Facade smoke PASS、live確認は意図的SKIP、実API送信0。固定SDKでの履歴復元はHISTORY工程の合成検証結果。
- ChatGPT Web独立レビューではDIRECT-ONLY候補の抽出試験245/245 PASS、修正前の10条件も再現。補助的なimport設定を使用し、Windows全回帰と正式なルートimport確認はWindows側の記録に基づく。
- 公開名127件、TextChatResult 8項目・旧6位置引数、TextChatSessionInfo 18項目を維持。公開raw能力はDISABLED。実サービス、SDK内部HTTP回数、課金・物理解放、完全な競合制御、公開通知・例外分類の最終統合、Phase 7総合試験は今回の受入範囲外。

レビュー済み13件のLF正規化SHA-256（台帳自身を除く）

```text
85eb6ac26cd1764bb350c75ba47e810a2fbfafcad7caa3dd7c18ca17d8cce16d  docs/v610_api_design.md
5067e0993803d09da77a0f933fba86b5f9b78a33b1781ca308f273873b65d43f  docs/v610_requirements.md
3f5f633318adba9b69601550dd676c55c1549d263fc3599ebe115349307c4e8d  docs/v610_roadmap.md
c7fd1dadbd8c74d6d5d66b9b3277ef1cc6a1414281cc18967dcae285bcc7da2f  framework/_raw_text_history.py
60c0bbc4232c3070eaecfb79ba03e89465c60aaabc8e482faefd44be216cf991  framework/_text_generation_result.py
bf9432b3014ee829ef74ea723d9846a7b3de74b38f010e434e864916fb2f2b3f  framework/facade.py
a4cd93a0a89fc28da0572bf1c8f8a6e5fc2a652c7e62870fe6e89db48c0f97ca  llm/gemini_engine.py
bc0bce117646990ef4a01e899ff6611bb4485177e4829421dd4ad6ae0650e5f8  llm/grok_engine.py
c8f22b6a0395fc4b9b64958c63a1e1ef464794e15d53021680a47036a953fc63  llm/openai_engine.py
55389dc04bb611639ac07d4722bcba8e21e45bc1fb844941f4b313c5dc1ecaa7  tests/test_gemini_raw_no_summary.py
2c64ca59a94b12c86a715a33908385e406fb929dc5695063084ac8e40edf06b3  tests/test_raw_direct_only.py
94bc4ab45761ba6ab39f421437d2c633423c2dc8a34e5fe23f62efd5f574966b  tests/test_raw_text_generation.py
f677abb5d51c7cf325c5898ad235b80b192da8edebea12ca3484b7e007a5a393  tests/test_raw_text_history.py
```

正式受入29/42件（69.0%）、未承認13件。Phase 6 IN_PROGRESS（1/3）。次工程FW-610-6bはREADY / NOT_AUTHORIZED。6b・6cの実装、公開raw有効化、実API送信、リリース・配布には別途承認が必要。

### 2026-12-20 ｜ FW-610-6b ACCEPTED / CLOSED

基点 `a51766a180b789543ff1b110a7296f842ca8b545`。FW-610-6b-CORRECTIVE-R1もACCEPTED / CLOSED。FINDING-01はRESOLVED。R1は6bの内訳とし、独立タスクは追加しない。

- rawの確定前・確定済み通知中・解放済みを区別。確定前のcloseはsession_closed、reset・中断はrequest_cancelled。確定後の中断はNO_ACTIVE_TURNとし、reset・closeでも確定結果を維持する。成功結果と履歴の同時確定、世代隔離、解放前の再入要求拒否を確認。
- canonical・legacy・状態通知は購読者ごとに開始を登録し、実行はロック外。開始済みの呼出しは完走可能。reset・close後の未開始の旧通知を抑止し、確定前resetによる取消終端は既存契約に従って扱う。
- R1でraw閉鎖通知自身の失敗をセッション累計から分離。通常購読者の例外だけでは閉鎖失敗とせず、状態・legacy・canonicalの閉鎖通知の失敗は検出する。初回6bで再現したR02・R05を解消。
- Windowsの通信遮断下で既存1,161件＋6b初回13件＋R1追加4件＝全回帰1,178/1,178 PASS。失敗・エラー・skip各0。公開Facade smoke PASS、live確認は意図的SKIP、実API送信0。公開API127名と順序を維持。
- ChatGPT Web独立再レビューで抽出回帰262/262 PASS。前回の独立再現6系列を再検証し、提出試験の同期処理を利用した追加競合64系列も合格。Windows全回帰の件数に加算しない。
- AC-6b-01〜12、AC-R1-01〜08を受入。FR-610-13、NFR-610-07、T610-09・17・18は6bのライフサイクルに関するオフライン範囲に限定。6a方針Bを維持。公開rawはDISABLED。実サービス、物理切断・課金停止、全競合順序の網羅、6cの公開イベント・安全な例外分類の統合、Phase 7総合試験は受入対象外。

レビュー済み2ファイルのLF SHA-256

```text
6c9af2a93493833b78cb7ba576ac1b298f94a19dc254640c34c06dc7f617c637  framework/facade.py
b42ea101e09b4e0f69a9a05fb40a8f42117b97c8631c816911b5b6b65312a3f4  tests/test_raw_text_lifecycle.py
```

正式受入30/42件（71.4%）、未承認12件。Phase 6 IN_PROGRESS（2/3）。次工程FW-610-6cはREADY / NOT_AUTHORIZED。6cの実装、公開raw有効化、実API送信、リリース・配布には別途承認が必要。

### 2026-12-21 ｜ FW-610-6c ACCEPTED / CLOSED

基点 `ad3d10270aaf94efebad0e99b9f52d8f2a1b83a4`。FW-610-6c-CORRECTIVE-R1もACCEPTED / CLOSED。FINDING-01・02はRESOLVED。R1は6cの内訳とし、タスクIDは追加しない。

- 公開イベントと安全な例外分類を確認。characterのfallbackで生例外や動的なプロバイダー名を診断出力せず、先行例外を後続試行へ連鎖させない。標準3社の生成失敗は固定文言とし、設定・初期化失敗時の入力値やSDK例外の露出を抑止。OBS-01〜04を解消し、OBS-05の既存の結果・イベント語彙を維持した。
- R1でFacadeの言語設定値を警告に出さず、設定欠損時と未対応値の既定動作を維持。preset・characterの探索で発生するOSErrorを安全なFacadeConfigErrorへ変換。既存互換性のためpresetのFileNotFoundErrorでは固定の'missing'表現を保持する。
- Windowsの通信遮断下で既存1,178件＋6c初回15件＋R1追加6件＝全回帰1,199/1,199 PASS。失敗・エラー・skip各0。公開安全性21件のsubTestは計300件。公開Facade smoke PASS、liveのみ意図的SKIP、実API送信0。公開API127名と順序を維持。
- Windowsでは長い名前の実探索4条件が修正前後とも内部でFileNotFoundError。別途OSError・PermissionErrorの注入8条件で解消を確認。ChatGPT Web独立再レビューでは実探索4条件を含む修正前17件の失敗を再現し、修正後の公開安全性21/21、抽出回帰283/283、追加の言語設定81/81系列が合格。これらをWindows全回帰件数に加算しない。
- AC-6c-01〜12、AC-R1-01〜08を受入。FR-610-14、NFR-610-03、T610-19の判定は6cのオフライン範囲に限定。外部LLMが直接送出するcharacter例外はask・ask_streamで同一性を維持する。第三者SDK独自の出力やフレーム内の全ローカル変数は保証範囲外。

レビュー済み6ファイルのLF SHA-256

```text
f0354da3c27e938f6cd5292a59488827bfd87b9a6c0546602a17e91578c5f512  framework/facade.py
5952bbb84214c09cf0a2d1295bb5fe421b10cef5b35246d172c78014c91ef2c2  tests/test_text_public_safety.py
6a24a5e0637ed0b4b32b017db907dd66436db990953b898150ad3c3e780b16a1  llm/fallback_llm.py
3217e8f234d0174616b6388dd2a35bb938450d4cb538471353b5e5c5ca4c7920  llm/gemini_engine.py
7e81dd1e3a241a6e50f1ff64dd3fb2eae1001cc42efec627c836dd6b124d9448  llm/grok_engine.py
e85b3ca2249ab0f9fa25611fbf4aadb161f7e60f5fb5de0d58957b73114c3117  llm/openai_engine.py
```

### 2026-12-21 ｜ Phase 6 COMPLETED / ACCEPTED / CLOSED（3/3）

6aのraw直接指定限定・履歴隔離、6bの中断・reset・closeと通知の競合制御、6cの公開イベント・例外と診断の情報保護を受入。6a方針Bを維持し、rawのFW自動再送・候補切替は行わない。旧切替許可側はNOT_MET、要求全体の未送信証明はNOT_PROVENのまま。

正式受入31/42件（73.8%）、未承認11件。Phase 7およびFW-610-7aはREADY / NOT_AUTHORIZED。Phase 7総合試験25群は全てNOT_RUN。実サービス、SDK内部HTTP再試行、物理通信停止・課金停止、全競合順序の網羅は未検証。公開rawはDISABLED。Phase 7の実施、公開raw有効化、実API送信、タグ・Release・配布には別途承認が必要。

### 2026-12-21 ｜ FW-610-7a ACCEPTED / CLOSED

基点 `e979087ca0f1ab10f258f90f498b3f003cc7a6df`。通信禁止のFake総合試験をAC-7a-01〜12の範囲で受入。追加は `tests/test_v610_fake_integration.py` の6試験のみ。既存試験・本番コード・依存関係の変更なし。

- 追加試験のLF正規化SHA-256は `dd5c9aa8e1a424128b9230bf88260dfbdcf98a8b65a5b9a0d45e8ee4842ae637`。レビューZIPのSHA-256は `4a0c32490b402dce79a741ad92a123b13b391499682661e597f94e41011c221f`。
- Windowsで編集前1,199/1,199、新規6/6（141 subTest）、対象393/393（1,857 subTest）、全回帰1,205/1,205 PASS。既存ID欠落・重複なし。公開Facade smoke PASS、live SKIP。子Pythonを含む通信禁止自己試験12条件、測定中の禁止通信検出0件、実API送信0件。固定SDKの別計測はMock HTTP 56回。
- ChatGPT Web独立レビューPASS。抽出環境で新規5件（141 subTest）と既存62件の計67/67 PASS。固定SDKを要する新規1件と全回帰はコード・Windows記録を照合。LunaのlowはSDK単独の対照で、FWの対応や実サービス受理を示さない。
- T610-01〜19、21〜23はオフライン範囲でPASS（22群）。T610-20はPARTIAL。旧基点比較、正式API検証、DRC互換性は7b〜7dに残す。T610-24・25はNOT_RUN。アプリ互換性と移行確認は7d・8c・8dに残す。7eの実測は別承認。
- 正式受入32/42件（76.2%）、未承認10件。Phase 7はIN_PROGRESS（1/5）、FW-610-7bはREADY / NOT_AUTHORIZED。公開rawはDISABLED。実API送信、タグ・Release・配布は未承認。

### 2026-12-21 ｜ FW-610-7b ACCEPTED / CLOSED

v6.0.0タグの解決先A `61e15f62d1ecc5faee016abae82200f8de56c5dd` と7a受入後C `7a9f897f6deff1912acfb32482d91b18f318a3b5` を比較し、NFR-610-06とT610-20の既存回帰比較部分をAC-7b-01〜08の範囲で受入。開発開始前B `4b1856cbc614226cbfef046f892282f5b5e57871` は静的比較のみ。比較工程のリポジトリ変更は0件。受入同期では本台帳だけを更新。

- Windowsの通信禁止環境でA通常828/828、C通常1,205/1,205 PASS。旧aggregateはAのみで専用12件、依存11本、内部全回帰828件が合格。C公開Facade smoke PASS、live SKIP。自己試験12条件の拒否を確認。本試験中の禁止通信検出・実API送信は0件。
- 共通828件は両版PASS、Aのみ0件、C追加377件。旧試験のメソッド定義は827件が同一。1件はfactory署名の期待値にキーワード専用のmax_output_tokens、response_modeを追加。旧4位置引数とproject_rootの互換性を確認。OpenAI既定モデルの変更は設計どおり。
- Voice、Public Audio、Motion、Realtimeと横断経路を比較。代表22件は両版で合格し、比較対象の観測結果が一致。説明できない回帰は0件。代表試験と旧aggregateの重複実行は通常回帰件数に加算しない。
- ChatGPT Web独立レビューPASS。GitHub差分、代表22件の試験定義、提出ログの試験ID・成否、子プロセス記録を照合。Web側での全回帰再実行は未実施。レビューZIP SHA-256は `8245ee160b8d38a8ed739c472bd3c4a2fa07cfedaf9057e604409f72702d7e5d`。
- 正式受入33/42件（78.6%）、未承認9件。Phase 7はIN_PROGRESS（2/5）、FW-610-7cはREADY / NOT_AUTHORIZED。T610-20はPARTIALを維持し、正式API・遅延importの包括検証は7c、DRC等のアプリ互換性は7dに残す。T610-24・25はNOT_RUN。公開rawはDISABLED。実API送信、タグ・Release・配布は未承認。

### 2026-12-21 ｜ FW-610-7c ACCEPTED / CLOSED

v6.0.0タグの解決先A `61e15f62d1ecc5faee016abae82200f8de56c5dd` と7b受入後D `6f01d1bb55d4c8bf2911d8207b8aaa7bdbf551d1` を比較し、NFR-610-02とT610-20の公開API・遅延import部分をAC-7c-01〜10の範囲で受入。検証工程でのリポジトリ変更は0件。受入同期は本台帳のみ。

- 両版とも公開127名（非依存112名・遅延互換15名）。集合・各一覧の順序・再公開元に版間差分なし。各一覧の順に名前ごとにLFを付け、UTF-8でSHA-256を算出。
- 正式一覧 V6_ROOT_PUBLIC_EXPORTS と機械可読manifestの root_public_exports は `4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0`。AC-7c-02の指定値はこちらに適用。
- `__all__` と PUBLIC_API_NAMES は `493469bad44a9aadf5a8c1698af53abb727d1975ae1a4e5272de4f8600ad037f`。ワイルドカード順は既存manifestで non_contractual。正式一覧との順序差は旧版から存在し、互換性の問題なし。
- Windowsの隔離検証は陽性対照を含む各154系列。SDK未導入相当での個別取得・遅延解決・再取得を確認。公開署名278項目の差分6件は設計範囲内。TextChatResultは旧6位置引数を維持し、asdictは6項目から8項目へ拡張。TextChatUsageは結果モジュールから取得。TextChatSessionInfoは18項目を維持。
- Windows全回帰1,205/1,205 PASS。公開Facade・manifest smoke PASS、liveのみSKIP。通信遮断自己試験12件、本検証中の禁止通信検出・実API送信0件。ChatGPT Web独立レビューPASS。GitHubの既存契約と提出証跡を照合・再集計し、Web側での全回帰・全系列の再実行は未実施。レビューZIP SHA-256は `6f84cf36a576cef867929966bd05cc4633025bb8bfb7775abc799e7b2e557eda`。
- 正式受入34/42件（81.0%）、未承認8件。Phase 7はIN_PROGRESS（3/5）、FW-610-7dはREADY / NOT_AUTHORIZED。T610-20はDRC等のアプリ互換性確認を残しPARTIAL、T610-24・25はNOT_RUN。公開rawはDISABLED。実API送信、タグ・Release・配布は未承認。

### 2026-12-21 ｜ FW-610-7d ACCEPTED / CLOSED

FWのv6.0.0タグ解決先A `61e15f62d1ecc5faee016abae82200f8de56c5dd` と7c受入後E `4719e9f996f30016b97d0e1181a4a6cf74e25f3a` を比較。AC-7d-01〜10のオフライン範囲でアプリ呼び出しの互換性を受入。検証時の4リポジトリ変更は0件。受入同期はFWの本台帳のみ。

- DRC（`0c1024c33ff2a1a559b7790d556048482a863dcc`）はローカルHEADと異なる指定コミットのGit blobを使用。実署名に応じた引数選択、provider・model・生成設定の省略、askの文字列応答と異常系を確認。実配備版は未検証。
- DesktopMina（`cc0ec15c944573934890a9f3656838aa539a6b75`）はOpenAIモデル省略時にAでgpt-4o-mini、Eでgpt-6-lunaを解決し、旧名明示時は維持。C#実分岐の抽出ハーネスでデモ応答に到達し、FrameworkChat生成・SendAsync・Python起動境界・生成要求境界はデモ各0回、通常対照各1回。後2件は代替カウンター。実UI・実ワーカーは未起動。
- VoiceMystery（`9a2e64ff3961e9e47968060b324eed51568e35f6`）はOpenAIモデル省略時に両版ともアプリ側で旧名を補完。現行変換ではfinish_reasonとusageを転送しない。移行模擬では通常3ロールをcharacter・1,000、シナリオ生成だけ直接指定raw・試験値8,192とし、4終端とも各1試行、stopだけ本文と履歴を採用。現行アプリへの統合・ゲーム側の採否は未検証。
- Windowsで外部Python 72件、C# 2件、E全回帰1,205/1,205、公開Facade smoke PASS。liveのみSKIP。通信遮断自己試験12件、本検証中の禁止通信検出・実API送信0件。ChatGPT Web独立レビューPASS。GitHub抽出15件と提出証跡を照合・再集計し、Web側での全回帰・C#再実行は未実施。レビューZIP SHA-256は `8e319185bf2375702bb09d6e703c7f9bdcf04216a800d03233142675da208df2`。
- T610-20は7a〜7cとDRCの確認を合わせてPASS、T610-24はオフライン範囲PASS。計24/25群PASS。T610-25はPARTIAL。旧名補完、両アプリのvendor・版検査・配布更新、結果情報の伝達、料金・推論・応答差の説明を移行課題として保持し、8c・8dで関連事項を照合する。実サービス受理と将来の6.1.0配布物の起動は未検証。
- 正式受入35/42件（83.3%）、未承認7件。Phase 7はIN_PROGRESS（4/5）、FW-610-7eはREADY / NOT_AUTHORIZED。公開rawはDISABLED。7eの実測、実API送信、アプリ改修、タグ・Release・配布は別途承認が必要。

### 2026-12-26 ｜ FW-610-7e ACCEPTED / CLOSED

基点 `d37faa07aac72653dbfe72c6aed540d3fb326d0e`。7eは別途承認されたモデルのみの実測枠。PREFLIGHT、CONTROL-PREFLIGHT、LUNA-LIVE-PREP、CORRECTIVE-R1はオフライン準備工程として受入。独立タスク数には加算しない。既存リポジトリ外の候補コードを利用し、本番コード・試験・依存関係の変更は0件。受入同期は本台帳のみ。

- PREFLIGHTでは3社のSDK内部再試行・転送をMockで確認。CONTROL-PREFLIGHTとLUNA-LIVE-PREP/R1ではLunaの単回委譲、使い切り承認枠、期限、遅延応答と解放の競合制御をオフラインで確認。FINDING-01はR1で解消済み。実経路の物理HTTP回数・請求額の絶対上限は未証明。
- 利用者が上限未証明を理解したうえでLunaの実API生成要求1回のみを2026-12-26に承認。自動再送禁止。専用資格情報なしの初期試行は起動・送信なし。その後Windows PowerShellで利用者が1回実行したと報告し、終了コード0、承認消費記録（10:45:50 JST、承認期限内）を照合。承認枠1/1消費済み、同一承認での再実行不可。
- gpt-6-lunaのOpenAI直接指定character経路、stream=true、max_completion_tokens=256、reasoning_effort=noneという固定条件。success / completed / stop、期待本文OK一致、Gate入口1、拒否0、下位transport委譲1、session1、client1、解放完了、cleanupエラー0。SDK再試行設定0、redirect無効、trust_env=false。FWによる追加送信なし。結果のmockフィールドはLIVE時も下位transport委譲回数であり、物理HTTP回数ではない。
- usage、実請求額、物理HTTP回数はいずれもUNKNOWN。参考費用0.000228 USDは入力1,000・課金出力256トークンの仮定であり実測額ではない。出力最大長、品質、全障害経路の物理通信・課金停止を保証しない。Gemini・Grok・rawの実サービス検証はNOT_RUN。
- ChatGPT Web独立レビューでLE01〜05を5/5 PASS、追加修正不要。ZIP、manifest6件、承認JSON、消費記録、R1候補コード、前後manifestおよびGitHub mainを照合。親子プロセス・実コマンドラインを直接監視した記録はなく、利用者報告とコード・証跡による判定。Webによる再送・実測再実行なし。レビューZIP SHA-256は `76c5693a186699f2547e195f7fe87f37bedc9d4df43f15e7cfe5e10159168a5e`。R1レビューZIP SHA-256は `18dcefec29ac8c4af1a432df8ae774b392bd170602da53b563170b55870bac32`。候補コード SHA-256は `fc7283790ea5259e08599a562d966de99f309204852320622713612e79b33dc1`。
- 全回帰は7dまでの1,205/1,205 PASSを維持（今回の受入同期では再実行しない）。公開API127名、FW 6.0.0 / Text Chat API 4.0、公開raw DISABLEDを維持。

### 2026-12-26 ｜ Phase 7 COMPLETED / ACCEPTED / CLOSED（5/5）

7a Fake総合試験、7b旧版回帰比較、7c公開API・遅延import、7dアプリ呼び出し互換性、7e別承認Luna単回実測を各受入範囲で完了。受入試験25群のうち24群PASS（該当条件はオフライン範囲）、T610-25はPARTIALのまま。旧名補完・vendor・版検査・配布更新・結果情報の伝達・料金や推論・応答差の説明を8c・8d等の移行課題として保持。3アプリへの実装変更や配布物起動は未実施。

正式受入36/42件（85.7%）、未承認6件。Phase 8およびFW-610-8aはREADY / NOT_AUTHORIZED。追加実API送信、公開raw有効化、アプリ改修、タグ・Release・配布は別途承認が必要。

### 2026-12-26 ｜ FW-610-8a ACCEPTED / CLOSED

基点 `e65f9234e55f6228504874f6ae4d89370f7cb439`。README、公開Facade契約、アプリ統合契約の3文書を現行開発ソースと同期し、AC-8a-01〜12を12/12受入。CORRECTIVE-R1（FINDING-01：READMEのLE01〜05表記不備）もACCEPTED / CLOSED、FINDING-01はRESOLVED。独立タスク数には加算しない。本番コード・既存試験・依存・公開manifest・他設計文書の変更なし。

- 既定モデル、明示出力上限、公開署名、TextChatResult 8項目と旧6位置引数、終了理由・usage、公開API127名（112＋15）と遅延import、SessionInfo 18項目を同期。characterの既存成功判定・fallback・例外互換性を維持。内部rawのオフライン契約と公開raw DISABLEDを区別。
- 最新公開版v6.0.0、現行source 6.0.0 / Text Chat API 4.0と目標6.1.0 / 4.1を区別。7eのLuna限定単回実測、usage・実請求額・物理HTTP回数UNKNOWN、Gemini/Grok/raw LIVE NOT_RUNを維持。過去の受入履歴・公開記録不変。
- Windows初回8aの変更前・変更後・最終版全回帰各1,205/1,205 PASS、試験ID欠落・重複なし。公開Facade・manifest smoke PASS、liveのみ意図的SKIP。追加リンク16件、追加・変更Python例14件の構文検査合格。禁止通信検出・実API送信0件。R1はREADMEの1行のみ修正し、既存全回帰・smoke証跡を照合、再実行なし。
- ChatGPT Web独立レビューでZIP・ハッシュ、基点差分の逆適用とGitHub原本blob、旧記録の保存、リンク、Python例14件の構文、試験ログ・ID集合を独立照合。R1では初回版からの指定1行置換と他のバイト不変、他2文書および既存証跡5ファイルの完全一致を確認。Webでの全回帰再実行なし。最終判定12/12 PASS。
- 初回レビューZIP SHA-256 `c369df9acfdeb6d0a305006d91830784b0f631ab3f2ddcf548b6540a1e010221`。R1レビューZIP SHA-256 `f03c45b052e85800bda826d2f0c66e787d15e2a5c7d402d4540e2f892f4da6eb`。レビュー済み3文書のLF正規化SHA-256：

```text
567db06d6482d699e9020f9b3e30dfa4be1865244efc27dfe67dd7c9efff2917  README.md
df0e1421795ac13b283d39a6a86625d38a2cb8761a52ebd12efecbb6008fc7ed  docs/public_facade.md
779b3baa24fd6f40602c7eee91ddfb31159265faa80502c11772d28f194d44b7  docs/app_integration_contract.md
```

正式受入37/42件（88.1%）、未承認5件。Phase 8はIN_PROGRESS（1/4）、FW-610-8bはREADY / NOT_AUTHORIZED。24/25群PASS（各受入範囲）、T610-25 PARTIAL、公開raw DISABLED。8b移行例、8c配布候補・版・ハッシュ、8dアプリ移行案内、9a最終独立レビュー、9b個別承認後の公開を残す。追加実API送信、公開raw有効化、アプリ改修、タグ・Release・配布は別途承認が必要。

### 2026-12-26 ｜ FW-610-8b ACCEPTED / CLOSED

基点 `718b8df2230ecd2978f5a6883f208c61bf905e2f`。英語のテキスト生成移行ガイドを新設し、READMEにリンク1行を追加。AC-8b-01〜10を10/10受入、追加修正不要。本番コード、既存試験、依存関係、公開manifest、既存契約文書の変更なし。

- 旧4位置引数・project_root、従来の会話・文字列結果、provider/model選択と出力上限、TextChatResult・usageの欠損、会話1,000と長文8,192の独立セッション、失敗時の採用判断と履歴・resetを説明。現行character例と将来raw例を区別し、公開raw DISABLED、直接指定限定・FW自動再送なし、JSON・シナリオ採用はアプリ責務と明記。
- Windowsの変更前・最終版全回帰各1,205/1,205 PASS、失敗・エラー・skip・ID欠落・追加・重複なし。ID集合SHA-256 `96fa1304a7fd51df9ac323fe5d89e2c08d9fb7d00882295dd25277ee002e26f9`。公開Facade・manifest smoke PASS、liveのみ意図的SKIP。リンク7件、見出し7件、Python例10件の構文確認。現行例1〜9は実FWとFake SDKで検証し、将来例10は構文検査のみ。公開raw拒否時のSDK呼出0、実API送信0。
- ChatGPT Web独立レビューでZIP・manifest38件、レビュー済み2文書、基点READMEの逆差分とGitHub原本blob、保護対象、リンク・構文、既存試験・Fake・通信遮断証跡を照合。最終判定10/10 PASS。Webで全回帰やFakeを再実行していない。レビューZIP SHA-256 `7851ca5b4950d11019531ee26b7066b9916503caec9ff1ab831f3a17da765897`。
- 受入同期時の git diff --cached --check で移行ガイド194行目の末尾空白を検出。利用者承認のもと、Markdownの改行用空白2個を空行に置換し、リンク・Python例・本文の同一性を再確認。上記レビューZIPは修正前の証跡。修正前のガイドSHA-256は bd1c1df4632771d5f2172988b5dd2b67b7fde34ca5666fb2cab8018da4c41ea1。下記は同期対象のハッシュ。
- 同期対象2文書のLF正規化SHA-256：

```text
f797cd53f51dd9d4a4f94f8b7c923ec31d0a2e89caad9bf6c4ad00054bbeb26e  README.md
defa664b27e83207e466600e472df8f3258b9dc7505839b28dc25175c7c7619d  docs/v610_text_chat_migration.md
```

正式受入38/42件（90.5%）、未承認4件。Phase 8はIN_PROGRESS（2/4）、FW-610-8cはREADY / NOT_AUTHORIZED。24/25群PASS（各受入範囲）、T610-25 PARTIAL。現行source 6.0.0 / Text Chat API 4.0と目標6.1.0 / 4.1の区別を維持し、移行ガイドの版検査例と候補配布物の整合確認を8cに残す。8dアプリ移行案内、9a最終独立レビュー、9b個別承認後の公開は未着手。7e Luna単回実測の承認枠は消費済み、usage・実請求額・物理HTTP回数UNKNOWN、Gemini/Grok/raw LIVE NOT_RUN。追加実API送信、公開raw有効化、アプリ改修、タグ・Release・配布は別途承認が必要。

### 2026-12-27 ｜ FW-610-8c ACCEPTED / CLOSED

基点 `213fdd82a4a31501321685cb0181588d0e3fa732`。配布候補の版・内容・ハッシュ照合を受入。PREFLIGHT、IMPLEMENTATION、CANDIDATE-PREP、CANDIDATE-BUILD、CORRECTIVE-R1〜R3はACCEPTED / CLOSED（補助工程、独立タスク数には加算しない）。FINDING-01〜03はRESOLVED。実装範囲はM15/A6/D0の21ファイル、受入同期は本台帳を加えるのみ。

- AC-8c-01〜12、CP01〜08、CB01〜10、最終R3-01〜08を受入。現行source 6.1.0 / Text Chat API 4.1、最新公開版6.0.0。canonical互換性プロファイル4.1、旧4.0の明示復元・値保持、他版維持。公開API127名（112＋15）、両順序SHA、旧4位置引数、TextChatResult 8項目・旧6位置引数、SessionInfo 18項目、遅延import、公開raw DISABLEDを維持。版更新以外の既存生成動作・依存関係の変更なし。
- Windowsで既存1,205件と新規18件を含む全回帰1,223/1,223 PASS、失敗・エラー・skip・ID欠落・追加・重複0。最終ID集合SHA-256 `c86004fe4dcf7d3bd6e018ddff878f1a2eda6277e2b4a207ad1783445e2f9ed5`。R3は既存隔離展開D2で全回帰1回（55.016秒）、公開Facade・manifest・新版metadataの3 smoke各1回Exit 0、liveのみ意図的SKIP。公開raw拒否時Fake Engine生成0。通信遮断自己試験は両venv各12拒否、子孫伝播確認、本試験DENY 0、実API送信0。
- 固定plan SHA-256 `6e866d38cbe6d0dc9ff57d79f0c69e120c5204904fb4678e3b2a11f3c9fdccfa`。680パス中677収録（21 overlay＋656固定Git blob、条件付7件含む）、3除外。候補A/BはR1で各1回生成し全バイト一致。各2,186,580 bytes、SHA-256 `e493090abef3de93f41e84f3f9655020ad7930c851653bb71e205316c6807701`。sidecar各110 bytes、SHA-256 `d275baaa5f002f0b7502da50a7a7c6862304a19db388e74bdcc3bf580feaa200`。R2 checker A/B各Exit 0、全677件の隔離展開一致。最大圧縮比約9.864対1。
- 初回はGit子環境の未継承で停止（FINDING-01）、R1は公開loaderの展開ガード拒否（FINDING-02）、R2は補助copy.pyによる標準Lib衝突（FINDING-03）。R3で補助名とimport出自、固定loaderの包装ガードを検証し解消。候補A/B・checker・展開の再実行なし。D2・W2・旧部分展開14件不変。新W3は677件コピー後、既存wheel専用Development/venvでbuild_wheel 1回Exit 0。検証専用 `ai_character_framework-6.1.0-py3-none-any.whl` 333,485 bytes、SHA-256 `8ac1d73ef520e978153f2319b971c4eb6af13317c2dad7dc39a62d9b252f2017`。106ソース/データ＋dist-info 5件、METADATA Name ai-character-framework / Version 6.1.0、CRC・RECORD 111件合格。W3の元677件不変、生成物221ファイル・27ディレクトリはW3内限定。検証wheelは配布しない。
- ChatGPT Web独立レビューPASS。IMPLEMENTATIONの18/18抽出試験と21実体、PREPの固定入力677、R1候補Aの実ZIP全677、R2の展開証跡、R3のZIP/manifest442件・固定入力12件・継承証跡、D2/W2/W3記録、成功ログからのexact 1,223 ID、ガード監査、GitHub mainを照合。wheelの106期待パス及び各ハッシュを候補Aと比較し、dist-info 5実体・RECORD全111件のハッシュ/サイズ/集合を確認。wheel本体/B本体はWebで再取得・再生成しておらず、Windowsの実生成・比較記録で補完。Web側でR3の全回帰・smokeは再実行していない。補助処理の失敗履歴を保全。R3 8/8、CB 10/10 PASS、追加修正不要。
- レビューZIP SHA-256：IMPLEMENTATION `be86e60a95d8aaa29108857a06cd6b2a496186c24d05d482f1c48617afc9d495`、PREP `1120bd296445c794222c16ea972938bcdd8c40cbb432c37d8ee4fc992838a1cc`、BUILD `217d630306d158733acea89621cafe95fff0e092fbcc78248e7dbfec953d259a`、R1 `adb7d59798ce06ebf59ad8fc0296252cdaf3a3b92a493ae3e2542c28175df654`、R2 `bb4b18a00060ada3a002cb2231de890db56bc114b0eae7b1d9a595d58e8bbc4c`、R3 `4f244047ae0f00bbb66f7d4fad760e8bf59b89138c201af7a68db2a82499615c`。
- レビュー済み21ファイルのLF正規化SHA-256：

```text
0461c2ad9d537eebc5d6de65b9e8be4a7467be126cf675aec5de4f5afcfb137d  framework/version.py
22bf0540da92c409cd40ac1f79c1dfee1a07f66d15af646833c1d7027caa1162  framework/session_compatibility.py
1bad7f7945c44b96acdd86c9f67c4cf579ec6655c3f4ab05475d366c553aeb16  README.md
41bc23e65190140f7041d1363a0a4a5967e53152bb83e47d2d3f1fd36b399213  docs/public_facade.md
ebc590e91e4384262b3772590996cf82c8998f13face3fde81eb9fcde5082bfa  docs/app_integration_contract.md
78fa498371f67c5d8446eda6cf09cf109b0387190fe6be22ead1b7f872dc9c13  docs/v610_text_chat_migration.md
1ac365eefaf5e7df1486cd991286cf603919c880bf5b46685ae651d40ebe7b57  scripts/smoke_public_facade.py
e3056e8f6da6092ca1dbd5d94aa0d6cd88de13792eab4b759a5e9ab75daeb054  tests/test_raw_text_generation.py
834e8d263bfe8b2bb188d3ad33214ba2075611db456a950a98ec121fc73f3814  tests/test_raw_text_history.py
e35e74001e85a6d4971ce828dfea5dbabe56f84f6594f75fab56b57c919ffe06  tests/test_session_compatibility_control_a.py
4523b107580d01f91aaa4c7378519787e7873598c3babe17b09b272b90b1a7b9  tests/test_session_compatibility_control_b.py
273e2777a01bef738c298d190c6d7acb70b61ca9ea4fb834b8e6b33faf77cd71  tests/test_text_chat_compatibility_control_a.py
1d92dd17e4d25e2ac8f1d37566f8f88ad50586dca13144b0cb8ef338d81ed38a  tests/test_text_chat_compatibility_control_b.py
ad1d51b91e60d86bbd3f3762287076013edcdcbcdb049372d4cec228e5c7e1d8  tests/test_text_chat_compatibility_control_c.py
3c71dbfdc0c427bfc8b6e4c4fbb3954106f54fd7a29764c4bced8be397a4a4ca  tests/test_text_chat_result_integration.py
ee43ec6ce53436b8b19d96c79e0df0192df6f192d01fd098dbac47ad99c39b37  docs/release_notes_v6.1.0.md
0fcf34bf16592a1324e634daa6340e1452f476992c3a8c433c616a4b960da49d  docs/v610_deterministic_release.md
49fe4203be6adb91bd381cb42a37db1d79462e1113acb03ac9866088d36c052f  scripts/build_v610_release_package.py
1285d3a54b3188ee6d7743229683e70908981896b8d6efab1f7ff1968db6e5f7  scripts/check_v610_release_package.py
aa3c0c8b929262b4e4b1ba1d747f7dfc2b3fce802bfe00c9237ccae7cdffc8c7  scripts/smoke_v610_version_metadata.py
f277c84790099f9e061c07c2ef5fc98af972a83abcadaab3f0a7430adfd6cf06  tests/test_v610_release_package.py
```

正式受入39/42件（92.9%）、未承認3件。Phase 8はIN_PROGRESS（3/4）、FW-610-8dはREADY / NOT_AUTHORIZED。24/25群PASS（各受入範囲）、T610-25はPARTIAL。現候補は受入同期前の基点・台帳を含む私的検証物であり、正式配布物との全バイト一致を保証しない。OBS-01（formal modeの固定基点・対象表の再審査と更新）は9aに残す。8dの移行案内、9a最終独立レビュー、9b個別承認後の公開を残す。7e Luna character単回承認枠消費済み、usage・実請求額・物理HTTP回数UNKNOWN、Gemini/Grok/raw LIVE NOT_RUN。追加実API送信、資格情報取得、公開raw有効化、アプリ改修、正式ビルド、タグ・Release・配布は別途承認が必要。

## 2026-12-27 ｜ FW-610-8d 正式受入・Phase 8 CLOSE

基点 `5882111c9723133e7c6da64cefec54b021dbe28b`。8d文書実装はAC-8d-01〜10の独立レビュー10/10 PASS、FINDINGなし。DesktopMina・VoiceMysteryの固定ソースと7d既存証跡、公式料金・提供終了予定、移行・復旧手順を照合。レビューZIP 455,104 bytes、59件、manifest 58件、SHA-256 `274e2ade8b2700aebdd99112218b5f92a404a3cfc7b6c6c8595822373301824f`。

Windowsの8d全回帰1,223/1,223 PASS、失敗・エラー・skip・ID欠落/追加/重複0、Facade・manifest・version smoke PASS、liveのみ意図的SKIP、通信遮断自己試験12拒否、本試験DENY 0。Web独立レビューは成功IDをログから再抽出し指定集合（LF SHA-256 `c86004fe4dcf7d3bd6e018ddff878f1a2eda6277e2b4a207ad1783445e2f9ed5`）に一致、4文書差分を固定基点に適用して全バイト一致、旧10 Python例不変、公式資料再確認。Webでは全回帰を再実行していない。同期は状態表記・台帳だけの確定と既存証跡再照合であり、回帰・smoke・アプリ試験・候補ビルドの新規実行ではない。

T610-25は7d模擬試験（未指定・空白・明示・他社モデル欠落、3会話ロール1,000・生成のみ8,192、raw内部Fake）と8d移行文書（両アプリの旧名設定、料金・推論・応答差、正式SHA確認を含む導入・復旧手順）を合わせて所定範囲PASS。25/25群PASS（各受入範囲）。実アプリ改修・正式配布物起動・実ゲーム採用・実サービス一般検証は未実施。公開raw DISABLED。7e Luna character単回承認枠消費済み、usage・実請求額・物理HTTP回数UNKNOWN、Gemini/Grok/raw LIVE NOT_RUN。

レビュー時4文書と状態同期後のLF SHA-256（他の文書内容は不変）：

| ファイル | レビュー時 | 同期後 |
|---|---|---|
| `README.md` | `1d11cce67e77c6728760e49f56d9924bc66f09672b0da82713592b970b6b4e88` | `03513ef81b0541b630780b52eb18b3173e9e1cd06f9fe5d81cf41401be16728b` |
| `docs/v610_text_chat_migration.md` | `a5623871a09f423692fd4d8fd8d4b3f8f258b764686f5ea8ab2698f983722f4e` | `ba9b1fb242503ac83871b6d9307965ad0f79463db55ec041979541ced0cd89c4` |
| `docs/release_notes_v6.1.0.md` | `5aa4ebb94cab6389d42223227dd8692ea346e10a7c65e0ae6fae91579a563d40` | `8290c6c7476cc646922cfb0a7b920156ae0767af8526a5111df2dcb3008eadba` |
| `docs/v610_application_migration.md` | `b299f050e8879e9437dd86c4a0363752ac6b1d680ad80f138ce7b23c8bf8600e` | `860047e4bd1c1d7850ab812fd4f7013e40b12fd26fabf520aa9966da4c628317` |

Phase 8（8a〜8d）COMPLETED / ACCEPTED / CLOSED（4/4）。正式受入40/42（95.2%）、未承認2件。FW-610-9a READY / NOT_AUTHORIZED、FW-610-9b NOT_AUTHORIZED。8c私的候補・検証wheelのハッシュは正式配布物のハッシュではない。OBS-01（formal modeの基点・対象表再審査と固定）を9aに残す。正式ビルド・タグ・Release・配布・アプリ改修・公開raw有効化・追加実API送信・資格情報取得は別途承認。source 6.1.0 / Text Chat API 4.1、最新公開版6.0.0を維持。

## 2026-12-27 ｜ FW-610-9a 正式受入・最終独立レビュー

基点 C `472148ded66138773de5f6a81af92b2824a110c0`。9a-PREFLIGHT、9a-FORMAL-POLICY、9a-FINAL-VERIFICATION は ACCEPTED / CLOSED。PF01〜09、FORMAL-POLICYの独立6条件、FV01〜10の独立レビューはいずれもPASS。OBS-01（旧formal mode固定基点・配布対象制約）は設計・実装およびオフライン検証範囲でRESOLVED。v6.0.0正式タグとの差分は調査時28コミット・69パス、要件・試験マトリクス50項目（FR16、NFR9、T25）。候補モードの既存契約を維持し、正式入力を最終同期コミット F（Cの唯一の直接子、指定M5、681パス）に固定する外部承認方式を採用。Fの値・tree・正式manifest・承認ハッシュは同期後に独立照合し、9bで個別承認する。自己参照による循環固定は行わない。

| レビュー証跡 | bytes / entries | SHA-256 |
|---|---|---|
| 9a-PREFLIGHT | 266,599 / 26 | `7a4e6cc28e34c7c2fe3232d1960dc2028a2afe5cc0416e3cc825af9a953c4541` |
| 9a-FORMAL-POLICY | 260,825 / 42 | `a18ad743b84e6450228838260b0c099fee47a5d02a7378a174fecf9376a352c4` |
| 9a-FINAL-VERIFICATION | 545,941 / 77 | `91fd750f744a667a8559ed2391b8261514b9e3ca62d084e9eaf38a34a9f14c59` |

WindowsのFORMAL-POLICYは既存15＋追加18＝33/33 PASS（205 subTest）。Webは隔離した合成試験33/33を独立実行し、681/678の合成集合と正式契約を確認（Linux環境の版検査のみ試験内差替え、実F・正式入力・正式ビルドは未検証）。FINAL-VERIFICATIONは既存1,223＋追加18＝1,241/1,241 PASS、fail/error/skip/ID欠落・追加・重複0、旧828を含む。成功ID集合LF SHA-256 `1d037eb5f34c6155f15a9fc7b21bbd01ffe3ca73fcc78ada4aeeaf4d3cb3d940`。3 smoke PASS、実LLM確認のみ意図的SKIP。通信遮断自己試験12拒否、子孫伝播、本検証DENY0。Web独立レビューはログ・ID・証跡再集計であり全回帰の再実行ではない。準備時の固定公開loader blobコピーは初回自動承認拒否で未実行、利用者の限定承認後に固定blobを1回コピーしハッシュ確認、終了時はstatのみ確認。ローカル秘密実体の読み取りなし。今回の受入同期も既存証跡照合のみで、試験・smoke・候補生成・checker・展開・wheelは再実行しない。

公開API127名（112＋15）、manifest順とwildcard順をそれぞれ維持、TextChatResult 8項目・旧6位置引数、SessionInfo 18項目、factory旧4位置＋3キーワード専用、source6.1.0 / Text Chat API4.1／legacy4.0明示復元、最新公開版6.0.0、SDK遅延import、公開raw DISABLED（Engine生成前拒否）を確認。25/25群PASS（各受入範囲）、T610-25は模擬試験・移行文書に限定。7e Luna character単回承認枠消費済み、usage・実請求額・物理HTTP回数UNKNOWN、Gemini/Grok/raw LIVE NOT_RUN。実サービス一般検証・アプリ改修・実ゲーム採用・正式配布物起動は未実施。

正式対象案は681パス中678件（通常671、条件付き7、除外3）、path TAB decision LFのSHA-256 `2c579f6efc68370cdcf4a2d5ccdead44deeb9b91a4d28208c34cb56d5b0c6e4b`。条件付き収録は固定OIDの静的審査済みだが正式収録承認は9bに残す。承認・manifestは外部固定、承認元の真正性・一意性・期限・失効は独立ゲートで照合する。CLIのハッシュ一致は署名・remote認証の保証ではない。旧候補A/Bおよび検証wheelは私的検証物であり正式配布物ではない。

レビュー済み4ファイルのLF SHA-256（受入同期では変更しない）：

| ファイル | SHA-256 |
|---|---|
| `docs/v610_deterministic_release.md` | `174b4dc5eabb68c49d99fea91f79f22add89e6c75a372356bd980f2bd5ccea71` |
| `scripts/build_v610_release_package.py` | `15eef0251dbf1ac936c1425b70731e22d17a7de83bc6b6e0ecfd8068bb8197c0` |
| `scripts/check_v610_release_package.py` | `3e7e3d23fd37f74d75bd0e323a0090b5fbd78076baf2987d19189fffe0841ef6` |
| `tests/test_v610_release_package.py` | `ae2eea18de54a0043b086933433569959cfded546888e18ed7aed691042db8f5` |

FW-610-9a ACCEPTED / CLOSED。正式受入41/42（97.6%）、未承認1件、Phase 9 IN_PROGRESS（1/2）。FW-610-9b READY / NOT_AUTHORIZED。正式入力固定・正式ビルド・checker・展開・wheel・正式配布物検証・タグ・Release・配布・アプリ改修・追加実API送信・資格情報取得・公開raw有効化は別途承認。今回の同期では公開せず、最新公開版6.0.0を維持する。

## 2026-12-28 ｜ FW-610-9b 正式受入・Phase 9 終了・v6.1.0 開発完了

FW-610-9b、Phase 9（2/2）、FW-610 は COMPLETED / ACCEPTED / CLOSED。Phase 0〜9 の全工程を完了し、正式受入42/42件（100%）、未承認0件となった。最新公開版は6.1.0。Web独立最終レビューで FW-610-9b-FORMAL-PREP、FW-610-9b-FORMAL-BUILD、FW-610-9b-ARTIFACT-VERIFICATION、FW-610-9b-PUBLICATION をそれぞれ ACCEPTED / CLOSED とした。AV01〜10 は10/10 PASS、PUB01〜08 は8/8 PASS、FINDING-01〜08 は RESOLVED。レビューZIPに残る途中停止の記録を含めて最終判定を確認した。

- 正式リリースの基点 F は `a1a32f3d2facefbb5bbc5c35cfe2ca1979cca5b4`、Tree は `ff8fa8462744f7ee6f38cab6df326b48d7ce18b2`。注釈付き v6.1.0 タグのオブジェクトは `e44309c6a2bbdba64ba5251893ec3f0e73474c4d`、解決先は F。
- [AI Character Framework v6.1.0](https://github.com/murayan1982/ai-character-framework/releases/tag/v6.1.0) を2026-12-28 09:02:05 JSTに正式公開。Release ID 500141824、Draft false、Pre-release false、Latest Release v6.1.0。タグ作成・通常push・Draft作成・公開は各1回、各アセットの添付は1回。
- 正式ビルド A/B 各1回のZIPとsidecarは全バイト一致。正式checker A/B 各1回が合格。公開アセット2件をダウンロードし、両原本とのサイズ・SHA-256・全バイト一致を確認した。ZIPは678件、CRC合格。GitHub自動生成のSource codeリンクは別途提供される。検証用wheel 111件は非公開。
- 全回帰1,241/1,241 PASS、failure・error・skip各0、検出・成功・承認済みIDの順序まで一致。受入試験25/25群PASS（各受入範囲）。公開Facade、公開API manifest、版情報の3 smoke PASS、live LLM checkのみ意図的SKIP。公開API127名（112＋15）、FW 6.1.0 / Text Chat API 4.1、公開raw DISABLED。
- Lunaの実API観測はcharacter経路の直接指定1回に限定。usage・実請求額・物理HTTP回数はUNKNOWN。最大出力長、他の要求の動作や費用は未証明。Gemini・Grok・rawの実サービス一般検証は未実施。アプリ互換性と移行試験は各受入範囲のオフライン比較・模擬・文書確認に限定し、実アプリへの移行は未実施。

| 正式配布物 | アセットID | bytes | SHA-256 |
|---|---:|---:|---|
| `ai-character-framework_v6.1.0.zip` | 955120590 | 2,210,109 | `fba02fc315715a0f94b367d9c6ec7db6a1f41909ebcb2941ec8c19d4ed1a0aaa` |
| `ai-character-framework_v6.1.0.zip.sha256` | 955121438 | 100 | `b8101ab02a7a31fd84b46e6a3153a0d4c058df6e6e04e0be670b90ea4c1f8ce2` |

| 独立レビュー証跡 | bytes / entries | SHA-256 |
|---|---|---|
| PUBLICATION-CORRECTIVE-R2 | 496,592 / 46 | `c61c3f5f31fb75da7cdd465b50f38403c1af9f343c4aa54ec35b08224e587918` |
| ARTIFACT-VERIFICATION-CORRECTIVE-R3 | 2,201,916 / 247 | `87f87b37c2b1a8ce9775fbed3effa23714fa6ad464175f33a6f5e1e1c11f00a7` |

正式ZIPには、再現性を確保するため、固定 F の公開前の台帳（正式受入41/42件、最新公開版6.0.0）を意図どおり収録した。公開後の受入同期は F の直接子として main のこの台帳だけを更新する。v6.1.0 タグは F に固定し、正式ZIP・sidecar・Release・アセットを維持する。今回の同期は既存証跡の照合に限定し、正式ビルド・checker・展開・wheel・全回帰・smokeの再実行は0件。
