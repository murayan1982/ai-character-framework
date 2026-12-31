# FW-620-02-CORRECTIVE-R1 Structured Outputs 機能・公開契約設計書

2026-12-31 JST ｜ DESIGNED / REVIEW_PENDING ｜ 再評価 6/6 PASS

本書は独立レビュー対象の設計仕様。正式受入1/4件（25.0%）、FW-620-01 ACCEPTED / CLOSED、FW-620-03・04 NOT_AUTHORIZED。設計の承認と実装の許可は別。R-01〜10を満たすため、既存のText Chat factoryに任意の構造化設定を追加し、明示指定時だけ本文を加工せずに検証・確定する経路を採用する。

## 0. 基点・根拠

- E:/work/deverop/AI-Character-Framework/Development、main、origin https://github.com/murayan1982/ai-character-framework.git。HEAD・origin/main・リモートmainは 1a7c4ddb279c8cfd40f3e3017c95a21ccdaae449、親 d6b36bf6f3fd0cda349af345a11120db247d472b。ローカルとリモートのv6.1.1剥離後は c50e2a469c27209cfecae1d338bd342820284df2。
- Get-FileHashで承認原本と一致。docs/v620_requirements.md 09aad2c71ba747314ca76ec71f0d10b90ab4c5f8ae7ab93ffadd06cc621592cf、docs/v620_roadmap.md 6b55c4ff3f1b36722b45e8c8239a593f03fd324ca17ef66658624684b05b8da3、docs/v620_tasklist.md e747e0d36149330be4b2b1b912d535b2138d0fad7d37a3ad74369ba2c5b22222、../temp/FW-620-01-investigation-report.md 4c25eb127fc8187200d548dd1a55c2c54eb471bdef6d75a57f87dcbbc4703d5e。
- 01のC1〜C4でタグ除去が配列[1]と文字列内のタグを消し、ask_resultだけが外側の空白も除去した。C5では本文のあるlength・content_filter・refused・unknownもcompletedになった。VMで過去に発生した構文エラーの根本原因は未確定。
- 01で照合した[GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)、[Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)、[Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)とVM-6l-P2-STRUCTURED-OUTPUT-PREP-investigation-plan.mdを根拠とする。現venvはopenai 2.32.0。正式依存はrequirements.txt 10行の2.31.0。型の存在と実際の受理は別に検証する。

## A. 公開API・版契約（AC-02-01、R-01・09、T1・T9）

採用するシグネチャ。末尾のキーワード専用引数のみ追加する。

~~~python
def create_text_chat_session(
    preset: str | None = None,
    character_name: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    *,
    project_root: str | Path | None = None,
    max_output_tokens: int | None = None,
    response_mode: Literal["character", "raw"] = "character",
    structured_output: dict[str, object] | None = None,
) -> TextChatSession: ...
~~~

省略・Noneは既存経路。指定時は組込みdictでキーをnameとschemaの2個に限定する。nameはASCIIの英数字・下線・ハイフン1〜64文字、空白の補正なし。schemaはCのdict。strictはFWが固定し、引数内のstrict・type・SDKオプションは拒否。factory入口で型・設定・スキーマを検査し、設定読込やSDK生成より先に拒否する。入力不正は既存FacadeConfigError、対応外の経路・上限超過・rawはFacadeProviderError。値を含まない固定メッセージを使用し、同時違反時は引数形状と型、経路、スキーマの順。未知のfactoryキーワードはPythonのTypeError。セッション情報・互換プロファイル・結果のpublic_metadata・reprに設定やスキーマを載せない。

公開型の追加は不要。framework/__init__.py 29・149行、framework/public_api.py 66・226–247行、docs/v600_root_public_api_manifest.jsonを維持し、127名・順序・__all__・wildcardを保つ。既存の位置引数、戻り値型、通常セッションのイベントと呼び出しは維持する。専用factoryの追加は公開名と利用側の変更を伴うため、既存factoryと専用内部経路の組合せを選ぶ。

設計例。双方とも既存の公開factoryを使用する。

~~~python
from framework import create_text_chat_session

with create_text_chat_session(provider="openai", model="gpt-6-luna") as session:
    old = session.ask("短い挨拶をしてください")

shape = {
    "type": "object",
    "properties": {"values": {"type": "array", "items": {"type": "integer"},
                              "minItems": 1, "maxItems": 3}},
    "required": ["values"], "additionalProperties": False,
}
with create_text_chat_session(
    provider="openai", model="gpt-6-luna", max_output_tokens=256,
    structured_output={"name": "sample_values", "schema": shape},
) as session:
    result = session.ask_result("値1を含む配列をJSONで返してください")
    # 成功例 outcome="completed", finish_reason="stop", text=' {"values":[1]}\n'
~~~

版は互換的な任意機能追加としてText Chat API 4.2を採用。framework/version.py 10–18行、pyproject.toml 59行、docs/v611_roadmap.md 41行のA案を継承。03の別承認でSOURCE 6.2.0、LATEST_PUBLISHED_RELEASE 6.1.1、TEXT_CHAT_API_VERSION 4.2を候補ソースに設定し、音声・Realtime・Motion・能力定数を維持。04で固定したソースは公開後も変更せず、最新公開6.2.0は受入台帳で記録する。現在は6.1.1 / 6.1.0 / 4.1。

