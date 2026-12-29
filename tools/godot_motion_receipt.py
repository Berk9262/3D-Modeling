"""Measure explicit planted contacts in the actual Godot AnimationPlayer after GLB import.

python tools/godot_motion_receipt.py FIGUR.glb MOTION.json REPORT.json [--godot EXECUTABLE]
Isolated animation playback and code/root translation only; not a terrain or collision test.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import animation_profile
import glb_reader
import jolt
import godot_receipt


def checks(record,p):
    rows=record.get("contacts",[])
    specs=p["contacts"]
    valid=len(rows)==len(specs)
    if valid:
        for a,b in zip(rows,specs):
            valid &= (a.get("role")==b["role"] and math.isclose(a.get("start",-1),b["start"])
                      and math.isclose(a.get("end",-1),b["end"]) and a.get("samples",0)>=2
                      and 0<=a.get("drift_h",math.inf)<=p["limits"]["contact_drift_h"]
                      and 0<=a.get("height_h",math.inf)<=p["limits"]["contact_height_h"])
    travel=record.get("root_travel_m",math.inf)
    expected=p["duration_s"]*p["speed_m_s"]
    return dict(godot4=str(record.get("engine","")).startswith("4."),jolt=jolt.backend_ok(record.get("physics",{})),
                clip=record.get("clip")==p["clip_name"] and abs(record.get("duration_s",-99)-p["duration_s"])<=1/p["fps"]+.001,
                playback=record.get("pose_changed") is True,
                loop=record.get("loop_mode")==int(p["loop"]),contacts=bool(valid),
                movement=math.isfinite(travel) and abs(travel-expected)<=max(.01,abs(expected)*p["limits"]["speed_relative"]))


def probe(data,p,editor,base_dir):
    with godot_receipt.import_directory(base_dir) as base:
        project=base/"project";project.mkdir()
        (project/"project.godot").write_text(jolt.project_text("MotionCheck")+'\n[debug]\nfile_logging/enable_file_logging=false\n',encoding="utf-8")
        (project/"character.glb").write_bytes(data)
        (project/"motion.json").write_text(json.dumps(p),encoding="utf-8")
        for script in ("godot_motion_probe.gd","jolt_probe.gd"):shutil.copyfile(Path(__file__).with_name(script),project/script)
        if os.name=="nt" and ((editor.parent/"_sc_").exists() or (editor.parent/"._sc_").exists()):
            shutil.copyfile(editor,base/"godot.exe");editor=base/"godot.exe";(base/"_sc_").touch()
        env=os.environ.copy()
        for key in ("XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME","APPDATA","LOCALAPPDATA"):env[key]=str(base/key)
        for args in (["--import"],["--script","res://godot_motion_probe.gd"]):
            result=subprocess.run([str(editor),"--headless","--path",str(project),"--log-file",str(base/"check.log"),*args],
                                  cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            if result.returncode:
                raise RuntimeError(result.stdout.decode("utf-8","replace")[-2000:])
        return json.loads((project/"motion_probe.json").read_text(encoding="utf-8"))


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("glb",type=Path);cli.add_argument("profile",type=Path);cli.add_argument("report",type=Path);cli.add_argument("--godot")
    args=cli.parse_args(argv)
    if args.report.suffix.lower()!=".json" or args.report.resolve() in (args.profile.resolve(),args.glb.resolve()):cli.error("Separate JSON-Ausgabe erforderlich")
    report={"scope":"isolated_godot_playback_flat_code_or_root","ok":False}
    try:
        p,sha=animation_profile.read(args.profile)
        data=args.glb.read_bytes();godot_receipt.glb_info(data)
        g=glb_reader.read(args.glb)
        height=max(float(part.world[:,1].max()) for part in g.parts)-min(float(part.world[:,1].min()) for part in g.parts)
        if not math.isfinite(height) or height<=0:raise ValueError("Keine positive Figurhöhe")
        args.report.parent.mkdir(parents=True,exist_ok=True)
        record=probe(data,dict(p,_height_m=height),jolt.editor_path(args.godot),args.report.parent.resolve())
        report.update(record,sha256=hashlib.sha256(data).hexdigest(),profile_sha256=sha,checks=checks(record,p))
        report["ok"]=all(report["checks"].values());status=0 if report["ok"] else 1
        print("PASS" if not status else "FAIL",*[k for k,v in report["checks"].items() if not v])
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.TimeoutExpired) as e:
        print(str(e),file=sys.stderr);report["error"]=str(e);status=2
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    return status

if __name__=="__main__":sys.exit(main())
