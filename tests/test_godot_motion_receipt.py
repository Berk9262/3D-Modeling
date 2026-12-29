import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from test_animation_profile import profile

class GodotMotionReceiptTests(unittest.TestCase):
    def test_requires_exact_clip_actual_contact_measurement_and_jolt(self):
        import godot_motion_receipt as g
        p=profile()
        rows=[dict(role=c["role"],start=c["start"],end=c["end"],samples=20,drift_h=.003,height_h=.002) for c in p["contacts"]]
        valid=dict(clip="Laufen",duration_s=1.,engine="4.8",physics=dict(configured="Jolt Physics",effective="Jolt Physics",space_class="JoltPhysicsDirectSpaceState3D"),pose_changed=True,loop_mode=1,contacts=rows,root_travel_m=.4)
        self.assertTrue(all(g.checks(valid,p).values()))
        self.assertFalse(g.checks(dict(valid,contacts=[]),p)["contacts"])
        self.assertFalse(g.checks(dict(valid,root_travel_m=.8),p)["movement"])
        self.assertFalse(g.checks(dict(valid,clip="Other"),p)["clip"])
        self.assertFalse(g.checks(dict(valid,pose_changed=False),p)["playback"])
        self.assertFalse(g.checks(dict(valid,physics={}),p)["jolt"])