framework/facade.py 80–99行のinfoとframework/session_compatibility.py 58・195–198・324–347行の新規TEXT_CHATプロファイルは4.2。保存済み4.0・4.1は元値のまま復元し、その他や別kindの版の交差は拒否。旧プロファイルの復元で構造化を自動有効化しない。docs/public_facade.md 61–162行、docs/app_integration_contract.md 33–56行の現行案内を更新し、過去版の記録を残す。

## B. 許可とSDK伝達（AC-02-02、R-02・R-06、T1・T2）

| 指定 | 判定 |
|---|---|
| provider="openai"、model="gpt-6-luna"、response_mode="character"、上限Noneまたは1〜128000の組込みint | 許可。Noneは1000 |
| providerまたはmodel省略・None、空文字、別名、大小文字違い、前後空白、未知・他社・別モデル | FacadeProviderError。正規化・既定選択・fallbackなし |
| raw併用、128001以上 | FacadeProviderError。送信0 |
| provider・modelの異型、上限0・負・bool・浮動小数・文字列、未知mode | FacadeConfigError。送信0 |

明示モデルを必須とし、既定カタログ変更による暗黙の切替を防ぐ。facade.py 1401–1511・1528–1590行で通常の解決前に照合。framework/text_generation_settings.py 18–47行の凍結設定に非公開の構造化仕様を保持し、llm/factory.py 49–84・140–155行でrequires_generation_supportに含めて再検査。OpenAIEngineの初期化でも同じ制約を確認。設定はセッションに固定し、明示OpenAIの一経路だけでSDKへ渡す。

~~~python
# 構造化時のcreate引数例。messagesは確定済み履歴のコピーと今回のuser。
client.chat.completions.create(
    model="gpt-6-luna", messages=messages, stream=True,
    reasoning_effort="none", max_completion_tokens=256,
    response_format={"type": "json_schema", "json_schema": {
        "name": "sample_values", "schema": shape_copy, "strict": True}},
    stream_options={"include_usage": True},
)
~~~

| 境界 | 通常 | 構造化 |
|---|---|---|
| llm/openai_engine.py 18–43・77–96行 | 従来のLuna引数5個、他モデルの既存設定 | 同じ5個とresponse_format・stream_optionsのみ |
| SDK初期化 | OpenAI(api_key=...)の既定（現環境retry 2） | OpenAI(api_key=..., max_retries=0) |
| FW再送 | 現行の解決・fallback契約 | 1要求1回。書式の除去、再送、他社切替、内部再生成なし |
| 結果 | 既存会話処理 | 専用収集・検証・確定 |

既存SDKのchat/completion_create_params.py 213行、chat_completion_stream_options_param.py 10–24行と_client.py 118行の型を参照。Responses APIのtext.format、旧JSON mode、任意kwargsの転送は対象外。FINDING-01の固定版照合はFで必須化する。

## C. スキーマ検査と不変保持（AC-02-03、R-03、T3・T4）

標準ライブラリで扱える限定語彙を採用。新規依存なし。framework/_structured_schema.pyのfreeze_schemaで構造検査と不変化、validate_instanceで同じ語彙の全制約を確認する。汎用JSON Schema処理系や外部参照解決は不要。未知・未対応・矛盾する指定を削除して送ることは禁止。

| 構造 | 許可するキーと値 |
|---|---|
| ルート | type="object"必須。objectの指定に加え$defsのみ追加可。root anyOf・$ref不可 |
| object | type、properties（非空dict）、required（全プロパティ名を重複なく各1回）、additionalProperties=falseを必須。値は各子スキーマ |
| array | type、items（単一スキーマ）必須。minItems・maxItemsは任意、0〜1024の整数、下限≦上限 |
| string | type必須。minLength・maxLengthは任意、0〜131072の整数、下限≦上限。Unicodeコードポイントで測定。patternは下記に限定 |
| integer | type必須。minimum・maximumは任意、絶対値9007199254740991以下の整数、下限≦上限 |
| boolean | type必須。true/falseのみ |
| enum | string・integer・booleanに任意追加。同型の非空リスト、重複なし。全候補が同じノードの他条件を満たす |
| anyOf | ルート以外で単独キー。2〜16個の許容スキーマ。少なくとも1枝が一致。複数一致も可 |
| $defs・$ref | ルートの非空定義辞書。参照は単独キーで厳密に #/$defs/名前。定義名はnameと同じ制約。全定義を先行登録し、未解決参照・到達不能定義は拒否 |

typeは単一文字列。number、null、型配列、const、format、description、uniqueItems、allOf、not、if/then/else、dependentRequired、patternProperties、外部URI、任意のJSON Pointer等は拒否。省略可能キーは別々の閉じたobjectをanyOfで表現する。単一objectでrequiredを減らす方式は拒否する。

patternはASCIIの先頭^・末尾$付き。固定の英数字・下線・ハイフンの接頭辞に、任意で [a-z]、[A-Z]、[0-9]、[a-z0-9]、[A-Z0-9]、[a-z0-9_] のいずれか1クラスと {n} または {m,n} を続ける形のみ。固定文字列のみ、クラスのみも許容。例は ^FT-[0-9]{3}$。1≦m≦n≦128、式全体128文字以下。文字列全体をASCII fullmatchし、末尾改行は一致させない。先読み、入れ子量指定、逆参照は拒否し、処理量と方言差を抑える。

### 上限と検査手順

