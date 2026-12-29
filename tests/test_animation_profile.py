import contextlib
import copy
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

from test_figur_pruefung import figure, np
import figur_pruefung
import contract

def profile(**changes):
    p = {
        "version": 1, "anatomical_profile": "fantasy_custom", "clip_name": "Laufen",
        "locomotion_type": "walk", "loop": True, "movement_mode": "in_place",
        "fps": 24, "duration_s": 1, "speed_m_s": .4, "ground_m": 0,
        "bone_mapping": {"root": "Wurzel", "pelvis": "Rumpf", "foot_l": "Fuss_L", "foot_r": "Fuss_R"},
        "contacts": [
            {"role": "foot_l", "start": 0, "end": .5, "point": [0,-.05,0]},
            {"role": "foot_r", "start": .5, "end": 1, "point": [0,-.05,0]}],
        "joint_limits": {"pelvis": {"axis": [0,0,1], "twist_deg": [-30,30],
                                     "swing_deg": 30, "max_deg_s": 240, "max_deg_s2": 3500}},
        "authoring": {"biomechanics": "Synthetic two-leg fixture", "stance_recovery": "contact IK, hip FK",
                      "torso_head": "stabilize upper body", "follow_through": "stagger arm motion"},
        "references": ["Synthetic fixture from tests/test_figur_pruefung.py"],
        "limits": {"contact_drift_h": .02, "contact_height_h": .01, "speed_relative": .05},
    }
    p.update(changes)
    return p

def twist(degrees):
    q=np.radians(np.asarray(degrees))/2
    return np.stack([np.zeros_like(q),np.zeros_like(q),np.sin(q),np.cos(q)],axis=-1)

class ProfileTests(unittest.TestCase):
    def test_strict_schema_rejects_nonfinite_and_bad_intervals(self):
        import animation_profile as a
        self.assertEqual(a.validate(profile())["clip_name"], "Laufen")
        for p in (profile(speed_m_s=float("nan")), profile(fps=True),
                  profile(contacts=[{"role":"foot_l","start":.5,"end":.1,"point":[0,0,0]}]),
                  profile(bone_mapping={"root":"A","foot_l":"A"})):
            with self.subTest(p=p), self.assertRaises(ValueError):
                a.validate(p)

    def test_human_gait_consistency(self):
        import animation_profile as a
        p=profile(anatomical_profile="humanoid_biped", cadence_steps_min=120, step_length_m=.2,
                  stride_length_m=.4, torso_lean_deg=4)
        roles=("chest","head","thigh_l","shin_l","thigh_r","shin_r","upper_arm_l","forearm_l","hand_l",
               "upper_arm_r","forearm_r","hand_r")
        p["bone_mapping"].update({r:r for r in roles})
        p["joint_limits"].update({r:copy.deepcopy(p["joint_limits"]["pelvis"]) for r in (*roles,"foot_l","foot_r")})
        self.assertEqual(a.validate(p)["speed_m_s"],.4)
        p["speed_m_s"]=.8
        with self.assertRaises(ValueError):
            a.validate(p)

    @unittest.skipIf(np is None, "NumPy test dependency unavailable")
    def test_quaternion_antipodes_are_same_and_angles_local(self):
        import animation_profile as a
        q=twist([15,20])
        self.assertAlmostEqual(float(a.angular_distance(q[0],-q[0])),0,places=5)
        self.assertAlmostEqual(float(a.angular_distance(q[0],q[1])),5,places=4)
        swing, signed=a.swing_twist(q,np.array([0,0,1]))
        self.assertTrue(np.allclose(swing,0,atol=1e-5))
        self.assertTrue(np.allclose(signed,[15,20],atol=1e-5))

