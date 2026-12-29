"""Version and contract checks for a verified, isolated v6.1.1 extraction."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import sys
import tomllib

VERSIONS = {
    "FRAMEWORK_SOURCE_VERSION":"6.1.1", "LATEST_PUBLISHED_RELEASE":"6.1.0",
    "TEXT_CHAT_API_VERSION":"4.1", "VOICE_OUTPUT_BOUNDARY_VERSION":"v5.lazy_provider_adapter",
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
    import os
    from unittest.mock import patch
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
    require(Path(fw.__file__).resolve().is_relative_to(root),"FW origin")
    require(fw.__version__=="6.1.1" and all(getattr(version,k)==v for k,v in VERSIONS.items()), "source version")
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
    print(json.dumps({"versions":VERSIONS,"exports":len(names),"raw":"DISABLED","engine_calls":0}))

if __name__=="__main__":
    main()