- 01で参照した公式ガイドの上限はルートと各定義ごとに5000プロパティ、最大10階層、プロパティ名・定義名・列挙等の文字合計120000、enum計1000値、250値を超える単一enumは文字合計15000。一般モデルの対応範囲を前提とし、微調整版は対象外。FWの次の上限は独自の保護策であり、サービス側の受理を保証しない。
- schema全体でpropertiesのキー出現数512、定義64、enum計256値、単一enum128値。全キーと文字列値のコードポイント合計32768。nameを含む設定をUTF-8、ensure_ascii=False、区切り最小、入力順維持で直列化して65536バイト以下。dict・list・各スカラーを各1ノードとして合計4096以下。共有部分も出現ごとに数える。
- ルートと各定義を別々に深さ1とし、propertiesの値、items、anyOf各枝で+1、$refは葉として各10階層以下。$defs辞書自体は別定義の入口。参照深さは以下の凝縮グラフの重み付き最長経路で測り、上限8とする。
- 検査前に組込みdict/list/str/int/boolだけを許可。非文字列キー、サロゲート、float（非有限を含む）、None、独自オブジェクト、巨大整数、Pythonコンテナの祖先再訪を拒否。生コンテナ深さは32以下。参照文字列による再帰とPython循環を分ける。検査中の呼出し元による同時変更は禁止。設定は検査済みの不変UTF-8バイト列をセッションごとに保持し、各送信で新しいdictへ復元。入力元、SDKの書換え、他セッション、resetの影響を遮断する。
- 生成データは本文UTF-8 131072バイト、ルート深さ1から最大16、キーを除く値ノード8192以下。入れ子を文字列・エスケープを識別して事前点検し、解析後も実ノードを確認。anyOfと参照は同じデータ位置で評価し、検証 work はノードとスキーマ位置の組ごとに結果を再利用し最大65536評価。上限超過は失敗。個別制約と総量の両方を満たす必要がある。

### DESIGN-FINDING-01　事前検査の処理量と参照グラフ

freeze_schemaはfactory入口で1設定につき65536作業単位を上限とする。入力の走査開始から凍結まで同じカウンタを使い、各操作の前に1単位を予約する。65536は許容し、次の予約は直ちに拒否する。エラー時に別の検査方式でやり直さない。

| 対象 | 課金単位 |
|---|---|
| 入力走査・型・制約・凍結 | コンテナまたは値への訪問ごと、キー・配列要素の読取りごと、個々の制約検査ごとに各1。共有入力は出現ごと。文字列・名前・patternの走査は各走査のコードポイントごとに1。UTF-8出力は生成バイトごとに1 |
| 辞書・集合・列挙 | 登録・照合ごとに1。重複確認は型付きキー集合で行い、全組合せ比較を避ける。整数はbit_lengthで先に範囲を確認する |
| グラフ・停止可能性 | 頂点・辺の登録、訪問、キュー投入・取出し、依存先への伝播、最長距離の更新を各1。各段階の再訪も計上する |

文字数・深さ・ノード数を走査中に制限し、検査前の無制限なdeepcopy・直列化・参照展開を避ける。作業単位は論理操作の上限であり、壁時計時間の保証はしない。超過・不正参照・不正循環はFacadeConfigErrorの固定文言で拒否。SDK生成・送信・セッション・履歴・イベントは各0。生成データ側の65536評価とは別枠。

1. ルートと各定義を頂点とし、各$ref出現を参照元から対象への有向辺として一度だけ登録。参照元の根から当該$refまでにpropertiesまたはitemsを通れば降下辺、anyOfだけを通る場合を含むその他は非降下辺とする。全参照先の存在と根からの到達を確認する。
2. 非降下辺だけのグラフをトポロジカル処理し、未処理頂点が残れば拒否する。これにより各循環に少なくとも1回のデータ降下を要求する。全辺の強連結成分を反復式Kosaraju法で求め、成分間の重複辺を集約してDAGへ凝縮する。根の距離0からトポロジカル順に、成分間の1辺につき1、到着成分内の頂点数から1を引いた値を加算して最大距離を更新する。8超は拒否。成分内の全単純経路の列挙は行わない。この保守的な数え方では複雑な相互再帰を早めに拒否し得る。自己再帰の展開回数は生成データ側の深さ・評価上限で制限する。
3. スキーマノードの依存関係を逆向きに登録し、有限に完了できる葉からキューで伝播する。objectは全必須子、arrayは最小件数0またはitemsの成立、anyOfは1枝以上、$refは参照先の成立を要求する。各ノードの成立は1回だけ。根または使用定義が未成立なら拒否する。これは再帰の停止可能性の検査であり、任意の制約集合の充足性証明まで行わない。

### VM必要形状との照合

| 要件 | FWの表現 | アプリ側に残る条件 |
|---|---|---|
| 閉じた14キーと入れ子 | object・required・additionalProperties=false | 共通版・生成固有条件の再検査 |
| 人物のportrait省略 | interactiveの真偽を単一enumで分け、キー有無の異なるanyOf | 唯一の対話人物、素材一致 |
| 開示木 | 初期葉を根のみ許可し、all/anyの配列と葉を段別$defs/$refで構成 | 深さ4、総数32、循環・到達性 |
| 文字列、ID、数値、配列 | length、限定pattern、enum、integer範囲、items件数 | 非空白、制御文字、複雑なID・000除外、重複、参照整合 |
| 真相・証拠 | 閉じた形状と型を確認 | 論理・公平性・漏洩・採用条件 |

