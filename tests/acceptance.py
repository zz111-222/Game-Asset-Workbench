"""Use system Python 3.13 from the project root after packaging/build.py."""
from __future__ import annotations

import ast
import datetime
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT/"qa"
DEV = ROOT/".venv"/"Scripts"/"python.exe"
RELEASE = ROOT/"dist"/"GameAssetWorkbench"


def run(label,args):
    start = time.monotonic()
    print("Running",label,flush=True)
    result = subprocess.run(args,cwd=ROOT,capture_output=True,encoding="utf-8",errors="replace",
                            creationflags=subprocess.CREATE_NO_WINDOW)
    output = result.stdout+result.stderr
    (QA/(label+".log")).write_text(output,encoding="utf-8")
    print(output.strip()[-1700:],flush=True)
    result.check_returncode()
    return {"seconds":round(time.monotonic()-start,3),"passed":True}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def inputs():
    folders = ["engine","web","packaging","scripts","tests"]
    files = [p for folder in folders for p in (ROOT/folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    files += [ROOT/name for name in ("app.py","desktop.py","server.py","requirements.txt","README.md","README.en.md")]
    return {p.relative_to(ROOT).as_posix():digest(p) for p in sorted(files)}


def check_sources():
    source = inputs()
    for relative in source:
        file = ROOT/relative
        if file.suffix in {".py",".spec"}:
            ast.parse(file.read_text(encoding="utf-8"),filename=str(file))
        if relative.startswith("web/") and file.suffix in {".js",".css",".html"}:
            assert not re.search(r"https?://|@import\s",file.read_text(encoding="utf-8"),re.I),file
            assert file.read_bytes()==(RELEASE/"_internal"/relative).read_bytes()
        if relative.startswith("engine/") or relative in ("desktop.py","app.py","server.py"):
            body = file.read_text(encoding="utf-8")
            assert "av_workbench" not in body
            if relative!="engine/runtime.py":
                assert not re.search(r"\b(subprocess|os\.system|os\.popen|os\.startfile)\b",body)
    hashes = {}
    for name in ("ffmpeg.exe","ffprobe.exe"):
        reference = ROOT.parent/"av_workbench"/"bin"/name
        hashes[name] = digest(reference)
        assert hashes[name]==digest(ROOT/"bin"/name)==digest(RELEASE/"_internal"/"bin"/name)
    for source_file,portable in [("README.md","使用说明.txt"),("README.en.md","User Guide.txt")]:
        original = (ROOT/source_file).read_text(encoding="utf-8")
        assert original==(RELEASE/portable).read_text(encoding="utf-8-sig")
    assert not (RELEASE/"Workspace").exists()
    assert digest(ROOT/"packaging"/"app.ico")==digest(RELEASE/"_internal"/"packaging"/"app.ico")
    return source,hashes


def main():
    assert not Path(sys.executable).resolve().is_relative_to(ROOT/".venv")
    QA.mkdir(exist_ok=True)
    release = json.loads((ROOT/"build"/"release.json").read_text(encoding="utf-8"))
    assert release["exeSha256"]==digest(RELEASE/"GameAssetWorkbench.exe")
    sources,tools = check_sources()
    results = {"package":release,"tools":tools,"sourceFileCount":len(sources)}
    for name in ("app","icons"):
        results["syntax-"+name] = run("syntax-"+name,["node","--check","web/"+name+".js"])
    results["pipeline"] = run("pipeline",[DEV,"-X","utf8","-m","unittest","discover","-s","tests","-v"])
    log = (QA/"pipeline.log").read_text(encoding="utf-8")
    results["tests"] = int(re.search(r"Ran (\d+) tests",log).group(1))
    assert results["tests"]>=25
    results["desktop"] = run("desktop",[DEV,"-X","utf8","-u","tests/desktop_ui.py","--diagnostics"])
    results["standalone"] = run("standalone",[sys.executable,"-X","utf8","-u","tests/portable.py"])
    portable = json.loads((QA/"portable.json").read_text(encoding="utf-8"))
    assert portable["venvRestored"] and portable["venvDisconnected"]
    assert portable["hashedFiles"]==release["files"]
    assert len(portable["cases"])==4
    assert sources==inputs()
    assert not (RELEASE/"Workspace").exists()
    results["timestampUTC"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    results["passed"] = True
    (QA/"acceptance.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print("ALL CHECKS PASS",results["timestampUTC"],flush=True)


if __name__=="__main__":
    main()
