"""Version and contract checks for a verified, isolated v6.2.0 extraction."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import sys
import tomllib

VERSIONS = {
    "FRAMEWORK_SOURCE_VERSION":"6.2.0", "LATEST_PUBLISHED_RELEASE":"6.1.1",
    "TEXT_CHAT_API_VERSION":"4.2", "VOICE_OUTPUT_BOUNDARY_VERSION":"v5.lazy_provider_adapter",
    "VOICE_INPUT_API_VERSION":"5.2.0", "REALTIME_API_VERSION":"5.2.0", "MOTION_API_VERSION":"5.5.0",
    "CAPABILITIES_SCHEMA_VERSION":"v5.1.capabilities",
    "REALTIME_CAPABILITIES_SCHEMA_VERSION":"v6.realtime_capabilities",
}
MANIFEST = "docs/v600_root_public_api_manifest.json"

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def check_metadata(data):
    tree=ast.parse(data["framework/version.py"])
    values={}
    for node in tree.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            key=node.targets[0].id
            if key in VERSIONS:
                require(key not in values, "duplicate version")
                values[key]=ast.literal_eval(node.value)
    require(values==VERSIONS,"version mismatch")
    dynamic=tomllib.loads(data["pyproject.toml"].decode())["tool"]["setuptools"]["dynamic"]["version"]
    require(dynamic=={"attr":"framework.version.FRAMEWORK_SOURCE_VERSION"},"dynamic version")
    manifest=json.loads(data[MANIFEST])
    names=manifest["root_public_exports"]
    require(len(names)==len(set(names))==127,"root exports")
    return names

def digest(names):
    return hashlib.sha256("".join(n+"\n" for n in names).encode()).hexdigest()

def main():
    import inspect
    import os
    from unittest.mock import MagicMock, Mock, patch
    from types import SimpleNamespace
    if not __debug__:
        raise RuntimeError("assertions required")
    def block(event,args):
        if event.startswith(("socket.","http.client.","urllib.","subprocess.","os.system","os.spawn","os.exec")):
            raise PermissionError("offline smoke")
    sys.addaudithook(block)
    root=Path(__file__).resolve().parents[1]
    os.environ["PYTHON_DOTENV_DISABLED"]="1"
    sys.path.insert(0,str(root))
    names=check_metadata({name:(root/name).read_bytes() for name in ("framework/version.py","pyproject.toml",MANIFEST)})
    import framework as fw
    from framework import version,public_api,facade
    from llm import factory
    from framework import _structured_schema, _structured_text
    for module in (fw, version, public_api, facade, _structured_schema, _structured_text, factory):
        require(Path(module.__file__).resolve().is_relative_to(root), "FW origin")
    option = inspect.signature(fw.create_text_chat_session).parameters["structured_output"]
    require(option.kind is inspect.Parameter.KEYWORD_ONLY and option.default is None, "structured option")
    require(fw.__version__=="6.2.0" and all(getattr(version,k)==v for k,v in VERSIONS.items()), "source version")
    require(list(public_api.V6_ROOT_PUBLIC_EXPORTS)==names and list(public_api.PUBLIC_API_NAMES)==fw.__all__, "export order")
    require(digest(names)=="4b0c5a17621879fac7bb9f82c85f1bb722ce36a46e534be1179b6ae3e985dbf0","manifest digest")
    require(digest(fw.__all__)=="493469bad44a9aadf5a8c1698af53abb727d1975ae1a4e5272de4f8600ad037f","wildcard digest")
    cfg=SimpleNamespace(app_preset="text_chat",character_name="demo",input_language_code="ja",output_language_code="en")
    with patch.object(facade,"_load_facade_config",return_value=cfg),patch.object(facade,"_build_system_instruction",return_value="test"),patch.object(factory,"_load_engine_class",side_effect=AssertionError) as load,patch.object(factory,"create_llm",side_effect=AssertionError) as create:
        for provider in (None,"openai","google","xai"):
            try:
                fw.create_text_chat_session(provider=provider,response_mode="raw")
            except facade.FacadeProviderError:
                continue
            raise ValueError("raw accepted")
        load.assert_not_called()
        create.assert_not_called()
    require(not set(("openai","elevenlabs","google.genai","xai_sdk")).intersection(sys.modules),"provider loaded")
    schema = {"type": "object", "properties": {"values": {"type": "array", "items": {"type": "integer"}}},
              "required": ["values"], "additionalProperties": False}
    spec = {"name": "smoke", "schema": schema}
    with patch.object(factory, "_load_engine_class", side_effect=AssertionError) as load:
        for provider, model in ((None, None), ("google", "gemini"), ("openai", "other")):
            try:
                fw.create_text_chat_session(provider=provider, model=model, structured_output=spec)
            except facade.FacadeProviderError:
                continue
            raise ValueError("unsupported structured route accepted")
        load.assert_not_called()
    require("openai" not in sys.modules, "SDK loaded before fake")
    require(fw.TextChatSessionInfo.__dataclass_fields__["api_version"].default == "4.2",
            "Text Chat API version")
    import openai
    from openai.types.chat.chat_completion_chunk import ChoiceDelta
    require(openai.__version__ == "2.31.0", "SDK version")
    reply = '{"values":[1]}'
    delta = ChoiceDelta(content=reply)
    choice = SimpleNamespace(index=0, delta=delta, finish_reason="stop")
    stream = MagicMock()
    stream.__iter__.return_value = [SimpleNamespace(choices=[choice], usage=None)]
    create = Mock(return_value=stream)
    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    constructor = Mock(return_value=fake)
    with patch.dict(sys.modules, {"config.secrets": SimpleNamespace(OPENAI_API_KEY="fake-only")}), \
            patch.object(openai, "OpenAI", constructor):
        with fw.create_text_chat_session(provider="openai", model="gpt-6-luna",
                                         structured_output=spec, project_root=root) as session:
            result = session.ask_result("Return a JSON object with values.")
            require(result.is_completed and result.finish_reason == "stop" and result.text == reply,
                    "structured response")
        constructor.assert_called_once_with(api_key="fake-only", max_retries=0)
        create.assert_called_once()
        require(create.call_args.kwargs["response_format"] ==
                {"type": "json_schema", "json_schema": {**spec, "strict": True}}, "strict format")
        stream.close.assert_called_once()
        for name, module in tuple(sys.modules.items()):
            if name.split(".")[0] in {"framework", "llm", "config", "registry"} and hasattr(module, "__file__"):
                require(Path(module.__file__).resolve().is_relative_to(root), "module origin")
    print(json.dumps({"versions": VERSIONS, "exports": len(names), "raw": "DISABLED",
                      "raw_engine_calls": 0, "structured": "PASS", "fake_calls": 1}))

if __name__=="__main__":
    main()