必要な構造は表現可能。実際の14キー定義のサイズ、API受理、トークン量はVM移行時に別途確認する。FWにVM固有データや検証を組み込まない。

## D. 本文・セッション・イベント（AC-02-04、R-04・R-07、T4・T7・T8）

### 受信経路

TextChatSession.ask_resultで構造化設定の有無を分岐。通常のfacade.py 613–681、688–838、1592–1609行とllm/openai_engine.py 77–135行は維持する。構造化では専用の_ask_structuredからOpenAIEngine._open_structured_streamを呼び、framework/_structured_text.pyの収集器でdelta.contentを受信順に連結する。_stream_observedのタグ抽出、_character_streamの途中イベント、_text_chat_response_to_textのstripを通さない。本文は空白・改行・角括弧・引用符・エスケープ・日本語を含めそのまま返す。検証用の解析結果は返値や履歴へ再直列化しない。

内部raw経路（facade.py 1026行以降、_text_generation_result.py 217行以降）は設定・履歴・公開ガードが異なるため流用しない。_text_usage.py 13–19行の使用量正規化とTextChatResultは共用。専用経路の状態はセッションごとに保持し、既存の公開raw拒否を維持する。

### 所有権と確定境界

facade.py 166–200、487–607、841–1017行の既存ロックとライフサイクルに接続する。要求の所有者はセッション世代と一意のturn_idを持つ。短い排他区間で所有権・閉鎖状態・確定を変更する。SDK待機、解析、close処理、コールバックはロック外。送信権限は以下の一度限りの確定境界で決める。

| 状態・操作 | 遷移と履歴 |
|---|---|
| 初回・継続 | idleから所有者を1件登録。system＋確定済みペアをコピーしuserを仮追加。設定・出力上限を毎回再使用 |
| 送信権限確定 | 所有者・世代・未失効・未閉鎖をロック内で照合し、準備中から送信確定へ一度だけ遷移。失効済みなら送信0 |
| 同一セッションで処理中の再入 | 新要求はrejected / error / invalid_request。送信0、既存所有者と履歴を保全。別セッションは独立 |
| 受信終了 | ストリーム解放とEの全判定後、同じ所有者・世代・未取消・未閉鎖をロック内で再確認。成功時だけuserと原文assistantを一括追加し結果を1回確定 |
| 失敗 | 仮データを破棄し確定済みペアを保つ。明示的な次要求では失敗分を重複送信しない |
| interrupt_result | 有効turn_idまたは指定なしで未確定の所有者を失効。ACCEPTEDは受付のみ。対象違い・確定済みはNO_ACTIVE_TURN、閉鎖後はALREADY_CLOSED。interrupt()は従来どおり受付True |
| reset | 世代を進め、未確定要求を取消し履歴をsystemだけに戻す。設定は保持。旧workerの遅延結果は破棄。旧ストリームの解放完了までは新要求を拒否 |
| close / dispose | 閉鎖を確定して未確定要求を失効、履歴を破棄。再度のcloseは冪等。閉鎖後の送信0 |
| 確定後の競合 | 既に確定した成功を取消に変更しない。reset・closeは以後の履歴と通知を制御し、旧要求の遅延確定を禁止 |

確定前のinterrupt・reset・closeは先に受理した失効理由を固定する。所有者の解放は同一要求だけが実施する。通常Lunaに要約経路は見当たらず、構造化でも要約・追加生成・自動再送は設けない。コンテキスト超過は失敗として扱う。

### DESIGN-FINDING-02　送信・結果・終端の競合

送信権限の確定点は、引数準備と開始通知の後、SDK createの直前に行う上記の状態遷移。確定したworkerだけがロック解放後にcreateを必ず1回呼ぶ。確定後は失効を理由にこの呼出しを省略せず、別workerの再送も認めない。取消・reset・closeはこの境界の前後で次のように扱う。回数はSDKメソッドの呼出し数であり、HTTP到達を保証しない。

| 先に確定した操作 | create | 結果・履歴・通知 |
|---|---:|---|
| 送信権限より前にinterrupt・reset・close | 0 | Eの失効結果、追加0、取消終端1件 |
| 送信権限の確定後、create直前・実行中・受信中・検証後の結果確定前に失効 | 1 | 取得済みストリームは所有workerが一度だけ解放。失効後の本文・usageを破棄。追加0、取消終端1件 |
| 結果確定が先 | 1 | 成功ならペア1組、失敗なら追加0。確定結果は不変。以降のinterruptは対象なし。reset・closeは各自の履歴処理のみ |

要求ごとに単一の終端記録を設ける。失効側とworkerは同じロックで未確定から終端への遷移を競い、勝者だけが結果・履歴差分・通知列を同時に確定する。失効時は観測済みusageのスナップショットを固定。後着処理は確定済み結果を参照するだけで追記・再通知しない。失効とworkerの資源解放は別管理し、旧workerのfinallyで新所有者を消さない。

通知列はturn_id単位で一度だけキューに登録し、単一の配送担当が各項目を取り出してからロック外で通知する。再入時は後続通知を追加するだけで二重配送しない。確定済み終端は世代更新による破棄対象から除外し、reset・closed通知より前に順序を確保する。未確定の旧開始通知は抑止し、終端確定後の新しい旧要求通知は生成しない。コールバック失敗時も再送しない。

