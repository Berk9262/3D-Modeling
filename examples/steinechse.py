"""Kleine Steinechse aus den Bausteinen: Form, Platten, UV, Material, Rig und Gang in einem Lauf.

blender -b --factory-startup --python examples/steinechse.py -- --out .local/steinechse [--textur 1024] [--ohne-backen]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bausteine import abwicklung as A  # noqa: E402
from bausteine import bewegung as W  # noqa: E402
from bausteine import form as F  # noqa: E402
from bausteine import platten as P  # noqa: E402
from bausteine import skelett as K  # noqa: E402
from bausteine import stein as T  # noqa: E402
from bausteine.auge import Auge  # noqa: E402

SKALA = .004  # Meter je Einheit

# 1. Messreihen: Lage von vorn (-) nach hinten (+), Oberkante, Unterkante, halbe Breite
LAGE = [-150, -130, -100, -70, -40, 0, 45, 85, 120, 155, 190, 215]
OBEN = [62, 74, 86, 84, 82, 90, 88, 76, 62, 48, 38, 33]
UNTEN = [40, 34, 30, 34, 30, 26, 27, 32, 32, 28, 26, 26]
BREITE = [16, 25, 33, 30, 34, 42, 40, 30, 21, 13, 7, 4]
BEINE = {"vorn": dict(huefte=(30, -34, 52), knie=(46, -20, 34), knoechel=(52, -30, 13), spitze=(56, -52, 2)),
         "hinten": dict(huefte=(28, 58, 52), knie=(45, 44, 34), knoechel=(50, 60, 13), spitze=(54, 38, 2))}


def formen():
    rumpf = F.rumpf(LAGE, OBEN, UNTEN, BREITE, .46, rundung=2.0, rundung_unten=2.2, kuppe_vorn=14, kuppe_hinten=8)
    auge = Auge((21, -118, 66), 8.5, (.80, -.55, .10))
    kopf = auge.einsetzen(F.verbinden(rumpf, F.gespiegelt(F.kette([(12, -136, 72), (21, -119, 78), (25, -98, 80)], [4, 7, 5])), weich=6))
    beine = {}
    for name, b in BEINE.items():
        fuss = F.ellipsoid((b["knoechel"][0]+2, b["knoechel"][1]-9, 7), (13, 19, 9))
        bein = F.verbinden(F.kette([b["huefte"], b["knie"], b["knoechel"]], [17, 13, 10]), fuss, weich=7)
        beine[name] = F.schneiden(bein, lambda x, y, z: -z, weich=3)
    alles = F.gespiegelt(F.verbinden(kopf, F.verbinden(beine["vorn"], beine["hinten"]), weich=8))
    return rumpf, beine, auge, alles


def teile(rumpf):
    schuppen, krallen = P.Sammler(), P.Sammler()
    for nr, y in enumerate(range(-76, 200, 21)):
        zc = float(np.interp(y, LAGE, (np.array(OBEN)+UNTEN)/2))
        p, s = P.querschnitt(rumpf, (0, y, zc), 0, math.radians(105), 40, 120)
        breite = max(min(27, s[-1]*.62), 9)
        for k, x in enumerate(np.arange(0 if nr % 2 else breite*.44, s[-1]*.92, breite*.88)):
            q = P.auf_bogen(p, s, x)
            for seite in ((1, -1) if x > 0 else (1,)):
                P.platte(schuppen, rumpf, q*[seite, 1, 1], (seite*.1, 1, -.25), breite, 29, 4.2,
                         zufall=np.random.default_rng(100*nr+k), hoechstrest=.5)  # an der Schwanzspitze trägt nichts mehr
    for b in BEINE.values():
        for dx in (-9, 0, 9):
            for seite in (1, -1):
                x, y = b["knoechel"][0]+2+dx, b["knoechel"][1]-20-(3 if dx == 0 else 0)
                P.horn(krallen, [(seite*x, y, 9), (seite*x, y-6, 9), (seite*x, y-12, 5), (seite*x, y-16, 1.5)],
                       [8, 9, 6], [9, 10, 6], ecken=8, boden=.3)
    return schuppen.objekt("Schuppen"), krallen.objekt("Krallen", winkel=48)


def bauen(vierecke=5200):
    rumpf, beine, auge, alles = formen()
    haut = F.netz("Haut", alles, ((-85, 85), (-175, 230), (-4, 100)), 2.4, vierecke)
    c = K.punkte(haut)
    hell = np.interp(c[:, 1], LAGE, np.array(UNTEN)+(np.array(OBEN)-UNTEN)*.30)
    am_bein = np.minimum(*(b(np.abs(c[:, 0]), c[:, 1], c[:, 2]) for b in beine.values()))
    maske = np.clip(np.minimum(.5+(hell-c[:, 2])/8, .5+(am_bein-4)/6), 0, 1)
    haut.data.attributes.new("maske", "FLOAT", "POINT").data.foreach_set("value", maske.astype(np.float32))
    schuppen, krallen = teile(rumpf)
    return dict(haut=haut, schuppen=schuppen, krallen=krallen, augen=auge.augaepfel()), beine, auge, rumpf


def uvs(o, beine):
    def region(c, n):
        links = np.where(c[:, 0] > 0, 0, 10)
        # Die Naht läuft durch die Beinansätze. So bleibt jede Rumpfinsel ohne Löcher und klappt nicht um.
        mitte = np.interp(c[:, 1], LAGE, np.array(UNTEN)+(np.array(OBEN)-UNTEN)*.42)
        r = links+np.where(c[:, 2] < mitte, 7, 0)
        for nr, b in enumerate(beine.values()):
            am = b(np.abs(c[:, 0]), c[:, 1], c[:, 2]) < 1.0
            r = np.where(am, links+1+nr*3+(np.abs(c[:, 0]) > 46), r)
            r = np.where(am & (c[:, 2] < 2) & (n[:, 2] < -.75), links+3+nr*3, r)
        return r
    A.naehte(o["haut"], region)
    A.abwickeln(o["haut"])
    for k in ("schuppen", "krallen"):
        A.naehte_aus_inseln(o[k])
        A.abwickeln(o[k])
    for a in o["augen"]:
        s = 1 if a.name.endswith("L") else -1
        A.naehte(a, lambda c, n, s=s: (c[:, 0]*s > 21).astype(int))
        A.abwickeln(a)
    liste = [o["haut"], o["schuppen"], o["krallen"], *o["augen"]]
    for x in liste:
        A.gleiche_dichte(x, 1.6 if x in o["augen"] else 1.0)
    werte = {x.name: A.verzerrung(x) for x in liste}
    A.packen(liste, 1024, 5)
    return liste, werte


def stoffe(o, auge):
    haut = ((112, 104, 88), (84, 77, 66), (140, 131, 112), (164, 154, 134), (150, 110, 80), (40, 34, 30), (150, 140, 120))
    bauch = ((176, 164, 140), (146, 134, 114), (198, 188, 164), (206, 196, 174), (160, 128, 100), (80, 68, 58), (120, 108, 92))
    fuer = {"haut": T.gemischt("Haut", "maske", (T.stein, (haut, dict(zelle=14, ader_breite=.4))), (T.stein, (bauch, dict(zelle=16, ader_breite=.4)))),
            "schuppen": T.stein("Schuppen", *haut, zelle=14, kippung=.14, platten=True, verdeckung_weite=9, ader_breite=.35),
            "krallen": T.horn("Krallen", (70, 62, 56), (120, 108, 96), (172, 160, 144), (36, 30, 28)),
            "augen": T.auge("Auge", auge.mitte, auge.blick, auge.quer, auge.hoch, (150, 84, 12), (226, 160, 30), (250, 210, 90), (70, 34, 8), (255, 250, 235))}
    for k, m in fuer.items():
        for x in (o[k] if isinstance(o[k], list) else [o[k]]):
            x.data.materials.clear()
            x.data.materials.append(m)


def rig(o, liste, beine, auge, rumpf, bilder):
    k = [("wurzel", None, (0, 0, 0), (0, -30, 0), (0, 0, 1)),
         ("becken", "wurzel", (0, 62, 58), (0, 18, 60), (0, 0, 1)),
         ("brust", "becken", (0, 18, 60), (0, -52, 58), (0, 0, 1)),
         ("hals", "brust", (0, -52, 58), (0, -84, 58), (0, 0, 1)),
         ("kopf", "hals", (0, -84, 58), (0, -148, 54), (0, 0, 1))]
    for s, n in ((1, "L"), (-1, "R")):
        k.append((f"auge.{n}", "kopf", tuple(auge.mitte*[s, 1, 1]), tuple((auge.mitte+auge.blick*10)*[s, 1, 1]), (0, 0, 1)))
    eltern = "becken"
    for i, (a, b) in enumerate(((66, 105), (105, 145), (145, 180), (180, 216))):
        k.append((f"schwanz{i+1}", eltern, (0, a, 50-6*i), (0, b, 44-5*i), (0, 0, 1)))
        eltern = f"schwanz{i+1}"
    for s, n in ((1, "L"), (-1, "R")):
        for v, b in BEINE.items():
            p = {a: (q[0]*s, q[1], q[2]) for a, q in b.items()}
            k += [(f"{v}_ober.{n}", "brust" if v == "vorn" else "becken", p["huefte"], p["knie"], (0, 1, 0)),
                  (f"{v}_unter.{n}", f"{v}_ober.{n}", p["knie"], p["knoechel"], (0, 1, 0)),
                  (f"{v}_fuss.{n}", f"{v}_unter.{n}", p["knoechel"], p["spitze"], (0, 0, 1))]
    r = K.armatur("EchseRig", k, SKALA)
    c = K.punkte(o["haut"])
    x = np.abs(c[:, 0])
    teile_g, rest = [], np.ones(len(c))
    for v, form in beine.items():
        anteil = K.weich(.5+(rumpf(x, c[:, 1], c[:, 2])-form(x, c[:, 1], c[:, 2]))/12+(x-34)/50)
        anteil = anteil*(np.abs(c[:, 1]-BEINE[v]["huefte"][1]) < 48)
        for n, seite in (("L", c[:, 0] > 0), ("R", c[:, 0] <= 0)):
            teile_g.append((anteil*seite*rest, K.kette(-c[:, 2], (-34, -14), [f"{v}_{t}.{n}" for t in ("ober", "unter", "fuss")], (8, 5))))
        rest = rest*(1-anteil)
    teile_g.append((rest, K.kette(c[:, 1], (-84, -52, 18, 70, 105, 145, 180),
                                  ["kopf", "hals", "brust", "becken", "schwanz1", "schwanz2", "schwanz3", "schwanz4"], 13)))
    w, namen = K.mischen(teile_g)
    w = K.zuweisen(o["haut"], K.glaetten(o["haut"], w, 6), namen)
    gw, _, _ = K.starr_je_teil(o["schuppen"], c, w)
    K.zuweisen(o["schuppen"], gw, namen)
    m, t = K.starr_je_teil(o["krallen"], c, w)[1:]
    fuesse = ["vorn_fuss.L", "vorn_fuss.R", "hinten_fuss.L", "hinten_fuss.R"]
    g = np.zeros((len(t), 4))
    g[np.arange(len(t)), (m[t][:, 1] > 0)*2+(m[t][:, 0] < 0)] = 1
    K.zuweisen(o["krallen"], g, fuesse)
    for a in o["augen"]:
        K.zuweisen(a, np.ones((len(a.data.vertices), 1)), ["auge."+a.name[-1]])
    if bilder:
        stoff = T.fertigmaterial("Steinechse", bilder)
        for x in liste:
            x.data.materials.clear()
            x.data.materials.append(stoff)
    return r, K.verbinden(liste, r, "Steinechse", SKALA)


def gang(r, netz, dauer=.8, stand=.62, schritt=44, fps=30):
    """Kreuzgang: Jede Pfote steht fest auf dem Boden, solange sie trägt."""
    phasen = {("hinten", "L"): 0, ("vorn", "L"): .27, ("hinten", "R"): .5, ("vorn", "R"): .77}
    ruhe = W.Figur(r)
    sohlen = {(v, k): W.sohle(netz, r, f"{v}_fuss.{k}") for v, k in phasen}

    def pose(t, f):
        p, w = t/dauer, 2*math.pi*t/dauer
        for (v, k), ph in phasen.items():
            n = f"{v}_fuss.{k}"
            y, h, neig = W.fussweg(p+ph, stand, schritt*SKALA, 11*SKALA, 22, -8)
            weg = np.array([0, y, h])
            dreh = (ruhe.ende[n] if neig >= 0 else ruhe.kopf[n])*[1, 1, 0]+weg
            ziel, d = W.abgerollt(ruhe.kopf[n]+weg, dreh, neig, sohlen[v, k])
            f.bein(f"{v}_ober.{k}", f"{v}_unter.{k}", n, ziel, (.4 if k == "L" else -.4, 1 if v == "vorn" else -1, 0), d)
        f.versatz["becken"] = np.array([2*math.sin(w-.5), 0, -5+1.2*math.cos(2*w)])*SKALA
        f.dreh["becken"] = W.drehung(roll=2*math.sin(w), gier=6*math.cos(w-.3))
        f.dreh["brust"] = W.drehung(gier=-9*math.cos(w-.1), roll=-2.5*math.sin(w))
        f.dreh["hals"], f.dreh["kopf"] = W.drehung(gier=4*math.cos(w)), W.drehung(gier=4*math.cos(w-.3), nick=2*math.sin(2*w))
        for i in range(4):
            f.dreh[f"schwanz{i+1}"] = W.drehung(gier=-(6+3*i)*math.cos(w-.6-.7*i))
    act, m = W.schreiben(r, "Walk", round(dauer*fps), pose, fps, True)
    tempo = schritt*SKALA/(stand*dauer)
    rutsch = 0.0
    for (v, k), ph in phasen.items():
        p = np.array([w[f"{v}_fuss.{k}"][:3, 3] for w in m["wege"][:-1]])
        q = (np.arange(len(p))/len(p)+ph) % 1
        fest = q < stand*.70
        fest &= np.roll(fest, -1)
        d = (np.roll(p, -1, 0)-p)*fps
        rutsch = max(rutsch, np.abs(d[fest]-[0, tempo, 0]).max())
    return act, dict(tempo_m_s=round(tempo, 3), rutschen_m_s=round(float(rutsch), 5),
                     reichweite=round(max(m["reichweite"].values()), 3))


def hauptlauf(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--textur", type=int, default=1024)
    p.add_argument("--ohne-backen", action="store_true")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = 30
    o, beine, auge, rumpf = bauen()
    durchdrungen = len(P.selbst_durchdrungen(o["schuppen"]))
    liste, uv = uvs(o, beine)
    stoffe(o, auge)
    bilder = None if a.ohne_backen else T.backen(liste, "steinechse", a.textur, str(a.out.resolve()))
    r, netz = rig(o, liste, beine, auge, rumpf, bilder)
    _, lauf = gang(r, netz)
    werte = dict(uv=uv, gang=lauf, platten_durchdrungen=durchdrungen, punkte=len(netz.data.vertices), dreiecke=sum(len(f.vertices)-2 for f in netz.data.polygons))
    (a.out/"messwerte.json").write_text(json.dumps(werte, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out.resolve()/"figur.blend"))
    bpy.ops.export_scene.gltf(filepath=str(a.out.resolve()/"figur.glb"), export_format="GLB", export_animations=True,
                              export_animation_mode="ACTIONS", export_def_bones=False, export_yup=True)
    print(json.dumps(werte, ensure_ascii=False))
    return werte


if __name__ == "__main__":
    hauptlauf(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
