#!/bin/sh
# Aglare-WQHD | openATV 8.1 | BusyBox ash
# Direkte Installation aus dem GitHub-Quellbaum. Keine Release-Datei erforderlich.
# Hilfe: sh installer.sh --help
set -eu
umask 077
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
URL='https://github.com/speedy005/Aglare-WQHD'
BRANCH='master'
command -v python3 >/dev/null 2>&1 || { echo 'Python 3 fehlt.' >&2; exit 1; }
exec python3 -I -B -X utf8 - "$0" "$URL" "$BRANCH" "$@" <<'PYTHON'
import os, sys, re, stat, time, signal, json, zipfile, hashlib, tempfile, fcntl
import argparse, subprocess, importlib.util
from pathlib import Path

SCRIPT, URL, BRANCH = sys.argv[1:4]
ROOT = Path("/")
LEGACY_PIN = "f7537a03034d3ff311f0491e7f392bdad07832afae8345b738d864ee41b1c3ef"
MAX_ZIP = 256*1024*1024
MAX_TOTAL = 512*1024*1024
MAX_FILE = 64*1024*1024
MAX_ITEMS = 20000
MAX_API = 16*1024*1024
E2 = "usr/lib/enigma2/python/"
COMP = E2 + "Components/"
PLUG = E2 + "Plugins/Extensions/"
SKIN = "usr/share/enigma2/Aglare-WQHD/"
PREFIX = (SKIN, PLUG+"Aglare/", COMP+"Renderer/", COMP+"Converter/")
MAIN = SKIN+"skin.xml"
WEB = PLUG+"Aglare/webui.py"
RUN = "Dokumentation/Laufzeit.sha256"
PLUGIN = PLUG+"Aglare/plugin.py"
MIB = 1024*1024
RESERVE = 16*MIB
CHUNK = 128*1024
SESSION = r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}"
DEFAULT = "/home/root/aglare-backups"
HELP = """Aglare-WQHD für openATV 8.1 – Installation direkt aus GitHub (master).

  sh installer.sh                   Quelle prüfen und installieren
  sh installer.sh --verify          Nur GitHub-Inhalt und Prüfsummen prüfen
  sh installer.sh --check           Zusätzlich Image, Abhängigkeiten und Platz prüfen
  sh installer.sh --commit SHA      Einen konkreten Git-Commit (40 Hexzeichen) verwenden
  sh installer.sh --download        Gleichbedeutend mit normalem GitHub-Download
  sh installer.sh --list            Sicherungskennungen anzeigen
  sh installer.sh --rollback ID     Sicherung prüfen und zurückspielen

Keine Release-ZIP und kein Git-Programm erforderlich. Der Download ist ein
Quellarchiv des einmal ermittelten Commits; nur die vorgesehenen usr/-Dateien
werden installiert. Keine Dateien löschen, die nicht im Repository enthalten
sind. Einstellungen, Bildercache und /etc/enigma2 bleiben außerhalb des Ziels.
Die GitHub-API und HTTPS sind die Vertrauensbasis, keine Release-Signatur.
Sicherungen liegen in /home/root/aglare-backups. Alternativ bei jedem Aufruf
--backup-dir /media/hdd/aglare-backups für ein eingehängtes Linux-Laufwerk angeben.
Vorher ein komplettes Image sichern. Nur ohne Aufnahme und andere Updates
installieren. GUI-Neustart nur nach Eingabe NEUSTART. Keine Skin-Aktivierung.
"""

def require(cond, msg):
    if not cond:
        raise RuntimeError(msg)

def ask(text, word):
    try:
        with open("/dev/tty","r",encoding="utf-8") as tty:
            print(text + " Eingabe " + word + " zum Bestätigen, sonst Enter:", flush=True)
            return tty.readline().strip() == word
    except OSError:
        return False

def digest(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(CHUNK), b""):
        h.update(block)
    return h.hexdigest()

def checksum(p):
    with p.open("rb") as f:
        return digest(f)