### FINDING-03 公開イベント

通常はfacade.py 413–452・708–835行の開始、RESPONSE_DELTA、RESPONSE_COMPLETED、TURN_COMPLETED、legacy response_started/chunk/completed、interrupt_requested・errorを維持する。通常のイベントは生成の進行を表し、構造化の検証済みデータとしては使用しない。

構造化は開始をTURN_STARTED、RESPONSE_STARTED（text=""、is_final=False）とlegacy response_started（空のdata）で通知。delta・response_chunkは一切配信しない。成功の確定後にのみRESPONSE_COMPLETED（text=""、is_final=True）、legacy response_completed、TURN_COMPLETEDの順で通知。完了は検証済み結果の存在を示し、本文の取得先はask_resultだけ。失敗はTURN_FAILEDとlegacy error、取消はTURN_INTERRUPTED。明示interruptの受付は既存のINTERRUPT_REQUESTEDとlegacy interrupt_requestedを使う。reset・closeは取消通知を先に確定し、既存reset・closed通知を続ける。入力拒否や再入拒否には新規ターン通知なし。状態は開始時responding、確定成功時idle、失敗時error、取消時interrupted、resetでidle、closeでclosed。

通知順はセッションロック内で確定して既存の通知機構に渡す。構造化専用の通知レコードは世代・turn_id・確定種別だけを保持し、開始時のcontext.input_textは空文字とする。既存のlegacy変換に入力を渡さず、安全なイベントを直接組み立てる。framework/realtime_event_payloads.py 35–38・182行以降は空文字を許容する。未確定の開始通知はコールバック前に世代と所有者を照合し、reset・close後の旧通知を抑止。確定済み終端は上記の配送順を守る。通知中の再入で二重確定しない。通知例外は既存の隔離方針で扱い、確定した結果を覆さない。診断・イベント・例外には本文、入力、スキーマ、認証情報、SDKオブジェクトを含めず、固定分類・turn_id・安全な数値に限定する。

## E. 成否と異常処理（AC-02-05、R-05・R-08、T5〜T8）

### メソッドと判定順

構造化の生成入口はask_result(message)のみ。askは呼び出し時にFacadeProviderError、ask_streamは既存generatorの最初のnext時に同じ例外。いずれもSDK呼出し・イベント・履歴変更0。通常経路への暗黙変更なし。ask_resultは閉鎖、非str・空白のみ・不正Unicode・UTF-8 131072バイト超の入力、競合を送信前に型付き結果で拒否する。

### DESIGN-FINDING-03　ChoiceDeltaのOptionalフィールド

正式依存版の型を読み取り確認した。../.venv-v610/Lib/site-packages/openai-2.31.0.dist-infoとopenai/types/chat/chat_completion_chunk.py 21–83・96–100行。型定義のSHA-256は AEAF1D96302A9778C8442D7441CF61D2406E2A16FF26EEC35C1C3A096337A270。SDK生成・実行は行っていない。

非空choicesは1件、indexは組込みintの0、deltaはChoiceDelta相当のレコード必須。delta自体の欠落・None・異型はプロトコル異常。各Optional属性の省略はSDK既定のNoneと同じ。値は真偽変換で判定せず、型を先に照合する。

| 属性（2.31.0） | None・省略 | 空値 | 非空・正常型 | 異型・不正値 |
|---|---|---|---|---|
| content: Optional[str] | 追加なし | ""は追加なし | strをそのまま連結。空白だけでも保持 | bytes・数値・bool・list等は異常 |
| refusal: Optional[str] | 拒否なし | ""は拒否なし | 非空strは空白だけでも拒否。1断片で確定し本文併存でも成功不可 | 非strは異常 |
| role: Optional[Literal] | 役割更新なし | ""は異常 | assistantのみ許容。role単独は本文なし | developer・system・user・tool、未知値、非strは異常 |
| tool_calls: Optional[List[ChoiceDeltaToolCall]] | 呼出しなし | []は呼出しなし | 非空リストは呼出しの証拠として拒否 | 非list・異型要素は異常 |
| function_call: Optional[ChoiceDeltaFunctionCall] | 呼出しなし | name・argumentsが両方Noneまたは空文字の正規オブジェクトも呼出しとして拒否 | 正規オブジェクトは内容にかかわらず拒否 | 生dict・文字列・異型は異常 |

tool_callsの要素とfunction_callは対応するSDK型を確認する。Fakeは同じ型のテストダブルを用いる。呼出しの内容を実行・解析・記録しない。異型とtool/functionはEのfailed / unknown / provider_request_failed、正常な拒否断片はrejected / refused。deltaの全属性がNoneの空deltaは許容する。finish_reason=Noneは途中、単一stopが必要。stopのチャンクに含まれるcontentも先に取り込む。複数終端・終端後の追加choiceは失敗。終了判定は正常な枯渇まで保留する。

FINDING-02。stream_options.include_usage=Trueを構造化時だけ送る。choices=[]は添字アクセス前に分岐し、終端後のusage専用末尾チャンク1件として扱う。これ自体からstopを推定しない。usageのみで終了した場合は終端欠落として失敗し、観測済みの使用量は保持。空choicesかつusageなし、途中のusage専用通知、重複・後続チャンクは異常。終端より前の使用量専用通知は以降のchoiceがあれば異常、直後に枯渇した場合は終端欠落とする。通常choiceに付属するusageも受け取る。prompt_tokens、completion_tokens、total_tokensを独立に非負の組込みintとして取り込み、最後の有効値を各欄に採用。欠測・不正値は補完せず、全欠測はNone。予約や請求額の推定は行わない。

