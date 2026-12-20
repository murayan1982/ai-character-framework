# AI Character Framework v6.1.0 ｜ ロードマップ

2026-12-16 · Phase 2 受入版 · [要件](v610_requirements.md) / [タスクと受入試験](v610_tasklist.md)

> 2026-12-20 ｜ FW-610-6a-DESIGN-REVISION（方針B）。Phase 6のrawは直接指定と履歴隔離を対象とする。raw自動切替はv6.1.0の対象外。既定chatのcharacter経路は維持する。以下のPhase 0〜2時点の記録は過去の判断として読む。

## 現在地

Phase 0 の静的調査を完了。Phase 1 の要件・対象外範囲は承認済み。Phase 2 は[詳細設計](v610_api_design.md)を作成し、第4稿の独立レビューを実施。第5稿の修正案を承認し、Phase 2を完了した。設計は ChatGPT Web、承認後の実装とローカル検証は Windows の VS Code Codex、独立レビューは ChatGPT Web が担当する。受入と公開の判断はプロジェクト所有者が行う。今回の範囲は設計文書まで。

| Phase | 作業 | 完了条件 |
|---|---|---|
| 0 | 基点・アプリ・SDK調査 | main、タグ、Windows差分、モデル別制約、未検証範囲を記録 |
| 1 | 対象範囲 | 16機能要件と9非機能要件、延期項目の合意 |
| 2 | 公開・内部契約 | 下記の判断を記録し、独立レビューで重大な未解決事項がない |
| 3 | 引数検証と伝達 | 直接3社と既定ルートのFakeで上限と分離を確認 |
| 4 | 終了理由とusage | 本文なしの終端も取得し、要求間に情報が残らない |
| 5 | raw 本文 | 元の文字列と完全一致し、追加要約が起きない |
| 6 | raw直接指定・履歴隔離・ライフサイクル | rawのFW自動再送・候補切替、応答混在、二重完了、close後の通知がない |
| 7 | オフライン総合検証 | T610-01〜25と既存回帰の結果・未実施理由を記録 |
| 8 | 配布候補 | API一覧、移行例、版番号、除外対象、ZIPハッシュを照合 |
| 9 | 最終判断 | 独立レビュー後、明示承認された範囲のみ公開し照合 |

Phase 3 以降は未承認。Phase 4 と5の個別試験後も、Phase 6 の統合確認までは raw の受入を確定しない。実プロバイダー試験 7e は別枠。未実施時は実測済みと表示しない。

## 設計レビューの判断記録（最終決定は詳細設計2f）

| ID | 検討時の案と理由 | 判断材料・担当 |
|---|---|---|
| D1 | 未確認モデルと既知モデルの最大値未公表を区別。Grokの暫定範囲は要件書を参照 | 0d・2a で固定SDKと公式資料を照合。対応表の保守負担も評価 |
| D2 | raw のストリームは終端まで保留し、不完全な本文の流出を防ぐ | 2b で途中表示の必要性、遅延、メモリ、キャンセルを比較 |
| D3 | 方針Bに改訂。rawは直接指定のみ。受信前後を問わずFWの自動再送・切替なし | 改訂T610-15でprovider省略拒否、直接指定の単一試行と失敗履歴隔離を検証。characterの従来挙動を維持 |
| D4 | 結果型に既定値付きフィールドを追加 | 2c・2d で位置引数、等価性、直列化、公開型の追加、manifestを比較 |
| D5 | 失敗したraw試行の履歴を隔離 | 2b で各社の履歴復元可否を調査。復元不能なら再利用を止める契約を評価 |
| D6 | FW 6.1.0、Text Chat API 4.1 を候補とする | 2f で互換性を判定。既存呼び出しの挙動変更が不可避なら版と範囲を再検討 |
| D7 | 既定モデルと引数を組で移行する | 2g でプロバイダーのみ、モデル明示、既定ルート、旧版固定を分けて検証。2f の前に判断 |

## 提供終了までの移行計画

OpenAI の gpt-4o-mini と 2024-07-18 版は2027年1月14日提供終了予定。通常会話の移行は VoiceMystery の生成試験 P2 から独立させる。FW候補を両アプリで並行検証し、期限前に配布・利用者の更新期間を確保する。v6.1.0 全体が間に合わない場合は、モデルと引数の互換修正だけの保守版を別途審議する。