@unittest.skipIf(np is None,"NumPy required")
class MotionGLBTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.root=Path(folder.name);self.glb=self.root/"test.glb";self.spec=self.root/"motion.json";self.out=self.root/"report.json"
    def run_motion(self,p,**kwargs):
        figure(self.glb,**kwargs)
        self.spec.write_text(json.dumps(p),encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            code=figur_pruefung.main([str(self.glb),"--only","rig","--motion-profile",str(self.spec),"--report",str(self.out)])
        return code, json.loads(self.out.read_text()) if code != 2 else None
    def test_positive_and_sliding_negative(self):
        code,r=self.run_motion(profile());self.assertEqual(code,0,r)
        self.assertTrue(r["motion_profiles"][0]["ok"])
        self.assertLess(r["motion_profiles"][0]["contacts"][0]["drift_h"], .02)
        code,r=self.run_motion(profile(),slide=True)
        self.assertEqual(code,1,r)
        self.assertIn("motion_contact_drift",{f["code"] for f in r["findings"] if f["level"]=="problem"})
    def test_wrong_speed_and_wrong_bone_fail(self):
        self.assertEqual(self.run_motion(profile(speed_m_s=.7))[0],1)
        p=profile();p["bone_mapping"]["foot_l"]="missing"
        self.assertEqual(self.run_motion(p)[0],2)
    def test_joint_overrotation_and_snap(self):
        def bad(times,moves):
            values=np.zeros(len(times));values[len(times)//2]=110
            moves[("Rumpf","rotation")]=twist(values)
            return times,moves
        code,r=self.run_motion(profile(),clip=bad)
        self.assertEqual(code,1,r)
        problems={f["code"] for f in r["findings"] if f["level"]=="problem"}
        self.assertTrue({"motion_joint_range","motion_rotation_velocity"} <= problems,problems)
    def test_root_motion_keeps_contact_world_still(self):
        def travel(times,moves):
            moves[("Wurzel","translation")]=np.stack([times*0,times*0,times*.4],axis=1)
            return times,moves
        c,r=self.run_motion(profile(movement_mode="root_motion"),clip=travel)
        self.assertEqual(c,0,r);self.assertTrue(r["motion_profiles"][0]["ok"])
        self.assertEqual(self.run_motion(profile(),clip=travel)[0],1)
    def test_jump_only_explicit_contacts_and_loop_mismatch(self):
        p=profile(locomotion_type="jump",loop=False,contacts=[{"role":"foot_l","start":0,"end":.25,"point":[0,-.05,0]}])
        code,r=self.run_motion(p);self.assertEqual(code,0,r)
        self.assertEqual(len(r["motion_profiles"][0]["contacts"]),1)
        self.assertEqual(self.run_motion(profile(duration_s=1.5))[0],1)
    def test_cli_conflicting_speed_is_rejected(self):
        figure(self.glb);self.spec.write_text(json.dumps(profile()))
        with contextlib.redirect_stderr(io.StringIO()),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(figur_pruefung.main([str(self.glb),"--only","rig","--speed","Laufen=.8","--motion-profile",str(self.spec)]),2)

    def test_phase_head_and_hand_anchor_negative_controls(self):
        p=profile()
        p["joint_limits"]["foot_l"]=copy.deepcopy(p["joint_limits"]["pelvis"])
        p["phase_pairs"]=[dict(driver="pelvis",follower="foot_l",lag_deg=90,tolerance_deg=20,min_amplitude_deg=2)]
        p["head_stabilization"]=dict(role="pelvis",local_direction=[1,0,0],world_direction=[1,0,0],max_deviation_deg=5)
        p["hand_anchors"]=[dict(role="pelvis",target="root",point=[0,0,0],target_point=[0,.55,0],start=0,end=1,max_distance_h=.01)]
        def movement(times,moves):
            a=15*np.sin(2*np.pi*times)
            moves[("Rumpf","rotation")]=twist(a)
            moves[("Fuss_L","rotation")]=twist(a)
            moves[("Rumpf","translation")]=np.tile([0,.65,0],(len(times),1))
            return times,moves
        code,r=self.run_motion(p,clip=movement)
        self.assertEqual(code,1)
        self.assertTrue({"motion_phase_alignment","motion_head_aim","motion_hand_anchor"} <= {f["code"] for f in r["findings"]})
    def test_ground_override_and_unsafe_outputs(self):
        p=profile(ground_m=.1)
        c,r=self.run_motion(p);self.assertEqual(c,1)
        self.assertIn("motion_contact_height",{f["code"] for f in r["findings"]})
        figure(self.glb);self.spec.write_text(json.dumps(profile()))
        original=self.spec.read_bytes()
        with contextlib.redirect_stderr(io.StringIO()),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(figur_pruefung.main([str(self.glb),"--only","rig","--motion-profile",str(self.spec),"--report",str(self.spec)]),2)
        self.assertEqual(self.spec.read_bytes(),original)

    def test_motion_contract_is_bound_and_tamper_detected(self):
        c,r=self.run_motion(profile());self.assertEqual(c,0)
        doc=contract.template("motion")
        doc.update(inputs="synthetic",protected="geometry")
        doc["clothing"].update(mode="outside",reason="no clothing")
        doc["motion"]=dict(required=True,profiles={},input="",report="")
        for task in doc["tasks"].values():
            task.update(state="accepted",reviewer="reviewer",finding="test",improvement="test",evidence="measurement 1")
        doc["tasks"]["rig"]["state"]="open"
        cp=self.root/"contract.json";source=self.root/"fixture.blend";source.write_bytes(b"synthetic")
        cp.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):contract.validate(doc,before="rig",path=cp)
        contract.register_motion_plan(cp,self.spec)
        contract.validate(contract.read(cp),before="rig",path=cp)
        contract.register_motion_proof(cp,self.glb,self.out)
        now=contract.read(cp);now["tasks"]["rig"]["state"]="accepted";cp.write_text(json.dumps(now))
        contract.check(cp,source,seal=True);contract.check(cp,source)
        self.spec.write_text(json.dumps(profile(speed_m_s=.7)))
        with self.assertRaises(ValueError):contract.check(cp,source)

    def test_pipeline_motion_runtime_required_and_bound(self):
        c,r=self.run_motion(profile());self.assertEqual(c,0)
        doc=contract.template("motion",profile="organic",motion_required=True)
        cp=self.root/"contract.json";cp.write_text(json.dumps(doc))
        contract.register_motion_plan(cp,self.spec)
        contract.register_motion_proof(cp,self.glb,self.out)
        with self.assertRaisesRegex(ValueError,"Godot-Motion"):
            contract.verify_motion(cp,contract.read(cp),final=True)
        p=profile()
        runtime=self.root/"runtime.json"
        row=dict(scope="isolated_godot_playback_flat_code_or_root",ok=True,clip=p["clip_name"],
                 duration_s=1.,engine="4.8",physics=dict(configured="Jolt Physics",effective="Jolt Physics",space_class="JoltPhysicsDirectSpaceState3D"),
                 pose_changed=True,loop_mode=1,root_travel_m=.4,
                 contacts=[dict(role=c["role"],start=c["start"],end=c["end"],samples=20,drift_h=.003,height_h=.002) for c in p["contacts"]],
                 sha256=r["sha256"],profile_sha256=r["motion_profiles"][0]["profile_sha256"])
        runtime.write_text(json.dumps(row))
        contract.register_motion_runtime(cp,runtime)
        self.assertIn("runtime",contract.verify_motion(cp,contract.read(cp),final=True))
        row["contacts"][0]["drift_h"]=.5;runtime.write_text(json.dumps(row))
        with self.assertRaises(ValueError):contract.verify_motion(cp,contract.read(cp),final=True)

if __name__=="__main__":
    unittest.main()