取得したストリームは正常・異常・取消の全経路で所有workerがfinallyで一度だけcloseする。途中の通信異常やclose失敗も確定前に判定する。取消時は次の協調点で停止し、遅延データ・使用量を採用しない。即時の通信停止は保証しない。ストリーム取得前の失敗にはclose対象なし。

成功の必要十分条件は、要求が現在も有効、正常な枯渇と解放、矛盾のない単一stop、拒否・フィルター・toolなし、非空で完全な単一JSON、Cのローカル検証全合格。JSONは標準json.loadsで重複キーをobject_pairs_hookで拒否、parse_constantで非有限数を拒否、parse_floatで小数・指数表記を拒否。整数は長さと範囲を検査。BOM、余分な値、制御文字の不正記法、未対サロゲート、非object、未対応の型を拒否。JSONで許される外側の空白は保存する。型はboolとintを厳密に区別する。ローカル検証はCの全語彙を対象とし、業務上の正当性はアプリで判定する。

### 真理値表

framework/text_chat_result.py 12–59・82–189行の既存型・コードを使用。フィールド追加なし。下表の「なし」はNone。全行retryable=False。Uは当該要求で確定前に観測した有効usage、欠測ならNone。Sは成功通知とペア確定、Fは失敗通知・履歴追加なし、Iは中断通知・履歴追加なし、Nは新規ターン通知・履歴追加なし。表中の原文は連結したままのstr。

| 条件 | outcome | finish_reason | text | public_error_code | usage | 通知・履歴 |
|---|---|---|---|---|---|---|
| stop＋正常JSON・形状一致 | completed | stop | 原文 | なし | U | S |
| stop＋不正JSON、重複キー、BOM、非有限、余分な値 | failed | stop | なし | provider_request_failed | U | F |
| stop＋形状違反 | failed | stop | なし | provider_request_failed | U | F |
| stop＋空・空白のみ | failed | stop | なし | empty_response | U | F |
| length（本文有無を問わず） | failed | length | なし | provider_request_failed | U | F |
| content_filter | blocked | content_filter | なし | なし | U | F |
| 拒否のみ、本文併存、拒否断片 | rejected | refused | なし | なし | U | F |
| 終端欠落・未知・矛盾・複数終端 | failed | unknown | なし | provider_request_failed | U | F |
| tool・function呼出し | failed | unknown | なし | provider_request_failed | U | F |
| 複数choices、誤index、異型、異常な空choices | failed | unknown | なし | provider_request_failed | U | F |
| roleのみ・空deltaの後に正常本文とstop | completed | stop | 原文 | なし | U | S |
| roleのみ・空deltaとstop | failed | stop | なし | empty_response | U | F |
| stop後のusage専用末尾、本文合格 | completed | stop | 原文 | なし | U | S |
| usageのみで終端なし | failed | unknown | なし | provider_request_failed | U | F |
| 通信・取得・途中切断・解放例外 | failed | error | なし | provider_request_failed | U | F |
| タイムアウト・認証・レート制限 | failed | error | なし | timeout / authentication_required / rate_limited（該当1個） | U | F |
| 本文・処理量保護上限超過 | failed | error | なし | provider_request_failed | U | F |
| interrupt受付後の未確定処理 | interrupted | interrupted | なし | request_cancelled | U | I |
| resetによる失効 | cancelled | interrupted | なし | request_cancelled | U | I、履歴初期化 |
| closeによる失効 | cancelled | interrupted | なし | session_closed | U | I、履歴破棄 |
| 閉鎖後の新規要求 | failed | error | なし | session_closed | なし | N |
| 不正入力・競合 | rejected | error | なし | invalid_request | なし | N |

複合異常の優先順は失効、実行例外・保護上限、拒否、フィルター、プロトコル異常、length、終端欠落、空、構文、形状。異なる終端が混在した場合は矛盾として扱う。拒否やフィルターの証拠は正常stopより優先する。安全な固定メッセージのみを使用し、例外本文や部分応答を返さない。通常会話の分類は変更しない。

## F. 変更範囲・検証・配布（AC-02-06、R-09・R-10）

### 03の変更許可候補

以下は別途承認を要する上限。既存ファイルは記載の責務に限定する。追加の変更が必要なら着手前に停止し、理由と範囲を再承認に回す。

