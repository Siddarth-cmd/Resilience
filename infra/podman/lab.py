"""Rootless Resilience lab. Run from the authoritative project root."""
import datetime as dt
import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path("/home/lenovo/projects/resilience")
PREFIX = "resilience-phase4"
LABEL = "org.resilience.lab"
REV = "f85d5d8045a7e7c47e9fe275fd8c0acb0d6d3ad1"
NAMES = ["resilience-history", "resilience-backend", "resilience-frontend"]
NETWORK, VOL, KEY = [PREFIX + "-" + s for s in ("net", "history", "history-auth-v2")]
URL = "http://127.0.0.1:8084"
VERSION = json.loads(Path("frontend/package.json").read_text())["version"]
STAMP = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
EV = ROOT / "docs/evidence/migration/phase-04" / (STAMP + "-" + str(os.getpid()))
P = ["podman", "--remote=false"]


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def capture(*args):
    return subprocess.check_output(args, text=True).strip()


def pod(*args):
    return capture(*P, *args)


def info(kind, name):
    return json.loads(pod(kind, "inspect", name))[0]


def exists(kind, name):
    if kind == "secret":
        return name in pod("secret","ls","--format","{{.Name}}").splitlines()
    rc = subprocess.run([*P, kind, "exists", name]).returncode
    require(rc in (0, 1), f"Cannot inspect {kind} {name}: {rc}")
    return rc == 0


def owned(kind, name):
    obj = info(kind, name)
    labels = obj.get("Labels") or obj.get("labels") or obj.get("Spec", {}).get("Labels") or obj.get("Config", {}).get("Labels") or {}
    require(labels.get(LABEL) == PREFIX, f"Foreign {kind}: {name}")
    return obj


def asset(kind, name, extra=()):
    if not exists(kind, name):
        command = [*P, kind, "create", "--label", LABEL+"="+PREFIX, *extra, name]
        if kind == "secret":
            subprocess.run([*command,"-"],input=secrets.token_hex(32).encode(),check=True)
        else:
            subprocess.run(command,check=True)
    owned(kind, name)


def image_ref(service):
    return "localhost/resilience-"+service+":"+VERSION+"-"+REV[:12]


def build():
    for service in ("backend","frontend"):
        start=time.monotonic()
        subprocess.run([*P,"build","--format","oci","--build-arg","APP_VERSION="+VERSION,
            "--build-arg","HG_CHANGESET="+REV,"--build-arg","BUILD_TIMESTAMP="+dt.datetime.now(dt.timezone.utc).isoformat(),
            "-t",image_ref(service),"-f",service+"/Containerfile",service],check=True)
        image=info("image",image_ref(service))
        require(image["Labels"]["org.opencontainers.image.revision"]==REV, "Image revision mismatch")
        print(service,"image",image["Id"],"bytes",image["Size"],"build seconds",round(time.monotonic()-start,3),
              "runtime user",image["Config"]["User"],flush=True)


