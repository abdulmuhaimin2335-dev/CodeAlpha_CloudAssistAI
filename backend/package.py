"""Build a reproducible, local-only Lambda ZIP. No cloud credentials or CLI needed."""
from hashlib import sha256
import io
from pathlib import PurePosixPath
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from evaluation.datasets import ROOT
from evaluation.evaluate import verify

BACKEND = {"backend/"+n+".py" for n in ("__init__", "api", "lambda_handler", "storage")}
NAME = "cloudassist-ai-prod-support.zip"
SECRET = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|(?:AKIA|ASIA)[A-Z0-9]{16}|"
                    rb"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|"
                    rb"(?i:aws_secret_access_key|password|api_key)\s*[:=]\s*['\x22][^'\x22]{12,}")
SMOKE = """
import json,sys
sys.path.insert(0,sys.argv[1])
from backend.lambda_handler import handler
base = dict(version="2.0",headers={"content-type":"application/json"})
def call(path,method,body=None):
    event = dict(base,routeKey=method+" "+path,rawPath=path,body=body,
                 requestContext={"http":{"method":method}})
    out = handler(event,None)
    return out["statusCode"],json.loads(out["body"])
assert call("/health","GET")== (200,{"status":"ok"})
code,reply=call("/chat","POST",json.dumps({"message":"How much is shipping?"}))
assert code==200 and "79" in reply["reply"] and reply["responseId"] is None
assert call("/feedback","POST",json.dumps({"responseId":"0"*32,"rating":"up"}))[0]==503
"""


def build() -> bytes:
    lock = verify()
    names = BACKEND | set(lock["runtime"])
    archive = io.BytesIO()
    with ZipFile(archive, "w") as bundle:
        for name in sorted(names):
            path = (ROOT/name).resolve(strict=True)
            if (not path.is_relative_to(ROOT) or path.relative_to(ROOT).as_posix() != name
                    or PurePosixPath(name).suffix not in {".py",".json"}):
                raise ValueError("Unexpected archive path")
            data = path.read_bytes()
            if SECRET.search(data):
                raise ValueError("Potential secret in "+name)
            if name.endswith(".py"):
                compile(data,name,"exec")
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as bundle, TemporaryDirectory() as folder:
        if bundle.testzip() or set(bundle.namelist()) != names:
            raise RuntimeError("ZIP verification failed")
        bundle.extractall(folder)
        # Isolated interpreter, no site packages and no AWS environment settings.
        import os
        env = {k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","TMP","TEMP"}}
        subprocess.run([sys.executable,"-B","-I","-S","-c",SMOKE,folder], cwd=folder, env=env,
                       timeout=20, check=True)
    return archive.getvalue()


if __name__ == "__main__":
    blob = build()
    dest = ROOT/"release"/NAME
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(blob)
    fingerprint = sha256(blob).hexdigest()
    dest.with_suffix(".zip.sha256").write_text(fingerprint+"  "+NAME+"\n",encoding="ascii")
    print(dest, len(blob), fingerprint)
