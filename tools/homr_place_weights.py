"""Place downloaded homr ONNX weights into the homr package directory.

homr's ``download_weights`` only fetches models that are *missing*, so pre-seeding
the .onnx files (downloaded via a mirror when GitHub is slow) makes it skip the
download entirely. Target locations are read from homr's own config so they stay
correct across homr versions.

Usage: python tools/homr_place_weights.py <dir-with-zips-or-onnx>
"""
from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path


def targets() -> dict[str, Path]:
    """Map the expected .onnx filename -> destination directory."""
    from homr.segmentation.config import segnet_path_onnx
    from homr.transformer.configs import default_config

    fp = default_config.filepaths
    return {
        Path(segnet_path_onnx).name: Path(segnet_path_onnx).parent,
        Path(fp.encoder_path).name: Path(fp.encoder_path).parent,
        Path(fp.decoder_path).name: Path(fp.decoder_path).parent,
    }


def place(src_dir: Path) -> list[str]:
    placed = []
    tg = targets()
    for fname, dest in tg.items():
        stem = fname[:-5]  # strip .onnx
        onnx = dest / fname
        if onnx.exists():
            placed.append(f"present  {fname}")
            continue
        # find a matching zip or loose onnx in src_dir (match by full stem or a
        # short keyword like segnet/encoder/decoder).
        keyword = stem.split("_")[0]
        z = src_dir / f"{stem}.zip"
        if not z.exists():
            cands = [p for p in src_dir.glob("*.zip") if keyword in p.stem]
            z = cands[0] if cands else z
        loose = src_dir / fname
        dest.mkdir(parents=True, exist_ok=True)
        if z.exists():
            with zipfile.ZipFile(z) as zf:
                for member in zf.namelist():
                    if member.endswith(".onnx") or member.endswith(fname):
                        target = dest / Path(member).name
                        with zf.open(member) as src, open(target, "wb") as out:
                            shutil.copyfileobj(src, out)
                        break
            placed.append(f"unzipped {fname}")
        elif loose.exists():
            shutil.copy2(loose, onnx)
            placed.append(f"copied   {fname}")
        else:
            placed.append(f"MISSING  {fname} (no {z.name} or {fname} in {src_dir})")
    return placed


if __name__ == "__main__":
    d = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    for line in place(d):
        print(line)