| パス | 区分・責務 | 影響・対応 |
|---|---|---|
| framework/facade.py | 既存。factory、_ask_structured、所有権、通知、reset・interrupt・close分岐 | opt-in限定、R-01・04〜09 |
| framework/text_generation_settings.py | 既存。内部設定の凍結、入力検査 | 省略時の挙動維持、R-01・03 |
| llm/factory.py | 既存。明示経路と事前拒否 | 通常providerの既存分岐維持、R-02・06 |
| llm/openai_engine.py | 既存。_open_structured_stream、専用SDK設定、確定済み履歴の受渡し | Luna指定時のみ、R-02・04・06・07 |
| framework/_structured_schema.py | 新規。freeze_schema、validate_instance | 閉じた語彙と防御的コピー、R-03・05 |
| framework/_structured_text.py | 新規。収集、終端・usage、ローカル判定、結果変換 | 通常結果を独立維持、R-04・05・08・10 |
| framework/version.py | 既存。3定数のみ | 版管理A案、R-09 |
| framework/session_compatibility.py | 既存。TEXT_CHATのみ旧版を許容 | 4.0・4.1復元、R-09 |
| docs/public_facade.md | 既存。公開API例・制限・版契約 | R-01・08・09 |
| docs/app_integration_contract.md | 既存。導入、結果、イベント、再送・秘密保護 | R-04〜10 |
| tests/test_structured_output.py | 新規。T1〜T8を既存Fake注入点で実施 | R-01〜10 |
| tests/test_session_compatibility_control_a.py | 既存。71、153、271–300、324行の現行版・復元・拒否ケース | R-09 |
| tests/test_session_compatibility_control_b.py | 既存。105、313行の現行版期待 | R-09 |
| tests/test_text_chat_compatibility_control_a.py | 既存。85行のinfo版期待のみ | R-09 |
| tests/test_text_chat_compatibility_control_b.py | 既存。346行のinfo版期待のみ | R-09 |
| tests/test_text_chat_compatibility_control_c.py | 既存。291行のinfo版期待のみ | R-09 |
| tests/test_raw_text_generation.py | 既存。732行の版期待のみ。raw拒否を維持 | R-09 |
| tests/test_raw_text_history.py | 既存。616行の版期待のみ | R-09 |
| tests/test_text_chat_result_integration.py | 既存。623行の版期待のみ | R-09 |
| scripts/smoke_public_facade.py | 既存。207・228行のinfo版期待と任意引数の公開確認 | オフラインのみ、R-09 |

通常の結果型、公開名一覧、他provider、既存raw処理、既存依存、過去の配布検査、VMの変更は対象外。旧版テストの期待値更新は現行版の識別箇所に限定し、保存済み旧版の検証は維持。旧版専用検証は対応する固定成果物に対して用いる。

### 03試験マトリクス

FINDING-01。正式依存openai 2.31.0を必須とする。既存venv 2.32.0は保持し、03で許可された隔離venvに固定依存を用意し、Python・SDK実行元、版、pip checkを記録。未照合はPASS不可。SDKの型・シリアライズは固定版を使うオフラインFakeで照合する。tests/test_openai_generation_settings.py 22–85行のFakeClientと設定注入、tests/test_text_chat_result_integration.pyの既存イベント検証を再利用。固定版のクライアントにFake transportを渡す場合も外部通信を遮断し、認証はダミー。実API0。総件数は事前固定しない。

表のKはBの7引数の全値一致とmax_retries=0、Lは従来の引数・SDK設定を指す。S/F/I/NとUはEの定義に従う。件数は各入力のcreate回数。Fakeの予約・使用量は実費に加算しない。

| ID | 条件・入力 | SDK期待 | 結果・イベント・履歴・usage | 互換性・要件・受入 |
|---|---|---|---|---|
| T1 | 省略・None、明示Luna、Bの不正指定、raw、ask・ask_stream、無効message | 通常L 1、構造化K 1、拒否0 | 旧結果維持、正常S、拒否N・None。generator初回nextで拒否 | R-01・06・08・09 / AC-03-01・06 |
| T2 | 既定1000、1、8192、128000、128001、SDK例外、strict改変要求 | K 1、無効0、再送0 | 正常S、例外F、無効N。usage欠測None | R-02・06 / AC-03-01・02 |
| T3 | DESIGN-FINDING-01。境界内外、共有入力、外部参照、閉じた任意キー、再帰葉、非降下循環・停止不能循環、共有先の多いDAG、相互再帰、距離8/9、作業量65536/65537 | 有効K 1、無効0 | 既定の上限と検査単位を境界値で確認。超過はFacadeConfigError、SDK生成・送信・履歴・通知0。単純経路の列挙なし | R-03 / AC-03-01・05 |
| T4 | 01 C1通常文、C2〜C4の単一・分割、長い角括弧、改行・引用符・エスケープ | LまたはK 1 | 通常タグ処理維持。構造化はS、本文と履歴が連結文字列に完全一致、途中配信なし | R-04・09 / AC-03-03・06 |
| T5 | 01 C5とEの全異常行、重複キー・非有限・形状不一致・途中拒否・切断・解放失敗。DESIGN-FINDING-03の非空refusal、本文併存、非空tool_calls、空の正規function_call、異型値と不正role | K 1、再送0 | Eの拒否または異常結果とF、部分本文なし、U保持、解放1回 | R-05・08 / AC-03-04 |
| T6 | FINDING-02・DESIGN-FINDING-03。各Optionalの省略・None、content/refusalの空文字、tool_calls=[]、assistantのみ、空delta、stopと本文同居、usageのみ末尾、欠測・異型・重複・終端欠落 | K 1、include_usage=True | EのS/F、空値を誤拒否しない。Uの欄別照合、空choicesの添字アクセス0。通常に追加指定なし | R-02・05 / AC-03-02・04 |
| T7 | FINDING-03・DESIGN-FINDING-02。Eventで権限確定前、確定後create直前、受信中、検証後、結果確定後を停止し、interrupt・reset・closeを各々競合させる。wrong turn、再入、遅延結果、通知中の再入も確認 | 権限確定前の失効0、確定後1、競合0、解放後の次要求K 1 | I/Nまたは先に確定したS/F。失効時の追加0、成功ペア1組、終端列1回、解放最大1回。取消とreset・closedの順序、旧履歴復活なし、U固定 | R-04・05・07 / AC-03-04・05 |
| T8 | 入力dict・SDK側の書換え、別セッション並行、成功・失敗・継続・reset、通知例外、秘密の合成目印 | 各有効要求K 1、内部要約0 | 確定ペアのみ、設定維持、失敗分の重複なし。ログ・公開イベントへの漏出0 | R-03・07・10 / AC-03-05 |
| T9 | 既存通常会話、他provider、raw拒否、4.0・4.1復元、4.2生成、127名・順序・wildcard、Facade smoke | 既存FakeのL、拒否0、静的照合0 | 既存判定・履歴・通知維持。公開引数・版期待を確認 | R-01・09・10 / AC-03-06 |

