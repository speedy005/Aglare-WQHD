#!/bin/sh
# Aglare-WQHD | openATV 8.1 | BusyBox ash
# Nur die URL nach Rechtefreigabe ersetzen. Der Paket-Hash bleibt fest.
# Hilfe: sh installer.sh --help
set -eu
umask 077
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
URL='https://github.com/GITHUB_OWNER/GITHUB_REPOSITORY/releases/download/RELEASE_TAG/Aglare-WQHD-openATV-8.1-Complete.zip'
SHA256='f7537a03034d3ff311f0491e7f392bdad07832afae8345b738d864ee41b1c3ef'
command -v python3 >/dev/null 2>&1 || { echo 'Python 3 fehlt.' >&2; exit 1; }
exec python3 -I -B -X utf8 - "$0" "$URL" "$SHA256" "$@" <<'PYTHON'
import os, sys, re, stat, time, signal, json, zipfile, hashlib, tempfile, fcntl
import argparse, subprocess, importlib.util
from pathlib import Path

SCRIPT, URL, PIN = sys.argv[1:4]
ROOT = Path("/")
NAME = "Aglare-WQHD-openATV-8.1-Complete.zip"
SIZE = 74053739
E2 = "usr/lib/enigma2/python/"
COMP = E2 + "Components/"
PLUG = E2 + "Plugins/Extensions/"
SKIN = "usr/share/enigma2/Aglare-WQHD/"
PREFIX = (SKIN, PLUG+"Aglare/", COMP+"Renderer/", COMP+"Converter/")
MAIN = SKIN+"skin.xml"
WEB = PLUG+"Aglare/webui.py"
RUN = "Dokumentation/Laufzeit.sha256"
MIB = 1024*1024
RESERVE = 16*MIB
CHUNK = 128*1024
SESSION = r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}"
DEFAULT = "/home/root/aglare-backups"
HELP = """Aglare-WQHD für openATV 8.1. Die ZIP und persönliche Einstellungen bleiben erhalten.

  sh installer.sh --verify [ZIP]    Nur Paket, Dateiliste und SHA256 prüfen
  sh installer.sh --check [ZIP]     Zusätzlich Image, Abhängigkeiten und Platz prüfen
  sh installer.sh [ZIP]             Lokal installieren, Bestätigung INSTALLIEREN
  sh installer.sh --download        Von der eingetragenen GitHub-URL installieren
  sh installer.sh --list            Sicherungskennungen anzeigen
  sh installer.sh --rollback ID     Sicherung prüfen und zurückspielen

Ohne Pfad wird die ZIP neben installer.sh verwendet. Kein automatischer Download.
--download lässt sich mit --check oder --verify kombinieren.
Sicherungen liegen in /home/root/aglare-backups. Alternativ bei jedem Aufruf
--backup-dir /media/hdd/aglare-backups für ein eingehängtes Linux-Laufwerk angeben.
Der Download benötigt vorübergehend zusätzlich rund 71 MiB im Sicherungsspeicher.
Nur ohne laufende Aufnahme, Aktualisierung oder WebUI-Änderung installieren.
Die Sicherung betrifft nur betroffene Dateien. Vorher ein komplettes Image sichern.
Bei Abbruch zuerst --list und --rollback ID im selben Sicherungsordner ausführen.
Die GUI wird nur nach Eingabe von NEUSTART neu gestartet. Keine Skin-Aktivierung.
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

def relative(n):
    return (isinstance(n,str) and n.startswith(PREFIX) and "\\" not in n
            and not any(x in ("",".","..") for x in n.split("/")))

def snapshot(p):
    parent(p)
    st = inspect(p)
    if not st:
        return None
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and not st.st_mode & 0o7000,
            "Ungeeignetes Dateiziel: "+str(p))
    return [checksum(p),st.st_size,stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid,st.st_mtime_ns]

def atomic(p, stream, expected, old=None):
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
            os.fchmod(out.fileno(),old[2] if old else 0o644)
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

def fetch(f):
    import ssl, urllib.request, urllib.parse
    require(not any(t in URL for t in ("GITHUB_OWNER","GITHUB_REPOSITORY","RELEASE_TAG"))
            and re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/releases/download/[\w.-]+/"+re.escape(NAME),URL),
            "GitHub-URL ist ein Platzhalter oder ungültig. Lokale ZIP verwenden.")
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            u = urllib.parse.urlsplit(newurl)
            require(u.scheme=="https" and u.netloc in (
                "github.com","release-assets.githubusercontent.com","objects.githubusercontent.com",
                "github-releases.githubusercontent.com"), "Unerlaubte Download-Weiterleitung")
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    client = urllib.request.build_opener(Redirect(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    start = time.monotonic()
    with client.open(URL,timeout=30) as resp:
        require(resp.status==200 and int(resp.headers.get("Content-Length",SIZE))==SIZE,
                "Ungültige Download-Antwort oder Größe")
        while True:
            require(time.monotonic()-start<600,"Download-Zeit überschritten")
            block = resp.read(CHUNK)
            if not block:
                break
            require(f.tell()+len(block)<=SIZE,"Download zu groß")
            f.write(block)
    f.flush()
    f.seek(0)

def package(f):
    require(os.fstat(f.fileno()).st_size==SIZE and digest(f)==PIN,
            "ZIP-Größe oder SHA256 stimmt nicht")
    z = zipfile.ZipFile(f)
    names = set(z.namelist())
    require(len(names)==len(z.infolist())==2965, "ZIP-Eintragszahl stimmt nicht")
    def manifest(name):
        lines=z.read(name).decode().splitlines()
        items={line[66:]:line[:64] for line in lines}
        require(len(lines)==len(items) and all(line[64:66]=="  " for line in lines),
                "Ungültige Prüfliste")
        return items
    allfiles = manifest("SHA256SUMS")
    runtime = manifest(RUN)
    require(set(allfiles)==names-{"SHA256SUMS"} and len(runtime)==2947
            and runtime=={k:v for k,v in allfiles.items() if k.startswith("usr/")}
            and all(relative(k) for k in runtime), "Ungültiger Installationsumfang")
    require(runtime[MAIN]=="3f1c63dc6fdaec84c8cbc26574fcf8cfed8b579dc54b09d95e2084fcfb4a9876"
            and runtime[WEB]=="eda4cb2aac9bb35df7e6a48aa120601ee6612c1bd79e6677d8d78a197cf823b3",
            "Falsche skin.xml oder webui.py")
    for n,h in allfiles.items():
        with z.open(n) as src:
            require(digest(src)==h, "Paketinhalt fehlerhaft: "+n)
    print("ZIP-SHA256, 2.965 Einträge und 2.947 Laufzeitdateien geprüft.")
    return z,runtime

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
    for row in z.read("Dokumentation/Module.tsv").decode().splitlines()[1:]:
        n,origin,refs=row.split("\t")
        if origin=="im Paket" or module(n):
            continue
        core=MAIN[len("usr/share/enigma2/"):] in refs and origin in ("Image","Bytecode")
        target=missing if core or n.endswith("/FNCpiLayInfo.py") else optional
        target.append(Path(n).stem)
    graphics=sum(not (ROOT/p.lstrip("/")).is_file() for p in
                 z.read("Dokumentation/Optionale-Grafiken.txt").decode().splitlines())
    if optional:
        print("Fehlende Zusatzmodule, betroffene Ansichten meiden:",", ".join(sorted(set(optional))))
    print("Fehlende optionale Grafiken:",graphics,"von 20. Ausweichvorlagen enthalten.")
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
    return dict(package=PIN,changes=changes,dirs=sorted(str(d.relative_to(ROOT)) for d in dirs))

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
    require(plan["package"]==PIN and 0<len(plan["changes"])<=2947,"Falscher Sicherungsstand")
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
                atomic(ROOT/n,src,h)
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
    print("Installation geprüft: 2947/2947. Rollback-ID:",session.name,flush=True)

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
    parser.add_argument("--backup-dir",default=DEFAULT)
    parser.add_argument("--download",action="store_true")
    parser.add_argument("zip",nargs="?")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--verify",action="store_true")
    mode.add_argument("--list",action="store_true")
    mode.add_argument("--rollback")
    a=parser.parse_args(sys.argv[4:])
    if a.help:
        print(HELP)
        return
    require(not (a.download and a.zip) and not ((a.list or a.rollback is not None)
            and (a.zip or a.download)),"Unvereinbare Optionen. Siehe --help.")
    if a.download:
        require(not any(t in URL for t in ("GITHUB_OWNER","GITHUB_REPOSITORY","RELEASE_TAG")),
                "GitHub-Platzhalter ist inaktiv. ZIP neben installer.sh legen.")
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
        base=storage(a.backup_dir)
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
    if a.download:
        folder=base or Path(tempfile.gettempdir())
        usage={}
        room(usage,folder,SIZE,1)
        check_room(usage)
        fh=tempfile.TemporaryFile(dir=str(folder))
    else:
        src=Path(a.zip) if a.zip else Path(SCRIPT).resolve().with_name(NAME)
        require(src.is_file(),"Lokale ZIP fehlt: "+str(src))
        fh=src.open("rb")
    with fh:
        if a.download:
            fetch(fh)
        z,files=package(fh)
        with z:
            if a.verify:
                return
            dependencies(z)
            todo=plan(base,z,files)
            if a.check:
                print("Vorprüfung abgeschlossen. Keine Laufzeitdatei geändert.")
                return
            if not todo["changes"]:
                print("Alle 2947 Dateien sind bereits aktuell.")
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