- [DesktopMina](https://github.com/murayan1982/DesktopMina/blob/cc0ec15c944573934890a9f3656838aa539a6b75/framework_chat.py) は DESKTOPMINA_MODEL が空なら None を渡す。新FWの採用、パス・版チェック、配布説明、旧名を明示した環境設定を確認。アプリ側の既定名の二重管理は避ける。オフラインデモは独立して回帰確認。
- [VoiceMystery](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/config.py) は VOICEMYSTERY_MODEL が空で OpenAI の場合に旧名を補う。新FW採用と同時にアプリ既定値を更新し、明示値優先と Gemini・xAI のモデル必須を維持。通常会話と生成を別々に確認する。
- 旧FWへの単純なモデル名上書きは移行完了としない。旧版へ戻しても提供終了後の接続は保証できない。代替の検証済み経路がなければ利用不能を案内し、自動的に他社へ転送しない。

## アプリへの導入順

1. FW単体の契約を確定し、独立した配布候補で検証する。既存アプリのvendorは変更しない。
2. [VoiceMystery P1](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/framework_runtime.py) は 6.0.0 のパス・版検証を伴う。別作業で生成ロールだけに対応providerを直接指定して raw と試験上限を設定し、終了理由とusageをアプリまで渡す。会話ロールは character と上限1,000を維持し、OpenAI既定モデルは下記に従い移行する。
3. P2 は未承認。承認後も最初は Trial 01 のみ。CASE-101 の生成量、時間、費用、構造を評価し、後続試験の判断を分ける。VM-6d への着手や正式採用を含めない。
4. [DesktopMina](https://github.com/murayan1982/DesktopMina/blob/main/framework_chat.py) はパスと版の固定を別途更新する必要がある。DRC は接続経路の確認後に導入要否を決める。既存版の継続利用を妨げない。

## 今回の対象外

JSON Schema強制、JSON修復、料金計算、自動再生成、temperatureの公開指定、タイムアウト・再試行回数の公開設定、モデル能力の動的検索、各アプリの実装・配布（移行設計と互換性試験は対象）。rawの自動切替は、要求全体の未送信証明と切替時の安全性を別途審査できる将来版に延期する。SDK既定の再試行とcharacterのFW fallbackは区別し、1要求をHTTP 1回と仮定しない。


## Phase 0 静的調査の記録

| 対象 | 根拠と影響 | 確認先 |
|---|---|---|
| DesktopMina | 6.0.0固定。モデル省略時はFWに委譲。ask_resultのis_completedとtextを利用 | T610-24 |
| VoiceMystery | 6.0.0固定。[text_conversation.py](https://github.com/murayan1982/VoiceMystery/blob/9a2e64ff3961e9e47968060b324eed51568e35f6/bridge/text_conversation.py)はask_result成功時に本文をProviderResultに渡す。finish_reasonとusageは伝わらない | T610-25。アプリ移行時に別途、伝達か破棄かを明示する |
| DRC | [設定](https://github.com/murayan1982/daily-rhythm-companion-public/blob/0c1024c33ff2a1a559b7790d556048482a863dcc/backend/app/config.py)はFRAMEWORK_PROJECT_ROOT等を参照。[会話](https://github.com/murayan1982/daily-rhythm-companion-public/blob/0c1024c33ff2a1a559b7790d556048482a863dcc/backend/app/services/framework_text_chat_drc_live_reply.py)は署名から引数を選びprovider省略でaskを呼ぶ。この経路で版の直接固定は未確認。招待アドバイスのGemini直接接続はFW移行対象外 | T610-20。実配備版は未検証 |

[OpenAI 2.31.0](https://github.com/openai/openai-python/blob/v2.31.0/src/openai/resources/chat/completions/completions.py)はmax_completion_tokens、stream_options、reasoning_effortを定義し、[型定義](https://github.com/openai/openai-python/blob/v2.31.0/src/openai/types/shared/reasoning_effort.py)はnoneとlowを許容。OpenAIとxAIに使用する同SDKの[既定値](https://github.com/openai/openai-python/blob/v2.31.0/src/openai/_constants.py)は再試行上限2、タイムアウト600秒、接続5秒。要求全体の所要時間の上限とは扱わない。

[Google GenAI 1.70.0](https://github.com/googleapis/python-genai/blob/v1.70.0/google/genai/_api_client.py)のretry_optionsがNoneの分岐は1試行。タイムアウト未指定でNoneを渡す経路がある。[チャット処理](https://github.com/googleapis/python-genai/blob/v1.70.0/google/genai/chats.py)は終端理由を含むチャンクを返す。SDKの型と実装を静的に調査した範囲。実際の送信形式は偽transportで確認し、サービス受理とは区別する。

## 次の判断

Phase 0〜2は14/42件受入。次は設計文書4件のコミット前照合。FW-610-3aは着手可能な設計状態だが、実装は別途承認後に開始する。固定SDKの試験には別のPython 3.12環境を推奨。現環境の更新や新環境作成は未実施。