def fsync_dir(p):
    fd = os.open(str(p), os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def inspect(p):
    try:
        st = p.lstat()
    except FileNotFoundError:
        return None
    require(not stat.S_ISLNK(st.st_mode), "Symbolischer Link abgelehnt: "+str(p))
    return st

def directory(p):
    st = inspect(p)
    if st:
        require(stat.S_ISDIR(st.st_mode), "Kein Verzeichnis: "+str(p))
    return st

def parent(p):
    # Keine Zielpfade durch Links oder beschreibbare Fremdverzeichnisse leiten.
    for q in reversed(p.parents):
        if q == ROOT or ROOT not in q.parents:
            continue
        st = directory(q)
        if not st:
            return q.parent
        require(st.st_uid == 0 and not st.st_mode & 0o022,
                "Unsicherer Zielordner: "+str(q))
    return p.parent

def safe_path(n):
    return (isinstance(n,str) and n and "\\" not in n
            and not any(ord(c)<32 or ord(c)==127 for c in n)
            and not any(x in ("",".","..") for x in n.split("/")))

def relative(n):
    if not safe_path(n) or not n.startswith(PREFIX):
        return False
    if n.startswith((COMP+"Renderer/", COMP+"Converter/")):
        leaf=n.rsplit("/",1)[1]
        return (n.count("/")==6 and leaf.endswith(".py")
                and leaf!="__init__.py")
    return not (n.endswith((".pyc",".pyo")) or "__pycache__" in n.split("/"))


def snapshot(p):
    parent(p)
    st = inspect(p)
    if not st:
        return None
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and not st.st_mode & 0o7000,
            "Ungeeignetes Dateiziel: "+str(p))
    return [checksum(p),st.st_size,stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid,st.st_mtime_ns]

