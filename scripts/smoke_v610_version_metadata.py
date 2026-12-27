import sys,inspect,hashlib,json,dataclasses,typing
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tomllib
from framework import version
from framework.session_compatibility import build_session_compatibility_profile, SessionCompatibilityProfile
if not __debug__:
    raise SystemExit("Version checks require assertions")
assert version.FRAMEWORK_SOURCE_VERSION=='6.1.0' and version.LATEST_PUBLISHED_RELEASE=='6.0.0'
assert (version.VOICE_INPUT_API_VERSION,version.VOICE_OUTPUT_BOUNDARY_VERSION,version.REALTIME_API_VERSION,version.MOTION_API_VERSION,version.CAPABILITIES_SCHEMA_VERSION,version.REALTIME_CAPABILITIES_SCHEMA_VERSION)==('5.2.0','v5.lazy_provider_adapter','5.2.0','5.5.0','v5.1.capabilities','v6.realtime_capabilities')
assert tomllib.loads(Path('pyproject.toml').read_text('utf8'))['tool']['setuptools']['dynamic']['version']=={'attr':'framework.version.FRAMEWORK_SOURCE_VERSION'}
profile=build_session_compatibility_profile('text_chat')
assert profile.contract_version=='4.1'
for kind, expected in {'voice_input':'5.2.0','voice_output':'v5.lazy_provider_adapter',
                       'motion':'5.5.0','realtime':'5.2.0'}.items():
    assert build_session_compatibility_profile(kind).contract_version == expected
for value in ['4.0','4.1']:
    original=dict(profile.as_dict(),contract_version=value)
    assert SessionCompatibilityProfile(**json.loads(json.dumps(original))).as_dict()==original
try:
    SessionCompatibilityProfile(**dict(profile.as_dict(), contract_version='4.2'))
except ValueError:
    pass
else:
    raise AssertionError("Unknown contract accepted")
import framework as fw
from framework import public_api as api,facade
from framework.version import TEXT_CHAT_API_VERSION
from framework.text_chat_result import TextChatResult as R,TextChatUsage as U,TextChatFinishReason as F
from framework.text_generation_settings import TextGenerationSettings as Settings
from llm import factory
from registry import llm
from unittest.mock import patch
from types import SimpleNamespace
def digest(names):return hashlib.sha256(''.join(n+'\n' for n in names).encode()).hexdigest()
lazy=api.PROVIDER_COMPAT_LAZY_EXPORT_MODULES
assert not set(lazy)&vars(fw).keys()
assert fw.__version__=='6.1.0' and TEXT_CHAT_API_VERSION=='4.1' and fw.TextChatSessionInfo.__dataclass_fields__['api_version'].default=='4.1'
assert len(set(fw.__all__))==len(fw.__all__)==127 and len(lazy)==15 and len(api.V6_PROVIDER_NEUTRAL_ROOT_EXPORTS)==112
assert set(lazy).isdisjoint(api.V6_PROVIDER_NEUTRAL_ROOT_EXPORTS)
m=json.loads(Path('docs/v600_root_public_api_manifest.json').read_text('utf8'))
assert list(api.V6_ROOT_PUBLIC_EXPORTS)==m['root_public_exports'] and fw.__all__==list(api.PUBLIC_API_NAMES)
canonical=digest(api.V6_ROOT_PUBLIC_EXPORTS)
wildcard=digest(fw.__all__)
assert canonical==m['root_public_sha256']=='4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0'
assert wildcard=='493469bad44a9aadf5a8c1698af53abb727d1975ae1a4e5272de4f8600ad037f'
assert all(getattr(fw,n) is getattr(fw,n) for n in fw.__all__)
assert fw.TextChatResult is R and not hasattr(fw,'TextChatUsage') and not hasattr(fw,'TextChatFinishReason')
assert len(dataclasses.fields(fw.TextChatSessionInfo))==18
params=list(inspect.signature(fw.create_text_chat_session).parameters.values())
assert [p.name for p in params]=='preset character_name provider model project_root max_output_tokens response_mode'.split()
assert all(p.kind==(p.POSITIONAL_OR_KEYWORD if i<4 else p.KEYWORD_ONLY) and p.default==('character' if i==6 else None) for i,p in enumerate(params))
r=R('completed','ok',None,None,False,{})
assert list(dataclasses.asdict(r))=='outcome text public_error_code safe_message retryable public_metadata finish_reason usage'.split() and r.finish_reason=='unknown' and r.usage is None
assert all(f.kw_only for f in dataclasses.fields(r)[6:])
assert typing.get_args(F)==tuple('stop length refused content_filter interrupted error unknown'.split())
assert U(0,True,-1)==U(0,None,None)
assert Settings().max_output_tokens==1000 and not Settings().max_output_tokens_explicit and Settings(max_output_tokens=1000).max_output_tokens_explicit
cfg=SimpleNamespace(app_preset='text_chat',character_name='demo',input_language_code='ja',output_language_code='en')
def rejected(error,**kw):
 try:fw.create_text_chat_session(**kw)
 except error:return
 raise AssertionError
with patch.object(facade,'_load_facade_config',return_value=cfg),patch.object(facade,'_build_system_instruction',return_value='test'),patch.object(factory,'_load_engine_class',side_effect=AssertionError) as load,patch.object(factory,'create_llm',side_effect=AssertionError) as create:
 for p,m,limit in [('openai','gpt-6-luna',128000),('google','gemini-3.1-flash-lite',65536),('google','gemini-3.1-flash-lite-preview',65536),('xai','grok-4.3',128000)]:
    if not m.endswith('preview'):assert facade._resolve_provider_model(p,None)==(p,m)
    factory.validate_generation_settings(p,m,settings=Settings(max_output_tokens=limit))
    rejected(facade.FacadeProviderError,provider=p,model=m,max_output_tokens=limit+1)
    rejected(facade.FacadeProviderError,provider=p,model=m,response_mode='raw')
 rejected(facade.FacadeProviderError,response_mode='raw')
 rejected(facade.FacadeProviderError,max_output_tokens=65537)
 rejected(facade.FacadeProviderError,provider='openai',model='gpt-4o-mini',max_output_tokens=1000)
 rejected(facade.FacadeConfigError,max_output_tokens=True)
 assert not load.called and not create.called
assert not set(['openai','google.genai','xai_sdk','dotenv','config.secrets','core.runtime','core.session','core.pipeline','stt.stt_engine','tts.voice_engine','live2d.vts_client'])&sys.modules.keys()
print(json.dumps(dict(canonical=canonical,wildcard=wildcard,root=127,neutral=112,lazy=15,raw='rejected',engine_calls=0,signature=str(inspect.signature(fw.create_text_chat_session)),fields=list(dataclasses.asdict(r)),reasons=typing.get_args(F),route=llm.LLM_ROUTES['chat'],catalog=llm.LLM_CATALOG,version=[fw.__version__,TEXT_CHAT_API_VERSION],sdk_loaded=False)))
