"""Experimental, operator-isolated inference. Never launch Gradio, HTTP or remote Hub code."""
import os
from pathlib import Path
import sys
from types import SimpleNamespace


def local_skin(demo, transfer_rigging, src, out, weights):
    # Use the upstream in-process parser. The demo's normal CLI starts an
    # unauthenticated detached bpy service instead, even for one file.
    parse = demo.DatasetConfig.parse

    def single_process(**opts):
        opts["datapath"]["loader"] = "bpy"
        opts["num_workers"] = 0
        return parse(**opts)

    def transfer(endpoint, payload):
        if endpoint != "transfer" or Path(payload["export_path"]) != out:
            raise ValueError("Unexpected SkinTokens operation")
        transfer_rigging(**payload)
        return "ok"

    demo.DatasetConfig = SimpleNamespace(parse=single_process)
    demo.post_bpy_payload = transfer
    demo.run_rig([src], top_k=5, top_p=.95, temperature=1., repetition_penalty=2.,
                 num_beams=10, use_skeleton=False, use_transfer=True, use_postprocess=False,
                 output_paths=[out], model_ckpt=str(weights), hf_path=None)


def restrict_hub(torch, bundle):
    load = torch.hub.load

    def offline(repo, model, **kwargs):
        if (repo, model) != ("valeoai/NAF", "naf"):
            raise ValueError("No external Torch Hub imports")
        kwargs.pop("trust_repo", None)
        return load(str(bundle/"naf"), model, source="local", **kwargs)

    def deny(*args, **kwargs):
        raise ValueError("Missing offline cache. Download disabled.")

    torch.hub.load = offline
    torch.hub.download_url_to_file = deny


def main():
    tool, *paths = sys.argv[1:]
    checkout, src, out, weights = map(Path, paths)
    if tool not in ("skintokens", "pixal3d") or out.exists():
        raise ValueError("Unexpected GPU operation or existing output")
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Only isolated offline execution supported")

    def guard(event, args):
        if event in ("socket.connect", "socket.bind", "socket.sendto", "socket.getaddrinfo"):
            raise PermissionError("GPU adapters are local only")

    sys.addaudithook(guard)
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("Local CUDA device required")
    if tool == "skintokens":
        version = tuple(map(int, (torch.version.cuda or "0.0").split(".")[:2]))
        if (sys.version_info < (3, 11) or version < (12, 1)
                or torch.cuda.get_device_properties(0).total_memory < 14 * 1024**3):
            raise RuntimeError("SkinTokens needs Python 3.11+, CUDA 12.1+ and 14 GiB VRAM")
    restrict_hub(torch, weights)
    sys.path.insert(0, str(checkout))
    if tool == "skintokens":
        import demo
        from src.rig_package.parser.bpy import transfer_rigging
        local_skin(demo, transfer_rigging, src, out, weights)
    else:
        import inference_mv
        for config in inference_mv.IMAGE_COND_CONFIGS.values():
            config["model_name"] = str(weights/"dinov3")
        inference_mv.run_inference(views_dir=str(src), output_path=str(out),
                                   model_path=str(weights), low_vram=True)


if __name__ == "__main__":
    main()
