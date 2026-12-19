"""TRELLIS.2 inference adapter, runs in its dedicated GPU environment; no render."""
import os
import sys
os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR", "1")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
from PIL import Image
from trellis2.pipelines import Trellis2ImageTo3DPipeline
import o_voxel

def main():
    src, output = sys.argv[1:]
    pipeline = Trellis2ImageTo3DPipeline.from_pretrained("microsoft/TRELLIS.2-4B")
    pipeline.cuda()
    mesh = pipeline.run(Image.open(src))[0]
    mesh.simplify(16777216)
    glb = o_voxel.postprocess.to_glb(
        vertices=mesh.vertices, faces=mesh.faces, attr_volume=mesh.attrs,
        coords=mesh.coords, attr_layout=mesh.layout, voxel_size=mesh.voxel_size,
        aabb=[[-0.5]*3, [0.5]*3], decimation_target=1000000, texture_size=2048,
        remesh=True, remesh_band=1, remesh_project=0, verbose=True)
    glb.export(output, extension_webp=False)

if __name__ == "__main__":
    main()
