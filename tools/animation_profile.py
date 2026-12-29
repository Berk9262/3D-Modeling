"""Motion Brief vor Keyframes, zusätzliche messbare GLB-Clip-Gates. Keine externe API.

python tools/animation_profile.py PROFILE.json
python tools/figur_pruefung.py FIGUR.glb --only rig --motion-profile PROFILE.json --report REPORT.json
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

PROFILES = {"humanoid_biped", "quadruped", "flying", "serpentine", "fantasy_custom", "mechanical"}
TYPES = {"walk", "run", "jump", "idle", "fly", "swim", "crawl", "custom"}
CORE = {"version", "anatomical_profile", "clip_name", "locomotion_type", "loop", "movement_mode",
        "fps", "duration_s", "speed_m_s", "ground_m", "bone_mapping", "contacts", "joint_limits",
        "authoring", "references", "limits"}
OPTIONAL = {"cadence_steps_min", "step_length_m", "stride_length_m", "torso_lean_deg",
            "phase_pairs", "head_stabilization", "hand_anchors", "exceptions", "source_sha256",
            "target_engine", "device_budget"}
HUMAN = {"root", "pelvis", "chest", "head", "thigh_l", "shin_l", "foot_l", "thigh_r", "shin_r", "foot_r",
         "upper_arm_l", "forearm_l", "hand_l", "upper_arm_r", "forearm_r", "hand_r"}
MAX_SAMPLES = 24001


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(v, label, lo=None, hi=None):
    require(type(v) in (float, int) and math.isfinite(v), f"{label}: endliche Zahl erforderlich")
    require((lo is None or v >= lo) and (hi is None or v <= hi), f"{label}: außerhalb des erlaubten Bereichs")
    return float(v)


def word(v, label):
    require(isinstance(v, str) and 0 < len(v.strip()) <= 2000, f"{label}: Text fehlt")
    return v


def fields(obj, required, optional=()):
    require(isinstance(obj, dict) and set(required) <= set(obj) <= set(required) | set(optional),
            f"Felder erwartet: {', '.join(sorted(required))}; zusätzliche unbekannte Felder unzulässig")


def vector(value, label, unit=False):
    require(isinstance(value, list) and len(value) == 3, f"{label}: 3 Komponenten erwartet")
    for v in value:
        finite(v, label)
    if unit:
        require(abs(math.sqrt(sum(v*v for v in value))-1) < .001, f"{label}: normierte Achse erforderlich")


def read(path):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, f"Doppeltes Feld: {k}")
            result[k] = v
        return result
    raw = Path(path).read_bytes()
    require(len(raw) <= 1024*1024, "Profil zu groß (maximal 1 MiB)")
    return validate(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)), hashlib.sha256(raw).hexdigest()


def validate(p):
    fields(p, CORE, OPTIONAL)
    require(type(p["version"]) is int and p["version"] == 1, "Unbekannte Motion-Profilversion")
    require(p["anatomical_profile"] in PROFILES and p["locomotion_type"] in TYPES, "Unbekanntes Bewegungsprofil")
    word(p["clip_name"], "Clipname")
    require(type(p["loop"]) is bool and p["movement_mode"] in ("in_place", "root_motion"), "Loop/Bewegungsmodus ungültig")
    require(type(p["fps"]) is int and 1 <= p["fps"] <= 120, "fps: Ganzzahl 1–120")
    duration = finite(p["duration_s"], "duration_s", .01, 300)
    require(math.ceil(duration*p["fps"]*2)+1 <= MAX_SAMPLES, "Zu langer/dichter Clip, bitte aufteilen")
    speed = finite(p["speed_m_s"], "speed_m_s", -100, 100)
    finite(p["ground_m"], "ground_m")
    mapping = p["bone_mapping"]
    require(isinstance(mapping, dict) and "root" in mapping and len(mapping) <= 256, "Explizites Bone-Mapping mit root erforderlich")
    for role, name in mapping.items():
        word(role, "Rolle"); word(name, "Knochenname")
    require(len(set(mapping.values())) == len(mapping), "Mehrdeutige Zuordnung: Knochen mehrfach belegt")
    if p["anatomical_profile"] == "humanoid_biped":
        require(HUMAN <= set(mapping), "Humanoides Profil: Pflichtknochen fehlen: "+", ".join(sorted(HUMAN-set(mapping))))
        if p["locomotion_type"] in ("walk", "run"):
            cadence = finite(p.get("cadence_steps_min"), "cadence_steps_min", 1, 360)
            step = finite(p.get("step_length_m"), "step_length_m", .001, 10)
            stride = finite(p.get("stride_length_m"), "stride_length_m", .002, 20)
            finite(p.get("torso_lean_deg"), "torso_lean_deg", -90, 90)
            require(abs(abs(speed)-cadence*step/60) <= max(.01, abs(speed)*.05),
                    "Kadenz × Schrittlänge / 60 widerspricht Geschwindigkeit")
            require(abs(stride-2*step) <= .05*stride, "Doppelschrittlänge widerspricht Schrittlänge")
            if p["loop"]:
                cycles = duration*cadence/120
                require(round(cycles) >= 1 and abs(cycles-round(cycles)) <= max(.02,cadence/(120*p["fps"])),
                        "Loopdauer passt nicht zu ganzzahligen Doppelschritten")
    for k in ("cadence_steps_min", "step_length_m", "stride_length_m", "torso_lean_deg"):
        if k in p:
            finite(p[k], k, -90 if k == "torso_lean_deg" else .001, 360 if k == "cadence_steps_min" else 90)
    require(isinstance(p["contacts"], list) and len(p["contacts"]) <= 256, "contacts: Liste erforderlich")
    for item in p["contacts"]:
        fields(item, {"role","start","end","point"})
        require(item["role"] in mapping, "Kontaktrolle nicht im Mapping")
        start, end = finite(item["start"], "start", 0, 1), finite(item["end"], "end", 0, 1)
        require(end-start >= 1/(duration*p["fps"])-1e-8, "Kontaktintervall kürzer als ein Frame oder vertauscht")
        vector(item["point"], "Lokaler Kontaktpunkt")
    if p["locomotion_type"] in ("walk","run","crawl"):
        require(p["contacts"] and abs(speed)>0, "Lokomotion braucht Tempo und geplante Bodenkontakte")
        if p["anatomical_profile"] == "humanoid_biped":
            require({"foot_l","foot_r"} <= {c["role"] for c in p["contacts"]}, "Beide Füße brauchen Kontaktphasen")
        if p["anatomical_profile"] == "quadruped":
            require({"foot_fl","foot_fr","foot_rl","foot_rr"} <= {c["role"] for c in p["contacts"]},
                    "Vierbeiner braucht vier dokumentierte Fußrollen")
    require(isinstance(p["joint_limits"], dict) and p["joint_limits"], "Mindestens ein Gelenkprofil erforderlich")
    for role, limit in p["joint_limits"].items():
        require(role in mapping, "Gelenkrolle nicht im Mapping")
        fields(limit, {"axis","twist_deg","swing_deg","max_deg_s","max_deg_s2"})
        vector(limit["axis"], "Twist-Achse", True)
        pair=limit["twist_deg"]
        require(isinstance(pair, list) and len(pair)==2, "Twist min/max erwartet")
        require(finite(pair[0],"Twist min",-180,180) <= finite(pair[1],"Twist max",-180,180), "Twistgrenzen vertauscht")
        finite(limit["swing_deg"],"Swing",0,180)
        finite(limit["max_deg_s"],"Winkeltempo",0.001,100000)
        finite(limit["max_deg_s2"],"Winkelbeschleunigung",0.001,10000000)
    if p["anatomical_profile"] == "humanoid_biped":
        require((HUMAN-{"root"}) <= set(p["joint_limits"]), "Humanoid: Gelenkgrenzen der Pflichtrollen fehlen")
    fields(p["authoring"], {"biomechanics","stance_recovery","torso_head","follow_through"})
    for k, value in p["authoring"].items(): word(value,k)
    require(isinstance(p["references"], list) and 0<len(p["references"])<=64,"Quellen oder nachvollziehbare Referenz fehlen")
    for r in p["references"]:word(r,"Referenz")
    fields(p["limits"],{"contact_drift_h","contact_height_h","speed_relative"},{"rotation_loop_deg"})
    for k, v in p["limits"].items():finite(v,k,0.00001,180 if k=="rotation_loop_deg" else .25)
    pairs=p.get("phase_pairs",[])
    require(isinstance(pairs,list) and len(pairs)<=32,"phase_pairs: Liste erforderlich")
    for pair in pairs:
        fields(pair,{"driver","follower","lag_deg","tolerance_deg","min_amplitude_deg"})
        require(pair["driver"] in p["joint_limits"] and pair["follower"] in p["joint_limits"] and pair["driver"]!=pair["follower"],"Phasenrollen ohne unterschiedliche Gelenkgrenzen")
        require(p["loop"],"Phasenvergleich verlangt Schleife")
        finite(pair["lag_deg"],"Phasenversatz",-180,180);finite(pair["tolerance_deg"],"Toleranz",.1,180)
        finite(pair["min_amplitude_deg"],"Minimalamplitude",.01,180)
    if "head_stabilization" in p:
        h=p["head_stabilization"];fields(h,{"role","local_direction","world_direction","max_deviation_deg"})
        require(h["role"] in mapping,"Kopfrolle nicht im Mapping")
        vector(h["local_direction"],"Kopfachse",True);vector(h["world_direction"],"Zielrichtung",True)
        finite(h["max_deviation_deg"],"Kopfabweichung",.01,180)
    anchors=p.get("hand_anchors",[])
    require(isinstance(anchors,list) and len(anchors)<=64,"hand_anchors: Liste erforderlich")
    for item in anchors:
        fields(item,{"role","target","point","target_point","start","end","max_distance_h"})
        require(item["role"] in mapping and item["target"] in mapping and item["role"] != item["target"],"Handankerrollen unbekannt")
        vector(item["point"],"Handanker");vector(item["target_point"],"Gegenanker")
        require(finite(item["end"],"Ankerende",0,1)-finite(item["start"],"Ankerstart",0,1) >= 1/(duration*p["fps"])-1e-8,"Ankerintervall zu kurz")
        finite(item["max_distance_h"],"Ankertoleranz",.00001,.25)
    if "exceptions" in p:
        require(isinstance(p["exceptions"],list),"Ausnahmen als Liste begründen")
        for ex in p["exceptions"]:word(ex,"Ausnahme")
    if "source_sha256" in p:
        sha=p["source_sha256"];require(isinstance(sha,str) and len(sha)==64 and all(v in "0123456789abcdef" for v in sha),"Quell-SHA ungültig")
    for k in ("target_engine","device_budget"):
        if k in p: word(p[k],k)
    return p


def angular_distance(a,b):
    import numpy as np
    a,b=np.asarray(a,float),np.asarray(b,float)
    a=a/np.linalg.norm(a,axis=-1,keepdims=True);b=b/np.linalg.norm(b,axis=-1,keepdims=True)
    delta=multiply(conjugate(a),b)
    return np.degrees(2*np.arctan2(np.linalg.norm(delta[...,:3],axis=-1),np.abs(delta[...,3])))


def multiply(a,b):
    import numpy as np
    av,aw=np.asarray(a)[...,:3],np.asarray(a)[...,3:]
    bv,bw=np.asarray(b)[...,:3],np.asarray(b)[...,3:]
    return np.concatenate([aw*bv+bw*av+np.cross(av,bv),aw*bw-np.sum(av*bv,axis=-1,keepdims=True)],axis=-1)


def conjugate(q):
    import numpy as np
    return np.asarray(q)*[-1,-1,-1,1]


def swing_twist(q,axis):
    import numpy as np
    q=np.asarray(q,float);q=q/np.linalg.norm(q,axis=-1,keepdims=True)
    axis=np.asarray(axis,float)
    projection=np.sum(q[...,:3]*axis,axis=-1)
    w=q[...,3];norm=np.hypot(projection,w)
    # 180° swing perpendicular to twist axis makes twist undefined, swing remains 180°.
    twist=np.degrees(2*np.arctan2(np.where(norm<1e-12,0,projection),np.where(norm<1e-12,1,w)))
    twist=(twist+180)%360-180
    swing=np.degrees(2*np.arccos(np.clip(norm,0,1)))
    return swing,twist


def evaluate(glb, body, clip, profile, profile_sha256):
    import numpy as np
    from glb_reader import finding
    p=validate(profile)
    names={}
    for role,name in p["bone_mapping"].items():
        matches=[i for i,n in enumerate(glb.names) if n==name and i in glb.live]
        require(len(matches)==1,f"{role}: Knochen {name} fehlt oder ist mehrdeutig")
        names[role]=matches[0]
    for role in p["joint_limits"]:
        ancestor=names[role]
        while ancestor>=0 and ancestor!=names["root"]:ancestor=glb.parent[ancestor]
        require(ancestor==names["root"], f"{role}: Motion root ist kein Vorfahr")
        require(names[role] not in glb.fixed, f"{role}: Matrix-Knoten kann nicht als lokale neutrale Quaternion geprüft werden")
        require(names[role] in glb.slots, f"{role}: kein exportierter Skin-Knochen")
    length=clip.end-clip.start
    require(length>0,"Motion-Clip ohne Dauer")
    # Include every exported key and dense grid, exact interval boundaries; STEP jumps sampled from the left too.
    n=int(math.ceil(length*p["fps"]*2))+1
    require(n<=MAX_SAMPLES,"Clip zu lang/dicht für Motion-Prüfung")
    boundaries=[0.,1.]
    for item in p["contacts"]+p.get("hand_anchors",[]):boundaries += [item["start"],item["end"]]
    grids=[np.linspace(clip.start,clip.end,n),clip.start+length*np.asarray(boundaries)]
    for keys,_,kind in clip.channels.values():
        grids.append(keys)
        if kind=="STEP":grids.append(keys[1:]-np.minimum(np.diff(keys)*.01,1e-5))
    times=np.unique(np.concatenate(grids));times=times[np.r_[True,np.diff(times)>1e-9]]
    require(len(times)<=MAX_SAMPLES,"Zu viele Motion-Zeitpunkte")
    pose=clip.sample(times);world=glb.world(pose,len(times));dt=np.diff(times)
    report=dict(clip=clip.name,profile_sha256=profile_sha256,profile=p["anatomical_profile"],duration_s=float(length),
                samples=len(times),movement_mode=p["movement_mode"],contacts=[],joints=[],phase_pairs=[],hand_anchors=[],
                intended_authoring=p["authoring"],references=p["references"],exceptions=p.get("exceptions",[]))
    digest=hashlib.sha256()
    for key,(keys,data,kind) in sorted(clip.channels.items()):
        digest.update(repr((key,kind)).encode());digest.update(keys.astype("<f8").tobytes());digest.update(data.astype("<f8").tobytes())
    report["clip_sha256"]=digest.hexdigest()
    found=[]
    def problem(code,role,metric,value,limit,t=None):
        extra={} if t is None else {"time_s":float(t),"frame":round((float(t)-clip.start)*p["fps"])}
        found.append(finding("animation",code,"problem",f"Clip {clip.name} / {role}",
                             f"{metric}: {value:.5g}, erlaubt {limit:.5g}",
                             "Motion Brief, Keyframes und Rig prüfen, anschließend erneut backen.",
                             value=float(value),limit=float(limit),**extra))
    if abs(length-p["duration_s"])>1/p["fps"]+.00001:problem("motion_duration","Dauer","Dauerabweichung (s)",abs(length-p["duration_s"]),1/p["fps"])
    speed=p["speed_m_s"];height=body.height;limits=p["limits"]
    root=world[:,names["root"],:3,3];travel=root[-1]-root[0]
    actual=float(travel[2]/length);side=abs(float(travel[0]))
    report.update(root_travel_m=travel.tolist(),root_speed_m_s=actual,expected_speed_m_s=speed)
    if p["movement_mode"]=="in_place":
        err=float(np.linalg.norm(travel[[0,2]])/height)
        if err>limits["contact_drift_h"]:problem("motion_root_mode","root","Eigenbewegung in in_place (H)",err,limits["contact_drift_h"])
    else:
        err=abs(actual-speed)/max(abs(speed),.02)
        if err>limits["speed_relative"]:problem("motion_speed","root","Vorschubabweichung",err,limits["speed_relative"])
        if side/height>limits["contact_drift_h"]:problem("motion_side_root","root","Seitlicher Vorschub (H)",side/height,limits["contact_drift_h"])
    def point(role,local):return np.einsum("tij,j->ti",world[:,names[role],:3,:3],local)+world[:,names[role],:3,3]
    def selected(item):
        return np.flatnonzero((times>=clip.start+length*item["start"]-1e-10)&(times<=clip.start+length*item["end"]+1e-10))
    for item in p["contacts"]:
        idx=selected(item);track=point(item["role"],item["point"])[idx].copy()
        if p["movement_mode"]=="in_place":track[:,2]+=speed*(times[idx]-clip.start)
        drift=np.linalg.norm((track-track[0])[:,[0,2]],axis=1)/height
        vertical=np.abs(track[:,1]-p["ground_m"])/height
        worst=int(drift.argmax());high=int(vertical.argmax())
        row=dict(role=item["role"],start=item["start"],end=item["end"],drift_h=float(drift[worst]),
                 drift_mm=float(drift[worst]*height*1000),height_error_h=float(vertical[high]),
                 worst_s=float(times[idx[worst]]),samples=len(idx))
        report["contacts"].append(row)
        if drift[worst]>limits["contact_drift_h"]+1e-8:problem("motion_contact_drift",item["role"],"Geplanter Kontakt rutscht (H)",drift[worst],limits["contact_drift_h"],times[idx[worst]])
        if vertical[high]>limits["contact_height_h"]+1e-8:problem("motion_contact_height",item["role"],"Kontaktpunkt nicht am Boden (H)",vertical[high],limits["contact_height_h"],times[idx[high]])
    twists={}
    # Actual key velocity/acceleration uses regular sampling plus every key for range / true STEP jump.
    regular=np.linspace(clip.start,clip.end,n);regular_pose=clip.sample(regular)
    for role,limit in p["joint_limits"].items():
        node=names[role];rest=glb.trs[node][1];q=pose.get((node,"rotation"),np.tile(rest,(len(times),1)))
        require(np.all(np.linalg.norm(q,axis=-1)>1e-10),f"{role}: Null-Quaternion")
        rel=multiply(conjugate(rest),q)
        swing,twist=swing_twist(rel,limit["axis"])
        low,high=limit["twist_deg"];err=np.maximum.reduce([low-twist,twist-high,swing-limit["swing_deg"],np.zeros(len(times))])
        k=int(err.argmax())
        if err[k]>.01:problem("motion_joint_range",role,"Gelenkgrenze überschritten (Grad)",err[k],0,times[k])
        rq=regular_pose.get((node,"rotation"),np.tile(rest,(len(regular),1)))
        delta=angular_distance(q[:-1],q[1:]);denom=np.maximum(dt,1e-9)
        vel=delta/denom;v=int(vel.argmax())
        if vel[v]>limit["max_deg_s"]+.01:problem("motion_rotation_velocity",role,"Winkeltempo (Grad/s)",vel[v],limit["max_deg_s"],times[v+1])
        # Rotation-vector derivative keeps direction; speed magnitudes alone miss sudden reversal.
        dq=multiply(conjugate(rq[:-1]),rq[1:]);dq=dq/np.linalg.norm(dq,axis=-1,keepdims=True)
        dq=np.where(dq[:,3:]<0,-dq,dq);vlen=np.linalg.norm(dq[:,:3],axis=1)
        angles=np.degrees(2*np.arctan2(vlen,dq[:,3]))
        omega=(dq[:,:3]/np.maximum(vlen[:,None],1e-12))*angles[:,None]/np.diff(regular)[:,None]
        acc=np.linalg.norm(np.diff(omega,axis=0),axis=1)/np.diff(regular)[:-1]
        a=int(acc.argmax()) if len(acc) else 0;maxacc=float(acc[a]) if len(acc) else 0.
        if maxacc>limit["max_deg_s2"]+.01:problem("motion_rotation_acceleration",role,"Winkelbeschleunigung (Grad/s²)",maxacc,limit["max_deg_s2"],regular[a+1])
        if p["loop"]:
            seam=float(angular_distance(q[0],q[-1]))
            seam_limit=limits.get("rotation_loop_deg",1.)
            if seam>seam_limit:problem("motion_rotation_loop",role,"Lokaler Rotationssprung am Loop (Grad)",seam,seam_limit,times[-1])
        _,twists[role]=swing_twist(multiply(conjugate(rest),rq),limit["axis"])
        report["joints"].append(dict(role=role,twist_min=float(twist.min()),twist_max=float(twist.max()),swing_max=float(swing.max()),
                                     range_excess_deg=float(err[k]),max_velocity_deg_s=float(vel[v]),max_acceleration_deg_s2=maxacc,
                                     worst_range_s=float(times[k]),worst_velocity_s=float(times[v+1]),limits=limit))
    for pair in p.get("phase_pairs",[]):
        a,b=(np.unwrap(np.radians(twists[pair[key]][:-1])) for key in ("driver","follower"))
        harmonic=lambda x:np.sum((x-x.mean())*np.exp(-2j*np.pi*np.arange(len(x))/len(x)))
        fa,fb=harmonic(a),harmonic(b);amplitude=min(abs(fa),abs(fb))*2/len(a)*180/np.pi
        lag=float((np.degrees(np.angle(fa)-np.angle(fb))+180)%360-180)
        err=abs((lag-pair["lag_deg"]+180)%360-180)
        report["phase_pairs"].append(dict(driver=pair["driver"],follower=pair["follower"],lag_deg=lag,amplitude_deg=float(amplitude),error_deg=float(err)))
        if amplitude<pair["min_amplitude_deg"]:problem("motion_phase_unmeasurable",pair["follower"],"Phasenamplitude zu gering",pair["min_amplitude_deg"]-amplitude,0)
        elif err>pair["tolerance_deg"]:problem("motion_phase_alignment",pair["follower"],"Phasenabweichung (Grad)",err,pair["tolerance_deg"])
    if "head_stabilization" in p:
        h=p["head_stabilization"];axis=np.einsum("tij,j->ti",world[:,names[h["role"]],:3,:3],h["local_direction"])
        axis/=np.maximum(np.linalg.norm(axis,axis=1,keepdims=True),1e-12)
        deviation=np.degrees(np.arccos(np.clip(axis@np.asarray(h["world_direction"]),-1,1)))
        k=int(deviation.argmax());report["head_max_deviation_deg"]=float(deviation[k])
        if deviation[k]>h["max_deviation_deg"]:problem("motion_head_aim",h["role"],"Kopf-Blickabweichung (Grad)",deviation[k],h["max_deviation_deg"],times[k])
    for h in p.get("hand_anchors",[]):
        idx=selected(h);err=np.linalg.norm(point(h["role"],h["point"])[idx]-point(h["target"],h["target_point"])[idx],axis=1)/height
        k=int(err.argmax());report["hand_anchors"].append(dict(role=h["role"],target=h["target"],distance_h=float(err[k]),worst_s=float(times[idx[k]])))
        if err[k]>h["max_distance_h"]:problem("motion_hand_anchor",h["role"],"Anker löst sich (H)",err[k],h["max_distance_h"],times[idx[k]])
    report["ok"]=not found;report["findings"]=found
    return report,found


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("profile",type=Path);args=parser.parse_args()
    try:
        p,sha=read(args.profile);print(json.dumps({"ok":True,"clip":p["clip_name"],"profile_sha256":sha},ensure_ascii=False))
    except (ValueError,OSError,TypeError,KeyError) as e:
        print(f"Motion Brief ungültig: {e}",file=sys.stderr);return 2
    return 0

if __name__=="__main__":
    sys.exit(main())
