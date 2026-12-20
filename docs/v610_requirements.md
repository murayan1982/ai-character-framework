# AI Character Framework v6.1.0 ｜ 要件定義

2026-12-16 · Phase 2 受入版 · Phase 1 承認済み・[Phase 2 詳細設計](v610_api_design.md)は承認済み · [ロードマップ](v610_roadmap.md) / [タスクと受入試験](v610_tasklist.md)

> 2026-12-20 ｜ FW-610-6a-DESIGN-REVISION（方針B）。v6.1.0のrawは対応するproviderの直接指定に限定する。既定chatの2候補に関する要件はcharacterに適用する。過去の調査・受入記録は当時の内容を保持する。

## 目的と基点

同一プロセスで、通常会話は従来の出力上限を維持し、長文生成セッションだけに別の上限を渡せるようにする。利用者が打ち切りや拒否を判別し、生成された本文を加工せずに検証できることを成功条件とする。

[調査基点](https://github.com/murayan1982/ai-character-framework/tree/4b1856cbc614226cbfef046f892282f5b5e57871) は v6.0.0。タグ 61e15f6 と main の比較対象は framework/{facade,text_chat_result}.py、llm/{factory,fallback_llm,openai_engine,gemini_engine,grok_engine}.py、registry/llm.py、config/calibration.py の9件で、内容は一致。配布ZIP、Windows作業ツリー、全ファイルの同一性は未確認。

現行は ask_result → ask → ask_stream の順に呼び出し、本文を連結して前後の空白を除去する。通常の反復終了だけでは生成完了を保証できない。各エンジンの感情タグ処理は JSON の [1] にも一致し得る。fallback は例外発生前に返した本文を取り消せない。

| 経路 | v6.0.0 の設定 | 確認すべき差異 |
|---|---|---|
| OpenAI | chat.completions、max_tokens=1000 | モデル別の引数、終了専用・usage専用チャンク |
| Google | chats.create、max_output_tokens=1000 | 候補なしの拒否、再生成したセッションの設定 |
| xAI | OpenAI互換、max_tokens=1000 | 推論モデルの予算、ストリームusage対応 |
| provider省略 | chat の Gemini → Grok。model は無視 | 両方が要求を満たすか事前確認 |

## 公開契約

create_text_chat_session の既存位置引数とキーワード専用 project_root を維持し、その後に次の2引数を追加する。引数は独立。raw を選んでも上限は増えない。

| 引数 | 既定値 | 契約 |
|---|---|---|
| max_output_tokens | None | 省略・None は MAX_TOKENS_NORMAL。明示値は正の int。bool、文字列、浮動小数、0以下は FacadeConfigError |
| response_mode | "character" | "character" と "raw" のみ。未知値と明示的な None は FacadeConfigError |

rawではproviderを明示する。modelのみの指定では直接指定にならない。providerだけを指定したときは、従来の別名正規化と既定エントリの解決を維持する。対応しない経路はSDK生成前にFacadeProviderErrorで拒否し、characterへの降格や他社への自動転送を行わない。公開rawの有効化は別途承認を要する。

明示指定が既定値より優先。環境変数やプリセットに新しい設定源を追加しない。既知の上限超過や非対応設定は SDK 呼び出し前に FacadeProviderError とする。未確認モデルでは上限明示またはrawの指定を拒否し、characterで上限省略の場合は既存の呼び出しを維持する。8,192 は試験値。上限はプロバイダーへの要求値で、可視本文の長さや費用を保証しない。

### 結果と失敗の扱い

TextChatResult の既存フィールド順と outcome 集合を維持。末尾に既定値付き finish_reason（既定 unknown）、usage（既定 None）をキーワード専用で追加する。usage は不変の値型で input_tokens、output_tokens、total_tokens は各 int または None。明示的な0を保持し、欠損を逆算しない。最終試行で報告された値とし、先行失敗分を含む総課金量とは区別する。public_metadata は既存の文字列マッピングを維持する。

| raw での観測 | finish_reason | ask_result の outcome |
|---|---|---|
| 正常終了が明示され、有効な本文あり | stop | completed。本文をそのまま返す |
| 正常終了だが空または空白のみ | stop | failed / empty_response |
| 上限到達。JSONが閉じていても同じ | length | failed / provider_request_failed |
| 拒否、フィルター | refused、content_filter | rejected、blocked |
| 利用者による割り込み | interrupted | interrupted |
| SDK例外 | error | failed。既存の例外分類を適用 |
| 理由欠損・未知値・矛盾 | unknown | failed。成功を推測しない |

raw の非成功時は結果の text を None とし、部分本文を成功履歴に入れない。中断・close は遅れて届く stop より優先。close 済みの要求は既存の session_closed を維持する。終了理由を取得してから本文の空判定を行い、拒否を空応答で覆い隠さない。

raw の ask は非成功時に安全な例外を送出する。ask_stream は終端確定まで本文を保留し、非成功時に本文・完了イベントを返さない。1試行の本文はUTF-8で16 MiBまで。超過時の扱いは詳細設計2fに従う。character のストリーミング、従来の成功判定とイベント順を維持し、終了理由を追加情報として提供する。厳密な採用判定には raw の ask_result を使う。

## 機能要件

| ID | 受入条件 | 主担当タスク | 試験 |
|---|---|---|---|
| FR-610-01 | セッションごとに出力上限を指定できる | FW-610-3a | T610-04 |
| FR-610-02 | 省略・None は1,000を維持する | FW-610-3b | T610-01、T610-02 |
| FR-610-03 | 不正値と既知の過大値は送信前に拒否する | FW-610-3a | T610-03 |
| FR-610-04 | 3社の対応引数へ値を無変更で伝達する | FW-610-3c、FW-610-3d、FW-610-3e | T610-04 |
| FR-610-05 | characterの既定ルートの両エンジンに同じ数値の上限を渡す | FW-610-3f | T610-05 |
| FR-610-06 | 終了理由を要求ごとに正規化する | FW-610-4b | T610-07、T610-09、T610-11 |
| FR-610-07 | raw で打ち切りを完了扱いしない | FW-610-4d | T610-08 |
| FR-610-08 | usage の各値の欠損と0を区別する | FW-610-4c | T610-10、T610-11 |
| FR-610-09 | raw ではタグ・空白・改行を保持する | FW-610-5a | T610-12、T610-13、T610-14 |
| FR-610-10 | rawは直接指定のみ。1要求につきFW生成試行は最大1回。受信前後を問わずFWによる自動再送・候補切替を禁止し、成功履歴だけを確定する | FW-610-6a | T610-15 |
| FR-610-11 | raw ではGeminiの関係性要約を呼ばない | FW-610-5b | T610-16 |
| FR-610-12 | 並行セッションと連続要求の結果を分離する | FW-610-4a | T610-06、T610-18 |
| FR-610-13 | 既存の例外分類と中断処理を維持する | FW-610-6b | T610-09、T610-17 |
| FR-610-14 | 公開情報を許可した型・項目に限定する | FW-610-6c | T610-19 |
| FR-610-15 | 既存カタログキーと経路を保ち、提供終了モデルの既定値を更新する | FW-610-3g | T610-21 |
| FR-610-16 | 解決したモデルと推論設定に応じて対応する引数だけを渡す | FW-610-3h | T610-22、T610-23 |

## 非機能要件

| ID | 受入条件 | 主担当タスク | 試験 |
|---|---|---|---|
| NFR-610-01 | 既存の呼び出し・位置引数・戻り型を維持する | FW-610-7d | T610-20 |
| NFR-610-02 | ルートimport時にSDKを読み込まない | FW-610-7c | T610-20 |
| NFR-610-03 | 例外・診断・追加メタデータに秘密や本文を含めない | FW-610-6c | T610-19 |
| NFR-610-04 | 全必須試験を通信禁止のFakeで再現できる | FW-610-7a | T610-01、T610-20 |
| NFR-610-05 | グローバル設定を書き換えない | FW-610-3b | T610-06 |
| NFR-610-06 | Realtime・Voice・Motionの回帰を防ぐ | FW-610-7b | T610-20 |
| NFR-610-07 | 中断・失敗後もcloseでき、遅延応答を破棄する | FW-610-6b | T610-17、T610-18 |
| NFR-610-08 | 非対応設定を無視・丸め・自動置換しない | FW-610-3f | T610-03、T610-05 |
| NFR-610-09 | 移行先、料金・推論・応答差、既存配布版に必要な操作を記載 | FW-610-8c、FW-610-8d | T610-24、T610-25 |

## モデル移行方針と互換性の範囲

冒頭の経路表は v6.0.0 の記録。以下は承認済みの設計で、実機・実API確認前。既定値変更は呼び出し形式を維持するが、回答品質・速度・課金額の同一性は保証しない。移行前に各社の価格表と代表的な会話の入力・出力・推論量を比較し、差が未測定なら明記する。

| キー | 移行先 | 送信方針 |
|---|---|---|
| openai_fast | gpt-6-luna | Chat Completions を維持。reasoning_effort は none とし、temperature は省略。max_completion_tokens のみで上限指定 |
| gemini_fast | gemini-3.1-flash-lite | max_output_tokens。推論設定を他社から流用しない |
| grok_fast | grok-4.3 | reasoning_effort は none |
| grok_reasoning | grok-4.3 | reasoning_effort は low |

characterでprovider省略時の chat は Gemini → Grok を維持。providerのみ指定した場合は既定エントリ全体を解決し、モデル名への変換で推論設定を落とさない。明示モデル名は勝手に置換しない。明示した Luna にも同じ引数制約を適用。Grok 4.3 の直接指定はカタログの2役を逆引きせず、推論設定を省略してサービス既定に委ねる。Grok の絶対最大値は未確認。明示値の許容範囲は下記のD1に従う。

Luna の推論既定は medium。none 以外では temperature を送らない。本設計では none でも省略し、従来の温度指定を外した影響を評価する。OpenAI の上限は推論を含む予算。既存モデル全体への引数の一括置換は行わない。旧名を明示した設定には変更方法を提示する。

### 根拠資料

- [OpenAI 廃止予定](https://developers.openai.com/api/docs/deprecations) ・ [Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) ・ [移行ガイド](https://developers.openai.com/api/docs/guides/latest-model) ・ [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
- [Google 提供終了一覧](https://ai.google.dev/gemini-api/docs/deprecations) ・ [Grok 移行表](https://docs.grok.com/developers/migration/may-15-retirement)

## Phase 1 要件レビュー ｜ 2026-12-16

16機能要件と9非機能要件を維持。次の数値は要求の検証に用いる値であり、サービス側の受理や生成量を保証しない。

| 経路 | APIへ渡す値 | 上限の意味と設計上の境界 |
|---|---|---|
| [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | max_completion_tokens | 推論分を含む。モデル出力上限128,000。noneでもtemperatureを省略する |
| [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) | max_output_tokens | モデル出力上限65,536。candidates_token_countとthoughts_token_countを混同せず、合計を再計算しない |
| [Grok Chat Completions](https://docs.grok.com/developers/rest-api-reference/inference/chat-completions) | max_completion_tokens | 可視本文のみ。推論・関数呼び出し分を含まない。省略時128,000はAPI既定値。絶対最大値は未確定。max_tokensは非推奨 |

D1の決定事項として、上限指定に対応する既知のGrok 4.3では1〜128,000をFWの初期対応範囲とし、それを超える明示値は未対応として拒否する。これはFW側の暫定制限。characterの既定chatでは両経路の共通範囲1〜65,536を送信前に検査する。どの経路も省略時はFWが1,000を送る。モデル未確認と絶対最大値未公表を区別する。明示値を丸めたり、無断で引数を落として再送したりしない。

### 終端と使用量

- [OpenAIストリーム](https://developers.openai.com/api/reference/resources/chat/subresources/completions/streaming-events/)ではchoicesが空のusage専用チャンクを許容。終了理由の取得後も末尾を処理し、切断時の未取得値はNone。拒否の明示があればstopだけで成功にしない。
- [Gemini](https://ai.google.dev/api/generate-content)では候補なしのブロック、本文なしのMAX_TOKENS、usage_metadataを本文処理の前に観測する。STOPはstop、MAX_TOKENSはlength。未対応の続行要求はunknownとして自動継続しない。
- OpenAI互換経路ではstop、length、content_filterを識別。ツール要求はraw本文の正常終了に含めない。xAIのusage取得方法をOpenAIと同一と仮定せず、報告された項目だけを公開する。
- usageは採用対象の試行単位。先行失敗分やSDK内部再試行を含む費用の計算には使わない。出力上限とusageの等値比較で打ち切りを推定しない。

### 責務の境界

FWが保証するのは単一試行の本文保持と終了状態。構文、14キー、事件ID、整合性、公平性、正式採用はVoiceMysteryが検証する。rawの完了はゲームでの採用を意味しない。音声認識モデルの移行は別件。実装・依存変更・外部生成・公開は未承認。
