# AI Character Framework v6.1.0 ｜ Phase 2 詳細設計

2026-12-16 ｜ Phase 2 受入版・ACCEPTED ｜ [要件](v610_requirements.md)・[工程](v610_roadmap.md)・[受入台帳](v610_tasklist.md)

> 2026-12-20 ｜ FW-610-6a-DESIGN-REVISION（方針B）。rawの経路選択と切替については本改訂が旧2b・2fのD3に優先する。履歴隔離、確定順、本文保護、情報保護は維持する。

対象は [main 4b1856c](https://github.com/murayan1982/ai-character-framework/tree/4b1856cbc614226cbfef046f892282f5b5e57871)。Phase 1で承認した25要件を具体化する。第5稿の修正を含むD1〜D7を承認済み。2fの具体的な条件を優先する。実装は未承認。

## 2a・2g ｜ 呼び出しと解決順（D1、D7）

現行 factory の preset、character_name、provider、model は順序・既定値とも維持。キーワード専用 project_root の後に max_output_tokens（int または None、既定None）、response_mode（character または raw、既定character）を追加。既存の戻り型と TextChatSessionInfo は維持する。

1. 新規引数の型と値を検証。boolを含む整数以外、0以下、未知モード、明示したモードのNoneは FacadeConfigError。上限のNoneは省略と同じ。明示指定の有無を保持する。
2. 既存のpresetと文字設定を解決。characterのprovider省略時は従来どおりmodelを使わずchatルートを解決。rawでprovider省略・None・modelのみなど直接指定にならない場合は、既定ルートを使用せずFacadeProviderErrorで拒否する。両候補がraw対応でもSDK・Engine生成、要求登録、開始通知、送信は各0回。providerだけなら別名を正規化し、最初の該当エントリ全体を選ぶ。モデル明示時は入力名を保存し、他モデルへ自動移行しない。
3. SDKを生成する前に全候補を検証。明示上限の非対応・既知範囲超過は FacadeProviderError。未知モデルでcharacterかつ上限省略なら既存経路を維持。rawは終端を取得できる確認済み経路に限定する。引数の切下げ・再送による互換化は禁止。
4. 不変の設定をセッション内の候補ごとに渡す。LLM_CATALOGや共有定数を書き換えない。明示1,000と省略の数値は一致するが、能力検証は明示時のみ追加する。

| 選択 | 送信形式 | 境界試験 |
|---|---|---|
| openai_fast / Luna明示 | reasoning_effort=none、temperature省略、max_completion_tokens | 128,000と128,001 |
| gemini_fast | max_output_tokens、再構築時も同値 | 65,536と65,537 |
| grok_fast / grok_reasoning | 同じgrok-4.3にnone / lowを個別指定。max_completion_tokens | FW暫定128,000と128,001 |
| grok-4.3を明示 | 推論設定は省略しサービス既定を使用。二つの役割から逆引きしない | カタログ順を変えても明示時の送信内容が同じ |
| characterの既定chat | Gemini → Grok。両方に同じ数値を渡す | 65,537では両方とも送信0回 |

モデルごとに上限の意味は異なる。Grokの数値はFWの初期対応範囲。既定chatで有効な値を制限するため、暫定値の判断は2fに記録。プロバイダーの料金、推論分、フォールバックの追加費用は合算しない。料金の実測比較は未実施。単価と移行時の差は配布前に8dで確認する。

## 2b ｜ 内部ストリームと履歴（D2、D3、D5）

[現行Facade](https://github.com/murayan1982/ai-character-framework/blob/4b1856cbc614226cbfef046f892282f5b5e57871/framework/facade.py) の ask_result は ask を呼び、ask は ask_stream の連結結果を返す。既存の文字列だけから終了理由を復元できないため、要求ごとに内部の観測情報を渡す。セッション共有の「直近の結果」は使わない。

- 既存BaseLLMに必須の抽象メソッドを増やさない。既存の本文・感情の組を維持。対応エンジンには任意の内部経路を設け、タグ除去前の本文、終了情報、使用量を別々に渡す。既存Fakeはcharacterでunknown / Noneに退避。rawで非対応なら送信前に拒否する。
- 各要求の世代番号と試行番号を照合する。別セッションは独立。同じrawセッションの重複実行は先行要求を維持し、後発だけinvalid_request。resetで世代を進め、旧世代の本文・使用量・履歴を破棄する。
- rawは対応する直接指定1候補に限定し、1要求のFW生成試行は0〜1回。接続前の一時障害、受信前の失敗、空白を含む部分受信、拒否、終了情報・usageのみ、送信状態不明、取消、解放失敗を含む全経路でFWの同一候補への自動再送と別候補への切替は0回。retryableは自動送信の許可を意味しない。SDK内部再試行は別計数とし、HTTP回数・課金回数の上限は保証しない。
- rawの履歴は確定済みのユーザー入力と応答だけを保持。試行時にはその複製を使用する。OpenAI互換のhistoryへの追記は試行内に限定。Geminiは試行用チャットを確定済み履歴から組み直し、気分要約を実行しない。試行間でSDK固有の履歴オブジェクトを共有しない。履歴を忠実に再構築できない場合は生成前に失敗を返す。
- 受信中は本文を2fの上限付きバッファに保持。正常終了候補を受けても末尾のusageまで消費し、自然終端と理由の整合を確認。生のSDKチャンクは保存しない。バッファは本文量に比例し、初回表示は終端後となる。トークン数はバイト数を保証しない。保護上限は末尾の2f案を参照。

### 確定と通知

rawでは本文の結合後、世代・中断・close・理由・空本文を検査し、同じ排他区間で結果と履歴を一度だけ確定。ロックを保持したまま外部コールバックを呼ばない。確定前のcloseはsession_closed、reset・中断はinterrupted。確定後に届く中断は確定済みの成功を覆さない。close後の追加通知は抑止する。

| 公開入口 | raw成功 | raw非成功 |
|---|---|---|
| ask_result | completed と完全な本文 | 下表の結果。本文はNone |
| ask | 元の空白を含む全文 | 安全なFacadeError系例外 |
| ask_stream | 終端確定後に全文を1回だけ返す | 本文をyieldせず反復時に安全な例外 |

rawの開始通知後、成功時は全文のRESPONSE_DELTAを1回、RESPONSE_COMPLETED、TURN_COMPLETEDの順。失敗時はTURN_FAILED、中断時はTURN_INTERRUPTED。close時は既存のclose処理を優先する。legacy通知は既存変換経路からのみ発火。ジェネレーターの最初のyield前に成功通知まで完了させ、呼出側が再度反復しなくても後処理を残さない。characterでは逐次表示と従来順を維持する。

## 2c ｜ 結果・互換性（D4）

TextChatResultは既存6フィールドを維持し、finish_reason（既定unknown）とusage（既定None）をキーワード専用で追加。既存のcompleted、failed、interrupted生成関数でも任意指定とする。interruptedは既存のrequest_cancelledとretryable=Trueを保持。rawの中断は下表と2fに従う。追加項目は比較対象外とする。既存の位置引数・パターン照合・等価性を維持する一方、asdictやfieldsには2項目増える。固定キーの読取側には旧6項目の明示抽出例を提供する。

TextChatUsageは不変の値型。input_tokens、output_tokens、total_tokensは個別に非負整数またはNone。不正値・boolは欠損として扱い、0は保持。全欠損ならusage=None。累積値は足さず項目ごとに最後の有効値を使用。OpenAI互換はprompt_tokens、completion_tokens、total_tokens、Geminiはprompt_token_count、candidates_token_count、total_token_countから対応づける。追加の推論分は二重加算しない。最終試行だけを返す。

| rawでの観測 | outcome / finish_reason | public_error_code |
|---|---|---|
| 正常終了と非空本文 | completed / stop | None |
| 正常終了、空白のみ | failed / stop | empty_response |
| 上限到達 | failed / length | provider_request_failed |
| 明示拒否・安全フィルター | rejected / refused、blocked / content_filter | None |
| 中断・reset | interrupted / interrupted | request_cancelled |
| close済み | failed / error | session_closed |
| SDK例外・途中切断 | failed / error | 既存分類。未分類ならprovider_request_failed |
| 自然終端で理由欠損・矛盾・ツール要求 | failed / unknown | provider_request_failed |

close・取消を先に判定。明示された安全フィルター、拒否はstopより優先。stopとlengthの併存はunknown。後続の通信例外で成功を確定しない。rawの本文受信後や拒否・不完全終了ではretryable=False。characterは終了情報を観測しても従来のoutcome判定を変えない。既存の公開イベント本文を除き、診断には生成本文・入力・秘密・生例外を載せない。

## 2d・2e ｜ 互換性と試験（D6）

目標はFW 6.1.0、Text Chat API 4.1。TextChatUsageはframework.text_chat_resultから参照。ルートの既存127名は変更しない。旧版の検証記録を新しい期待値で書き換えない。

| 試験群 | 独立に確認する観測点 |
|---|---|
| T610-01〜06、21〜23 | 設定解決、各上限の境界、送信件数、固定SDKと偽transportによる送信JSON。実鍵不要で外部送信を遮断 |
| T610-07〜11 | stop後のusageのみ、拒否とstopの併存、切断、理由矛盾、空choices、欠損と0。3入口の戻り値と通知数を突合 |
| T610-12〜16 | 全文字境界の分割、空白のみの初回チャンク後の例外、初回受信前の一時障害でもFW再送0回、rawの既定ルート拒否、履歴の再構築失敗、11ターン目の内部要求数 |
| T610-17〜19 | 同期点を設けて確定直前・直後にclose／reset／interrupt。旧世代の結果、本文、イベント、秘密の流出を検出 |
| T610-20、24〜25 | 旧6引数の構築、asdict差分、SDKなしimport、旧Fake、DRCのask、DesktopMinaの既定解決、VoiceMysteryの生成ロール分離 |

承認後の比較候補は python -B scripts/run_v600_unit_tests.py と python -B scripts/check_v600_aggregate_conformance.py --source-only。まず旧基点で実行し、公開名・件数を固定する旧契約と新契約を分離する。旧828件は過去の記録。新規検証は別に件数を記録し、実接続operatorは含めない。

## 2f ｜ 第4稿の独立レビューと第5稿の修正案

判定は第4稿に要修正。第5稿の修正を含めて全7項目を設計として承認。下表は第4稿に対する指摘と採用条件。実装・実行試験は未実施。比較対象は冒頭の固定コミット。行番号は同コミット基準。

| 判断 | 判定・理由 | 確認試験 |
|---|---|---|
| D1 | 条件付き採用。Grokの128,000をFWの暫定対応上限に限定。上限未指定の既存characterでは未知モデルも維持 | 03、05、21 |
| D2 | 修正。rawは終端確認後に1回返す。本文量の独立した上限と異常終了時の後処理を追加 | 08、11〜14、17 |
| D3 | 修正。方針B。rawは直接指定のみ。FallbackLLMを使用せず、FWの自動再送・切替を常に禁止する | 15、19 |
| D4 | 修正。TextChatUsageは結果モジュールで公開し、ルート127名は固定。中断の既定値を訂正 | 09、20 |
| D5 | 修正。確定・通知・解放を分け、通知中の取消と履歴再構築の失敗を定義 | 15、17、18 |
| D6 | 候補維持。既存の厳密な直列化利用者への移行注記と旧版回帰の分離が必要 | 20、24、25 |
| D7 | 条件付き採用。旧名の明示値を置換しない。料金差・推論既定・非対応時の扱いを移行資料で明示 | 21〜25 |

### 重点指摘と修正内容

1. **ルート公開名と旧試験**。[public_api.py 256行](https://github.com/murayan1982/ai-character-framework/blob/4b1856cbc614226cbfef046f892282f5b5e57871/framework/public_api.py#L256) は127件以外で例外を送出。[既存テスト95・325行](https://github.com/murayan1982/ai-character-framework/blob/4b1856cbc614226cbfef046f892282f5b5e57871/tests/test_aggregate_conformance.py#L95) は公開名数と旧検証器の828件定数を固定する。T610-20は旧127名の集合と順序、ルートに新しい型がないこと、結果モジュールの型取得、asdictの8項目、旧6項目の抽出結果を確認。旧aggregateは旧基点だけで実行し、新規試験を含む版の件数には流用しない。
2. **完了通知中の再入**。[facade.py 700〜745行](https://github.com/murayan1982/ai-character-framework/blob/4b1856cbc614226cbfef046f892282f5b5e57871/framework/facade.py#L700) はcontextの存在で中断を受け付け、closeも同じcontextを参照する。rawでは処理中、確定済み通知中、解放済みを区別。確定済みのcontextは通知用に残しても中断対象にせずNO_ACTIVE_TURN。閉鎖後はALREADY_CLOSED。次要求は解放まで拒否。未確定時にresetなら旧世代を取消し、確定後のresetなら履歴を消して後続の旧通知を打ち切る。結果は巻き戻さない。
3. **通知の順序**。候補一覧を複製した後でも各通知・各購読者の開始直前に世代と閉鎖を確認。通知開始の登録とcloseを同じロックで直列化し、実行はロック外。開始済みの呼出しは完走可。close自身の通知を除き新規通知を停止する。成功確定後の最初のdelta内でcloseしても、結果は成功で後続の完了通知は0件。legacy通知にも適用。T610-17は2購読者で再入を再現し、close、reset、interruptを個別に検査する。
4. **試行の独立と情報保護**。[fallback_llm.py 24〜29行](https://github.com/murayan1982/ai-character-framework/blob/4b1856cbc614226cbfef046f892282f5b5e57871/llm/fallback_llm.py#L24) は例外文をデバッグ出力し得る。rawの自動切替は一律禁止。HTTPの最終例外や原因の一致から要求全体の未送信を推定しない。例外文字列で分類しない。既存経路を含め診断出力は安全な分類値に限定。T610-19は標準出力・標準エラー・ログも検査する。
5. **履歴と解放**。[openai_engine.py 35行](https://github.com/murayan1982/ai-character-framework/blob/4b1856cbc614226cbfef046f892282f5b5e57871/llm/openai_engine.py#L35) では応答前にユーザー入力が履歴へ入る。rawの各新規要求では確定履歴の複製から再構築し、復元不能なら追加送信0件、failed / error / unsupported_capability。中断・例外・上限超過時もfinally相当で試行を解放。SDKに取消機能がない場合は論理取消とし、即時通信停止や課金停止は保証しない。
6. **中断結果**。[text_chat_result.py 123行以降](https://github.com/murayan1982/ai-character-framework/blob/4b1856cbc614226cbfef046f892282f5b5e57871/framework/text_chat_result.py#L123) は既にrequest_cancelled、retryable=True。既存生成関数の既定を変更せず、rawの中断結果だけは既存の値型を直接構築してretryable=False。拒否とフィルターは専用のoutcomeを使い、成功判定はis_completedに限定する。

### 保留本文の保護と追加境界試験

rawの1試行にUTF-8本文16 MiB（16,777,216バイト）を上限とする。これは実測前の設計判断であり、プロバイダー上限やプロセスのメモリ総量とは独立。空チャンクは蓄積せず、小片を連続バッファにまとめる。追加前に残量を検査し、超過時は切り詰めず failed / error / provider_request_failed、retryable=False、本文・履歴・切替なし。既存characterに適用しない。T610-08で境界直前・一致・1バイト超過を日本語混在で確認。トークン上限到達のlengthと混同しない。

### 判定範囲

上記は静的レビュー。API提供側の実受理、単価差の実測、処理中の実メモリ、テスト実行は含まない。第5稿で承認された事項は、ルート127名維持、本文保護値、取消と完了の優先順、Grok暫定範囲。実装承認は別途必要。