03は関連unittestとscripts/smoke_public_facade.pyをライブ引数なしで実施。既存test_openai_generation_settings、test_text_chat_result_integration、test_raw_text_generation、test_raw_text_history、test_session_compatibility_control_a/b、test_text_chat_compatibility_control_a/b/c、test_root_public_api_cleanup_control_a/bを再利用。実行結果と除外理由を区別する。専用監視ランナーは設けない。

### 04の内部ゲート案

1. Windowsで標準のpython -m unittest discover -s testsをオフライン実行。旧試験の欠落・失敗・新規SKIPを確認し、追加試験を分ける。POSIXはファイル・並行処理・依存のOS差に関係する試験を選択。FW-611のWindows1365、POSIX35、VM14は既存証跡として扱い、変更のない音声・Motion・Realtime専門検証は影響分析で再利用。通常回帰に含まれる既存試験は維持。
2. 実APIは別承認後にAの小スキーマを1回だけ使用。Luna、SDK 2.31.0、出力256、入力見積り上限4096（system・schema込み）、retry 0。VM調査時の参考単価で入力100万あたり$0.125、出力$0.50と保守的に仮置きし、管理見積り$0.000640、提案予算$0.01。実支出の保証ではない。開始前に単価・権限・残額を再確認し、見積り超過、拒否、異常、欠測で追加送信しない。モデル・上限・終端・使用量・原文一致・形状・請求確認状況を記録。本文は共有ログに載せない。未実施はNOT_RUN。
3. 04で承認された固定コミット・tree・入力ハッシュを基に、v611専用資材を参照してv620専用の構築・検査・版スモークを別承認で用意。全入力と除外条件、依存、manifest、CRC、SHA-256、展開後の実バイト・オフラインsmokeを照合。候補ai-character-framework_v6.2.0-candidate.zipを固定し、独立レビューと公開承認を待つ。
4. 公開承認後のみv6.2.0タグ、ai-character-framework_v6.2.0.zip、同名.sha256を公開。候補と同一バイトを使用し、正式名に対応するsidecarと再取得した公開物、タグ・コミットの一致を確認して受入同期。VM移行は別承認。VMのP2は7/32回、残25、予約$0.092664、残額$0.507336、採用0を維持する。

## R1修正記録・設計再評価・保全

原本 FW-620-02-design-spec.md SHA-256 955bcc52b370436fc971a264b97cf19b529da87c8fc03a9085057520a07397a8。原本を保持し、C・T3、D・T7、E・T5/T6の3指摘と本記録を更新した。A・B、版方針、変更許可範囲、配布計画は維持。

| ID | 判定 | 根拠 |
|---|---|---|
| AC-02-01 | PASS | Aの引数・エラー・公開名・版・旧プロファイル互換 |
| AC-02-02 | PASS | Bの明示経路・正確な引数・再試行禁止 |
| AC-02-03 | PASS | C・T3の処理量、参照グラフ、送信前拒否 |
| AC-02-04 | PASS | D・T7の送信権限、履歴・終端の一回確定 |
| AC-02-05 | PASS | E・T5/T6のOptional、終端・usage、形状検査 |
| AC-02-06 | PASS | Fの許可範囲・固定版・配布方針維持、T3・T5・T6・T7更新 |

判定は設計の充足度に限る。設計判断の保留なし。固定版の動作、サービス側のスキーマ受理・実費、VMの実データ適合は後続の検証事項。未実施の動作試験を合格扱いしない。

初回設計の実施記録。git rev-parse、git remote get-url origin、git ls-remote origin、git status --short -uall、git diff --stat、git diff --cached --statで基点と差分を照合。Get-FileHash、Get-Content、rgで資料とソースを読取。venv/Scripts/python.exe -I -Bでimportlib.metadataのopenai版のみ確認。作業前後のHEAD・origin/main・ローカルタグ一致、Index・追跡・未追跡差分各0。リモートは初回設計の開始時確認。R1はgit status -sb -uall、git rev-parse HEAD origin/main、git diff --stat、git diff --cached --statでローカル保全を確認し、Get-FileHashと型定義の読取りを実施。設計書のみリポジトリ外に作成。製品・試験・依存・版・管理文書・venv・vendor・VM変更、実SDK生成、実API、回帰、stage、commit、push、タグ・公開操作は各0件。

DESIGNED / REVIEW_PENDING。独立レビュー待ち。