def setup():
    asset("network",NETWORK,("--internal",))
    net=owned("network",NETWORK)
    require(net["internal"] and net["dns_enabled"],"Private network needs DNS")
    asset("volume",VOL)
    asset("secret",KEY)
    for name in NAMES:
        service=name.split("-")[-1]
        ref=image_ref("backend" if service=="history" else service)
        if exists("container",name):
            obj=owned("container",name)
            require(obj["Image"].removeprefix("sha256:")==info("image",ref)["Id"].removeprefix("sha256:"),"Existing lab container uses another build; inspect before replacement")
            if not obj["State"]["Running"]:
                pod("start",obj["Id"])
        else:
            args=["run","-d","--name",name,"--label",LABEL+"="+PREFIX,"--network",NETWORK,
                "--cap-drop=all","--security-opt=no-new-privileges","--read-only","--tmpfs","/tmp:rw,nosuid,nodev,size=32m",
                "--memory","256m","--cpus","1","--pids-limit","128","--restart","on-failure:3"]
            health = "wget -q --spider http://127.0.0.1:8080/" if service=="frontend" else """python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz',timeout=2)" """
            args+=["--health-cmd",health,"--health-interval","10s","--health-timeout","4s"]
            if service=="frontend":
                args+=["-p","127.0.0.1:8084:8080"]
            else:
                args+=["--secret",KEY+",type=mount,target=history-token,uid=10001,gid=10001,mode=0400"]
            if service=="history":
                args+=["-v",VOL+":/data"]
            args+=[ref]
            if service=="history":
                args+=["uvicorn","history.server:app","--host","0.0.0.0","--port","8000","--no-access-log"]
            pod(*args)
        for _ in range(40):
            if subprocess.run([*P,"healthcheck","run",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Health check failed: "+name)


def fetch(path):
    with urllib.request.urlopen(URL+path,timeout=15) as response:
        require(response.status==200,path)
        body=response.read()
        return json.loads(body) if "json" in response.headers.get("Content-Type","") else body


def smoke():
    for name in NAMES:
        obj=owned("container",name)
        uid=pod("exec",obj["Id"],"id","-u")
        cfg=obj["HostConfig"]
        require(uid==("101" if name.endswith("frontend") else "10001"),"Unexpected process UID")
        require(cfg["ReadonlyRootfs"] and not cfg["Privileged"] and any("no-new-privileges" in x for x in cfg["SecurityOpt"]) and not obj.get("EffectiveCaps"),"Runtime security mismatch")
        require(all(m.get("Type")!="bind" or (name!=NAMES[2] and m.get("Destination")=="/run/secrets/history-token" and m.get("RW") is False) for m in obj["Mounts"]), "Unexpected host bind")
        volumes=[m["Destination"] for m in obj["Mounts"] if m["Type"]=="volume"]
        require(volumes==(["/data"] if name.endswith("history") else []),"Unexpected storage ownership")
        bindings=pod("port",name)
        require(bindings==("8080/tcp -> 127.0.0.1:8084" if name.endswith("frontend") else ""),"Unexpected binding")
        print(name,"uid",uid,"read-only; no privileges; ports",bindings,flush=True)
    for path in ("/","/healthz","/readyz","/api/health","/api/version","/api/services","/api/deployments","/api/incidents","/api/kubernetes/pods","/api/kubernetes/deployments","/api/kubernetes/events","/api/pipelines","/api/security/latest","/api/monitoring/summary","/metrics"):
        body=fetch(path)
        if path=="/api/version":
            require(body["commit"]==REV and body["version"]==VERSION,"Version metadata")
        print("HTTP 200",path)
    print("Backend runtime dependency check",pod("exec",NAMES[1],"python","-m","pip","check"))
    print("Frontend runtime",pod("exec",NAMES[2],"nginx","-v"))
    backend=owned("container",NAMES[1])["Id"]
    history=owned("container",NAMES[0])["Id"]
    probe=str(uuid.uuid4())
    insert="""import sys
from app.remote_store import Store
from app.models import History,now
Store(None).record(History(id=sys.argv[1],event_type='deployment',timestamp=now(),source='phase4-test',resource='persistence-probe',status='observed',metadata={}))"""
    pod("exec",backend,"python","-c",insert,probe)
    try:
        def present():
            require(any(row["id"]==probe for row in fetch("/api/deployments?limit=500")),"Probe missing")
        present()
        subprocess.run(["node","frontend/podman-smoke.mjs"],env={**os.environ,"BACKEND_ID":backend,"EVIDENCE":str(EV)},check=True)
        present()
        pod("restart",history)
        for _ in range(30):
            try:
                present()
                break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("History recovery timed out")
        print("PASS persistent record after backend and history restarts",probe)
    finally:
        cleanup="import sqlite3,sys; c=sqlite3.connect('/data/history.sqlite3'); c.execute('DELETE FROM events WHERE id=?',(sys.argv[1],)); c.commit()"
        pod("exec",history,"python","-c",cleanup,probe)
    print(pod("stats","--no-stream","--format","json",*NAMES))
    print("History volume KiB",pod("exec",history,"du","-sk","/data"))
    print(capture("free","-b"))
    # Export selected health/resource fields. Raw container logs may contain credentials.
    print(pod("ps","--filter","label="+LABEL+"="+PREFIX))


def main(mode):
    require(Path.cwd()==ROOT and os.getuid()==1000 and capture("hg","root")==str(ROOT),"Unexpected workspace")
    require(not capture("hg","diff","--from",REV,"--stat","backend/app","backend/history","frontend/src","frontend/package.json","frontend/package-lock.json") and not capture("hg","status","-mrd","backend","frontend","infra/podman","scripts"),"Baseline changed")
    os.environ.pop("CONTAINER_HOST",None)
    os.environ.pop("CONTAINER_CONNECTION",None)
    if not shutil.which("podman"):
        require(mode=="all","Run the host setup first")
        subprocess.run(["apt-cache","policy","podman"],check=True)
        subprocess.run(["sudo","apt-get","install","podman","uidmap","slirp4netns","fuse-overlayfs","netavark","aardvark-dns"],check=True)
    details=json.loads(pod("info","--format","json"))
    require(details["host"]["security"]["rootless"],"Rootless Podman required")
    graph=Path(details["store"]["graphRoot"]).resolve()
    require(graph.is_relative_to(Path.home()) and not graph.is_relative_to(Path("/mnt")), "Unexpected graph storage")
    if mode=="stop":
        for n in reversed(NAMES):
            if exists("container",n):
                pod("stop",owned("container",n)["Id"])
        return
    if mode in ("all","start"):
        if not exists("container",NAMES[2]):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",8084))
    if mode=="all":
        print(pod("--version"),pod("info","--debug"))
        for file in ("/etc/subuid","/etc/subgid"):
            entries=[x for x in Path(file).read_text().splitlines() if x.startswith(("lenovo:","1000:"))]
            require(entries,"Missing mappings in "+file)
            print(file,entries)
        print(pod("unshare","cat","/proc/self/uid_map","/proc/self/gid_map"))
        # Use the pinned backend base for a real OCI process and DNS probe.
        base=Path("backend/Containerfile").read_text().splitlines()[0].split()[1]
        print(pod("run","--rm",base,"python","-c","import socket; print(socket.getaddrinfo('archive.ubuntu.com',443)[0])"))
        # Keep existing containers tied to their exact images on a verification retry.
        existing=[exists("container",n) for n in NAMES]
        for n,seen in zip(NAMES,existing):
            if seen:
                owned("container",n)
        if not any(existing):
            build()
        for name in ("backend","frontend"):
            print("image",name,info("image",image_ref(name))["Id"],info("image",image_ref(name))["Size"])
        subprocess.run(["node","frontend/node_modules/playwright-core/cli.js","install","--with-deps","webkit"],check=True)
    if mode in ("all","start"):
        setup()
    if mode in ("all","smoke"):
        smoke()
        print("PASS Ubuntu Phase 4 runtime verification",flush=True)


if __name__=="__main__":
    mode=sys.argv[1]
    require(mode in ("all","start","stop","smoke"),"Invalid operation")
    os.environ["PATH"]=str(Path.home()/".local/share/resilience-phase3/node-v24.12.0-linux-x64/bin")+":"+os.environ["PATH"]
    EV.mkdir(parents=True)
    # Inherit the terminal for sudo and save both streams in the same transcript.
    tee=subprocess.Popen(["tee",str(EV/"runtime.txt")],stdin=subprocess.PIPE)
    os.dup2(tee.stdin.fileno(),1)
    os.dup2(tee.stdin.fileno(),2)
    print("Evidence",EV,flush=True)
    main(mode)