def atomic(p, stream, expected, old=None, mode=0o644):
    # Auf dem Zieldateisystem schreiben, prüfen und erst dann austauschen.
    parent(p)
    inspect(p)
    fd, temp = tempfile.mkstemp(prefix=".aglare-", dir=str(p.parent))
    try:
        with os.fdopen(fd,"wb") as out:
            for data in iter(lambda: stream.read(CHUNK), b""):
                out.write(data)
            out.flush()
            if old:
                os.fchown(out.fileno(),old[3],old[4])
                os.utime(temp,ns=(old[5],old[5]))
            os.fchmod(out.fileno(),old[2] if old else mode)
            os.fsync(out.fileno())
        require(checksum(Path(temp)) == expected, "Schreibprüfung fehlgeschlagen: "+str(p))
        os.replace(temp,p)
        fsync_dir(p.parent)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def record(p, data):
    fd, tmp = tempfile.mkstemp(dir=str(p.parent))
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            f.write(data+"\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,p)
        fsync_dir(p.parent)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def room(usage,p,amount,inodes=0):
    st = p.stat()
    v = os.statvfs(p)
    block = max(4096,v.f_frsize)
    entry = usage.setdefault(st.st_dev,[p,0,0])
    entry[1] += ((amount+block-1)//block)*block
    entry[2] += inodes

def check_room(usage):
    for p,need,count in usage.values():
        v = os.statvfs(p)
        avail = v.f_bavail*v.f_frsize
        print("Platz bei %s: %d MiB frei, %d MiB benötigt inkl. Reserve" %
              (p,avail//MIB,(need+RESERVE+MIB-1)//MIB))
        require(not v.f_flag & getattr(os,"ST_RDONLY",1), "Nur lesbar: "+str(p))
        require(avail >= need+RESERVE, "Zu wenig freier Speicher bei "+str(p))
        require(not v.f_files or v.f_favail >= count+32, "Zu wenige freie Inodes bei "+str(p))

def github_client():
    import ssl, urllib.request, urllib.parse
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            u=urllib.parse.urlsplit(newurl)
            require(u.scheme=="https" and u.netloc=="codeload.github.com"
                    and req.full_url.startswith("https://codeload.github.com/"),
                    "Unerlaubte Download-Weiterleitung")
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    return urllib.request.build_opener(Redirect(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()))

def api_json(client,url):
    import urllib.request
    req=urllib.request.Request(url,headers={"User-Agent":"Aglare-WQHD-installer",
                    "Accept":"application/vnd.github+json",
                    "X-GitHub-Api-Version":"2022-11-28"})
    with client.open(req,timeout=30) as resp:
        require(resp.status==200 and resp.geturl()==url,"Ungültige GitHub-API-Antwort")
        data=resp.read(MAX_API+1)
    require(len(data)<=MAX_API,"GitHub-Antwort zu groß")
    return json.loads(data.decode("utf-8"))

def hex40(s):
    return isinstance(s,str) and re.fullmatch(r"[0-9a-f]{40}",s) is not None

def git_object(kind,data):
    return hashlib.sha1(kind.encode()+b" "+str(len(data)).encode()+b"\0"+data).hexdigest()

def validate_tree(tree,tree_id):
    require(tree.get("sha")==tree_id and tree.get("truncated") is False
            and isinstance(tree.get("tree"),list) and 0<len(tree["tree"])<=MAX_ITEMS,
            "Unvollständiger Git-Baum")
    blobs={}
    folders={"":tree_id}
    children={"":[]}
    seen=set()
    size=0
    for item in tree["tree"]:
        path=item.get("path")
        mode=item.get("mode")
        kind=item.get("type")
        sha=item.get("sha")
        require(safe_path(path) and path not in seen and hex40(sha),"Ungültiger Git-Pfad")
        seen.add(path)
        if kind=="tree" and mode=="040000":
            folders[path]=sha
        else:
            require(kind=="blob" and mode in ("100644","100755"),
                    "Links, Submodule oder Sonderdatei im Git-Baum: "+path)
            n=item.get("size")
            require(type(n) is int and 0<=n<=MAX_FILE,"Ungültige Dateigröße: "+path)
            size+=n
            require(size<=MAX_TOTAL,"Quellbaum zu groß")
            blobs[path]=item
            if path.startswith("usr/"):
                require(relative(path),"Unzulässiges Installationsziel: "+path)
        dirname,_,leaf=path.rpartition("/")
        children.setdefault(dirname,[]).append((leaf,mode,sha,kind))
    # Rekonstruiert jeden Teilbaum unabhängig von der JSON-Antwort.
    for dirname,expected in folders.items():
        rows=children.get(dirname,[])
        rows.sort(key=lambda t:(t[0]+("/" if t[3]=="tree" else "")).encode("utf-8"))
        data=b"".join(mode.lstrip("0").encode()+b" "+leaf.encode("utf-8")
                       +b"\0"+bytes.fromhex(sha) for leaf,mode,sha,_ in rows)
        require(git_object("tree",data)==expected,"Git-Tree-Hash stimmt nicht: "+dirname)
    require(set(children)<=set(folders),"Fehlende Elternverzeichnisse im Git-Baum")
    runtime={n:obj for n,obj in blobs.items() if n.startswith("usr/")}
    require(all(n in runtime for n in (MAIN,PLUGIN,WEB))
            and all(any(n.startswith(prefix) for n in runtime) for prefix in PREFIX),
            "Skin, Plugin, Renderer oder Converter fehlen")
    estimate=min(MAX_ZIP,size+len(seen)*1024+4*MIB)
    return blobs,folders,runtime,estimate

def resolve_source(ref=None):
    import urllib.parse
    match=re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",URL.rstrip("/"))
    require(match and all(x not in (".","..") for x in match.groups()),"Ungültige Repository-URL")
    owner,repo=match.groups()
    api="https://api.github.com/repos/"+owner+"/"+repo
    client=github_client()
    chosen=ref.lower() if ref else BRANCH
    require(bool(chosen) and not any(ord(c)<32 for c in chosen),"Ungültiger Branch")
    print("Repository:",URL,"Referenz:",chosen,flush=True)
    obj=api_json(client,api+"/commits/"+urllib.parse.quote(chosen,safe=""))
    commit=obj.get("sha")
    tree_id=obj.get("commit",{}).get("tree",{}).get("sha")
    require(hex40(commit) and hex40(tree_id) and (not ref or commit==ref.lower()),
            "Commit oder Tree nicht bestätigt")
    result=api_json(client,api+"/git/trees/"+tree_id+"?recursive=1")
    blobs,folders,runtime,estimate=validate_tree(result,tree_id)
    archive="https://codeload.github.com/"+owner+"/"+repo+"/zip/"+commit
    print("Quellcommit:",commit,"Tree:",tree_id,flush=True)
    print("Vorgesehene Laufzeitdateien:",len(runtime),flush=True)
    return dict(client=client,commit=commit,tree=tree_id,repo=repo,archive=archive,
                blobs=blobs,folders=folders,runtime=runtime,estimate=estimate)

def fetch(f,source):
    import urllib.request
    start=time.monotonic()
    url=source["archive"]
    req=urllib.request.Request(url,headers={"User-Agent":"Aglare-WQHD-installer"})
    with source["client"].open(req,timeout=30) as resp:
        require(resp.status==200 and resp.geturl()==url,"Ungültige Quellarchiv-Antwort")
        length=resp.headers.get("Content-Length")
        if length is not None:
            length=int(length)
            require(0<length<=min(MAX_ZIP,source["estimate"]),"Quellarchiv zu groß")
        last=0
        while True:
            require(time.monotonic()-start<600,"Download-Zeit überschritten")
            block=resp.read(CHUNK)
            if not block:
                break
            require(f.tell()+len(block)<=min(MAX_ZIP,source["estimate"]),"Download zu groß")
            f.write(block)
            mb=f.tell()//MIB
            if mb>=last+8:
                print("Download:",mb,"MiB",flush=True)
                last=mb
        require(f.tell()>0 and (length is None or f.tell()==length),"Download unvollständig")
    f.flush()
    f.seek(0)
    print("Quellarchiv geladen. Git-Objekte und SHA256 werden geprüft.",flush=True)

class SourcePackage:
    def __init__(self,z,mapping,modes,source,files):
        self.z=z
        self.mapping=mapping
        self.modes=modes
        self.commit=source["commit"]
        self.tree=source["tree"]
        self.files=files
        self.package_id=hashlib.sha256(
            json.dumps([self.commit,self.tree,files],sort_keys=True,
                       separators=(",",":")).encode("utf-8")).hexdigest()
    def open(self,n):
        return self.z.open(self.mapping[n])
    def read(self,n):
        with self.open(n) as f:
            return f.read()
    def getinfo(self,n):
        return self.z.getinfo(self.mapping[n])
    def __enter__(self):
        return self
    def __exit__(self,*args):
        self.z.close()

def package(f,source):
    f.seek(0)
    z=zipfile.ZipFile(f)
    try:
        blobs=source["blobs"]
        folders=source["folders"]
        root=source["repo"]+"-"+source["commit"]
        mapping={}
        seen=set()
        members=z.infolist()
        require(0<len(members)<=MAX_ITEMS+1,"Ungültige ZIP-Eintragszahl")
        for ent in members:
            raw=ent.orig_filename
            require(raw==ent.filename and raw not in seen,"Doppelter oder ungültiger ZIP-Eintrag")
            seen.add(raw)
            require(raw.startswith(root+"/"),"Unerwarteter Archiv-Wurzelordner: "+raw)
            n=raw[len(root)+1:]
            mode=(ent.external_attr>>16)&0xffff
            kind=stat.S_IFMT(mode)
            require(not ent.flag_bits&1,"Verschlüsselter ZIP-Eintrag")
            if ent.is_dir():
                name=n.rstrip("/")
                require(n==name+"/" or not n,"Mehrdeutiger Archivpfad")
                require((not name or safe_path(name)) and name in folders
                        and kind in (0,stat.S_IFDIR),"Unzulässiger Archivordner: "+raw)
                continue
            require(safe_path(n) and n in blobs and n not in mapping
                    and kind in (0,stat.S_IFREG) and not mode&0o7000,
                    "Unzulässige oder unerwartete Archivdatei: "+raw)
            require(ent.file_size==blobs[n]["size"],"Größe weicht vom Git-Blob ab: "+n)
            mapping[n]=ent.filename
        require(set(mapping)==set(blobs),"Dateibestand des Quellarchivs stimmt nicht mit Git überein")
        files={}
        modes={}
        for i,n in enumerate(sorted(blobs),1):
            obj=blobs[n]
            git=hashlib.sha1(b"blob "+str(obj["size"]).encode()+b"\0")
            h=hashlib.sha256()
            count=0
            with z.open(mapping[n]) as data:
                for block in iter(lambda:data.read(CHUNK),b""):
                    count+=len(block)
                    require(count<=obj["size"],"ZIP-Datei zu groß: "+n)
                    if count==len(block):
                        require(not block.startswith(b"version https://git-lfs.github.com/spec/v1\n"),
                                "Git-LFS-Zeiger statt tatsächlicher Datei: "+n)
                    git.update(block)
                    h.update(block)
            require(count==obj["size"] and git.hexdigest()==obj["sha"],
                    "Git-Blob stimmt nicht: "+n)
            if n in source["runtime"]:
                files[n]=h.hexdigest()
                modes[n]=0o755 if obj["mode"]=="100755" else 0o644
            if i%500==0:
                print("Geprüft:",i,"/",len(blobs),flush=True)
        pkg=SourcePackage(z,mapping,modes,source,files)
        if RUN in mapping:
            runtime={}
            for line in pkg.read(RUN).decode("utf-8").splitlines():
                require(len(line)>66 and line[64:66]=="  " and
                        re.fullmatch(r"[0-9a-f]{64}",line[:64]) and line[66:] not in runtime,
                        "Ungültiges optionales Laufzeitmanifest")
                runtime[line[66:]]=line[:64]
            require(runtime==files,"Optionales Laufzeitmanifest stimmt nicht")
        print("Git-Baum und %d/%d Git-Blobs geprüft; %d SHA256-Laufzeitdateien."
              %(len(blobs),len(blobs),len(files)),flush=True)
        print("SHA256 der Quellinventarliste:",pkg.package_id,flush=True)
        return pkg,files
    except BaseException:
        z.close()
        raise


def platform():
    info = {}
    for n in ("etc/os-release","etc/image-version","usr/lib/os-release","usr/lib/enigma.info"):
        p=ROOT/n
        if p.is_file():
            for line in p.read_text(errors="ignore").splitlines():
                key,sep,v=line.partition("=")
                if sep:
                    info.setdefault(key.strip().lower(),[]).append(v.strip().strip("'\"").lower())
    names=sum((info.get(k,[]) for k in ("id","distro","distroname","name","imagebuildname")),[])
    versions=sum((info.get(k,[]) for k in ("version_id","imageversion","distro_version","version")),[])
    require("openatv" in names and any(re.match(r"^8\.1(?:$|[^0-9])",v) for v in versions)
            and (ROOT/E2).is_dir() and os.access(ROOT/"usr/bin/enigma2",os.X_OK),
            "openATV 8.1 mit Enigma2 nicht eindeutig erkannt")

def dependencies(z):
    missing=[]
    optional=[]
    def module(n):
        p=ROOT/n
        return (p.is_file() or p.with_suffix(".pyc").is_file()
                or p.with_suffix(".so").is_file())
    for name in ("twisted","requests","urllib3","PIL","six"):
        if importlib.util.find_spec(name) is None:
            missing.append("Python "+name)
    if importlib.util.find_spec("gi") is None:
        optional.append("gi/GStreamer")
    binary=ROOT/"usr/bin/opbitrate"
    if not binary.is_file() or not os.access(binary,os.X_OK):
        missing.append("/usr/bin/opbitrate")
    for font in ["lcd.ttf","tuxtxt.ttf"]:
        if not any((ROOT/d/font).is_file() for d in ("usr/share/fonts","usr/share/enigma2/fonts")):
            missing.append(font)
    version=ROOT/(PLUG+"speedy_xtraEvent/version")
    if not version.is_file() or version.read_text(errors="replace").strip()!="7.7":
        missing.append("speedy_xtraEvent Version 7.7")
    for name in ("plugin","compat","speedy_xtraTitleHelper","speedy_xtraEventAgents"):
        if not module(PLUG+"speedy_xtraEvent/"+name+".py"):
            missing.append("speedy_xtraEvent 7.7/"+name)
    if not module(COMP+"Renderer/speedy_xtraPoster.py"):
        missing.append("speedy_xtraPoster")
    # Repository enthält keine release-spezifischen Dokumentationsdateien.
    # Fehlende Module werden daher direkt aus der finalen Skin-Datei ermittelt.
    import xml.etree.ElementTree as ET
    skin=ET.fromstring(z.read(MAIN))
    known_core={
        "Renderer": set("Canvas FixedLabel Label Listbox Picon Pig Pixmap Progress".split()),
        "Converter": set(("ClockToText ConditionalShowHide EventName EventTime FrontendInfo "
                          "MovieInfo ProgressToText RemainingToText ServiceInfo ServiceName "
                          "ServicePosition ServiceTime StringList TemplatedMultiContent "
                          "TunerInfo ValueBitTest ValueRange FNCpiLayInfo").split())}
    refs={
        "Renderer":{e.get("render") for e in skin.iter() if e.get("render")},
        "Converter":{e.get("type") for e in skin.iter("convert") if e.get("type")}}
    for category,names in refs.items():
        for name in sorted(names):
            require(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name),
                    "Ungültiger Modulname in skin.xml: "+name)
            n=COMP+category+"/"+name+".py"
            if n in z.files or module(n):
                continue
            (missing if name in known_core[category] else optional).append(category+"/"+name)
    # Optionale externe Grafiken aus allen mitgelieferten XML-Vorlagen melden.
    paths=set()
    for n in z.files:
        if n.endswith(".xml"):
            data=z.read(n).decode("utf-8","replace")
            for path in re.findall(r'["\x27](/usr/[^"\x27<>\r\n]+?\.(?:png|jpg|jpeg|svg))["\x27]',data,re.I):
                if safe_path(path[1:]) and path[1:] not in z.files:
                    paths.add(path)
    graphics=sum(not (ROOT/p[1:]).is_file() for p in paths)
    if optional:
        print("Fehlende Zusatzmodule, betroffene Ansichten meiden:",", ".join(sorted(set(optional))))
    print("Fehlende externe Grafikpfade:",graphics,"von",len(paths),"(statische Prüfung).")
    require(not missing,"Fehlende Voraussetzungen: "+", ".join(sorted(set(missing))))
    print("Voraussetzungen vorhanden. speedy_xtraEvent 7.7 erkannt. opbitrate muss zur Hardware passen.")

def storage(value):
    p=Path(value)
    require(str(p)==DEFAULT or re.fullmatch(r"/media/[A-Za-z0-9_-]+/aglare-backups",str(p)),
            "Sicherungsziel muss /media/LAUFWERK/aglare-backups heißen")
    base=ROOT/str(p).lstrip("/")
    if str(p)!=DEFAULT:
        require(os.path.ismount(base.parent),"Sicherungslaufwerk ist nicht eingehängt")
    require(parent(base)==base.parent,"Elternordner für Sicherung fehlt")
    if not directory(base):
        base.mkdir(mode=0o700)
        fsync_dir(base.parent)
    st=directory(base)
    require(st.st_uid==0 and not st.st_mode & 0o077,
            "Sicherungsordner braucht Besitzer root und Rechte 0700")
    return base

def entries(base):
    for p in sorted(base.iterdir()):
        if re.fullmatch(SESSION,p.name) and directory(p):
            state=p/"status"
            yield p,(state.read_text().strip() if inspect(state) else "unvollständig")

def plan(base,z,files):
    usage={}
    changes={}
    dirs=set()
    room(usage,base,3*MIB,6)
    peak={}
    for n,h in files.items():
        p=ROOT/n
        old=snapshot(p)
        if old and old[0]==h:
            continue
        if n==COMP+"Renderer/speedy_xtraBanner.py" and old:
            raise RuntimeError("Abweichender speedy_xtraBanner. Zuerst speedy_xtraEvent 7.7 abgleichen.")
        near=parent(p)
        q=p.parent
        while q!=near:
            if q not in dirs:
                dirs.add(q)
                room(usage,near,4096,1)
            q=q.parent
        if old:
            room(usage,base,old[1],1)
            device=near.stat().st_dev
            if device not in peak or old[1]>peak[device][1]:
                peak[device]=(near,old[1])
        room(usage,near,z.getinfo(n).file_size,1)
        changes[n]=[h,old]
    # Auch ein großes Original muss beim Rollback neben die neue Datei passen.
    for folder,size in peak.values():
        room(usage,folder,size,1)
    check_room(usage)
    print("Zu ersetzen:",sum(old is not None for h,old in changes.values()),
          "Neu:",sum(old is None for h,old in changes.values()))
    return dict(package=z.package_id,source_commit=z.commit,source_tree=z.tree,
                changes=changes,dirs=sorted(str(d.relative_to(ROOT)) for d in dirs))

def backup(base,plan):
    session=base/(time.strftime("%Y%m%d-%H%M%S")+"-"+os.urandom(4).hex())
    session.mkdir(mode=0o700)
    fsync_dir(base)
    print("Sicherung:",session,flush=True)
    for n,(h,old) in plan["changes"].items():
        if old:
            p=ROOT/n
            require(snapshot(p)==old,"Geändert während Sicherung: "+n)
            dst=session/old[0]
            if not inspect(dst):
                with p.open("rb") as src, dst.open("xb") as out:
                    for part in iter(lambda: src.read(CHUNK),b""):
                        out.write(part)
                    out.flush()
                    os.fsync(out.fileno())
                require(checksum(dst)==old[0],"Sicherung fehlerhaft: "+n)
    record(session/"files.json",json.dumps(plan,sort_keys=True))
    record(session/"files.sha256",checksum(session/"files.json"))
    read_backup(session)
    record(session/"status","gesichert")
    return session

def read_backup(session):
    st=directory(session)
    require(st and st.st_uid==0 and not st.st_mode&0o077,"Unsichere Sicherung")
    for n in ("files.json","files.sha256"):
        st=inspect(session/n)
        require(st and stat.S_ISREG(st.st_mode),"Sicherung unvollständig")
    f=session/"files.json"
    require(checksum(f)==(session/"files.sha256").read_text().strip(),"Sicherungsliste beschädigt")
    plan=json.loads(f.read_text())
    require(isinstance(plan,dict) and isinstance(plan.get("changes"),dict)
            and 0<len(plan["changes"])<=MAX_ITEMS
            and re.fullmatch(r"[0-9a-f]{64}",plan.get("package","")),
            "Falscher Sicherungsstand")
    if plan["package"]!=LEGACY_PIN:
        require(re.fullmatch(r"[0-9a-f]{40}",plan.get("source_commit",""))
                and re.fullmatch(r"[0-9a-f]{40}",plan.get("source_tree","")),
                "Quellstand der Sicherung fehlt")
    valid_dirs=set()
    for n,(h,old) in plan["changes"].items():
        require(relative(n) and re.fullmatch("[0-9a-f]{64}",h),"Falsches Sicherungsziel")
        valid_dirs.update(str(p) for p in Path(n).parents if str(p) not in (".","usr"))
        if old:
            require(len(old)==6 and re.fullmatch("[0-9a-f]{64}",old[0]),"Fehlerhafte Metadaten")
            obj=session/old[0]
            st=inspect(obj)
            require(st and stat.S_ISREG(st.st_mode) and st.st_size==old[1]
                    and checksum(obj)==old[0],"Sicherung beschädigt: "+n)
    require(set(plan["dirs"])<=valid_dirs,"Fehlerhafte Ordnerliste")
    return plan

def rollback(session,manual):
    plan=read_backup(session)
    todo=[]
    usage={}
    peak={}
    for n,(h,old) in plan["changes"].items():
        p=ROOT/n
        now=snapshot(p)
        if now==old:
            continue
        require(now is None or now[0]==h,
                "Fremdänderung, kein Überschreiben: "+n)
        if old:
            require(parent(p)==p.parent,"Zielordner fehlt: "+n)
            # Nur eine temporäre Kopie gleichzeitig. Den alten Platz gibt
            # das Ersetzen frei. Beim Notfall-Rollback Reserve nicht sperren.
            if manual:
                room(usage,p.parent,max(0,old[1]-(now[1] if now else 0)),int(now is None))
                device=p.parent.stat().st_dev
                extra=min(old[1],now[1]) if now else 0
                if device not in peak or extra>peak[device][1]:
                    peak[device]=(p.parent,extra)
        todo.append((p,now,old))
    for folder,size in peak.values():
        room(usage,folder,size,1)
    check_room(usage)
    if manual and not ask("Sicherung "+session.name+" zurückspielen ("+str(len(todo))+" Dateien)?","ROLLBACK"):
        print("Abgebrochen.")
        return False
    record(session/"status","rollback")
    for p,now,old in sorted(todo,key=lambda e:e[2] is not None):
        require(snapshot(p)==now,"Zwischenzeitlich geändert: "+str(p))
        if old:
            with (session/old[0]).open("rb") as f:
                atomic(p,f,old[0],old)
        else:
            p.unlink()
            fsync_dir(p.parent)
    for n,(_,old) in plan["changes"].items():
        require(snapshot(ROOT/n)==old,"Rücksicherung prüfen: "+n)
    for n in reversed(plan["dirs"]):
        p=ROOT/n
        parent(p)
        if directory(p) and not any(p.iterdir()):
            p.rmdir()
            fsync_dir(p.parent)
    record(session/"status","zurückgespielt")
    print("Rollback geprüft. Sicherung bleibt erhalten:",session)
    return True

def ignore_signals():
    for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,signal.SIG_IGN)

def interrupted(signum,frame):
    raise InterruptedError("Unterbrechung durch Signal "+str(signum))

def install(base,plan,z,files):
    session=backup(base,plan)
    try:
        record(session/"status","installation")
        for n in plan["dirs"]:
            p=ROOT/n
            require(parent(p)==p.parent and not directory(p),"Zielordner geändert: "+n)
            p.mkdir(mode=0o755)
            p.chmod(0o755)
            fsync_dir(p.parent)
        for n in sorted(plan["changes"],key=lambda k:k==MAIN):
            h,old=plan["changes"][n]
            require(snapshot(ROOT/n)==old,"Zwischenzeitlich geändert: "+n)
            with z.open(n) as src:
                atomic(ROOT/n,src,h,mode=z.modes[n])
        for n,h in files.items():
            current=snapshot(ROOT/n)
            require(current and current[0]==h,"Installationsprüfung fehlgeschlagen: "+n)
        record(session/"status","installiert")
    except BaseException:
        ignore_signals()
        try:
            print("Installation abgebrochen, automatische Rücksicherung.",file=sys.stderr)
        except OSError:
            pass
        try:
            rollback(session,False)
        except BaseException as e:
            print("ACHTUNG: Rücksicherung unvollständig. GUI nicht neu starten. Sicherung:",
                  session,"Fehler:",e,file=sys.stderr)
        raise
    print("Installation geprüft: %d/%d. Rollback-ID:" % (len(files),len(files)),session.name,flush=True)

def running():
    for p in (ROOT/"proc").glob("[0-9]*/comm"):
        try:
            if p.read_text().strip()=="enigma2":
                return True
        except OSError:
            continue
    return False

def gui():
    init=ROOT/"sbin/init"
    table=ROOT/"etc/inittab"
    if not running():
        print("Keine laufende GUI erkannt. Kein Neustart.")
        return
    if not (os.access(init,os.X_OK) and table.is_file() and
            re.search(r"(?m)^[^#:\n]*:[012356]*3[012356]*:respawn:[^\n]*enigma2",
                      table.read_text(errors="ignore"))):
        print("GUI bitte bei Bedarf über das Receiver-Menü neu starten.")
        return
    if not ask("Keine Aufnahme aktiv? Enigma2-GUI jetzt neu starten?","NEUSTART"):
        print("GUI unverändert. Später im Receiver-Menü neu starten.")
        return
    ignore_signals()
    try:
        subprocess.run([str(init),"4"],check=True,timeout=15)
        for _ in range(30):
            if not running():
                break
            time.sleep(1)
        stopped=not running()
    finally:
        subprocess.run([str(init),"3"],check=True,timeout=15)
    for _ in range(30):
        if running():
            break
        time.sleep(1)
    if stopped and running():
        print("Enigma2-Prozess neu gestartet.")
    else:
        print("GUI-Neustart nicht bestätigt. Receiver prüfen. Kein automatischer weiterer Versuch.")

def main():
    parser=argparse.ArgumentParser(prog="sh installer.sh",usage=HELP,add_help=False,allow_abbrev=False)
    parser.add_argument("-h","--help",action="store_true")
    parser.add_argument("--backup-dir")
    parser.add_argument("--download",action="store_true")
    parser.add_argument("--commit")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--verify",action="store_true")
    mode.add_argument("--list",action="store_true")
    mode.add_argument("--rollback")
    a=parser.parse_args(sys.argv[4:])
    if a.help:
        print(HELP)
        return
    require(not ((a.list or a.rollback is not None) and (a.download or a.commit)),
            "Unvereinbare Optionen. Siehe --help.")
    if a.commit:
        require(re.fullmatch(r"[0-9a-fA-F]{40}",a.commit),"Commit muss 40 Hexzeichen enthalten")
    base=None
    if not a.verify:
        require(os.geteuid()==0,"Für den Receiver ist root erforderlich.")
        if a.rollback is None and not a.list:
            platform()
        else:
            require((ROOT/E2).is_dir(),"Kein Enigma2-System erkannt")
        lock=os.open(str(ROOT/"run/aglare-wqhd.lock"),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Ein Installer ist bereits aktiv.")
        base=storage(a.backup_dir or DEFAULT)
        history=list(entries(base))
        if a.list:
            for d,state in history:
                print(d.name,state)
            if not history:
                print("Keine Sicherungen.")
            return
        pending=[d for d,state in history if state in ("installation","rollback")]
        if a.rollback is not None:
            require(re.fullmatch(SESSION,a.rollback),"Ungültige Rollback-ID")
            session=base/a.rollback
            require(not pending or session in pending,"Zuerst unterbrochenen Vorgang zurückspielen")
            require(dict(history).get(session) in ("installation","rollback","installiert"),
                    "Keine aktive Sicherung mit dieser ID")
            if rollback(session,True):
                gui()
            return
        require(not pending,"Unvollständige Installation. Zuerst --rollback ausführen: "+
                ", ".join(p.name for p in pending))
    if a.verify and a.backup_dir:
        require(os.geteuid()==0,"Für den Sicherungsspeicher ist root erforderlich.")
        base=storage(a.backup_dir)
    folder=base or Path(tempfile.gettempdir())
    source=resolve_source(a.commit)
    usage={}
    room(usage,folder,source["estimate"],1)
    check_room(usage)
    with tempfile.TemporaryFile(dir=str(folder)) as fh:
        fetch(fh,source)
        z,files=package(fh,source)
        with z:
            if a.verify:
                print("Quellprüfung abgeschlossen. Keine Laufzeitdatei geändert.")
                return
            dependencies(z)
            todo=plan(base,z,files)
            if a.check:
                print("Vorprüfung abgeschlossen. Keine Laufzeitdatei geändert.")
                return
            if not todo["changes"]:
                print("Alle %d Dateien sind bereits aktuell." % len(files))
                return
            print("Sicherungsordner:",base)
            if not ask("Image gesichert, keine Aufnahme und keine anderen Änderungen aktiv?","INSTALLIEREN"):
                print("Abgebrochen. Keine Installation.")
                return
            install(base,todo,z,files)
    gui()

for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
    signal.signal(sig,interrupted)
try:
    main()
except (Exception,KeyboardInterrupt) as e:
    print("Fehler:",str(e) or type(e).__name__,file=sys.stderr)
    sys.exit(1)
PYTHON
