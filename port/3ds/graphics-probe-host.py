#!/usr/bin/env python3
"""Run the ARM graphics fixture in two isolated Azahar SD environments.
A successful marker alone is insufficient: assert actual screen colors.
"""
import os
import shutil
import subprocess
import time
from pathlib import Path
from PIL import Image

out = Path(os.environ["OUT"])
failed = False
for mode in ("CPU", "GPU"):
    evidence = out / ("graphics-" + mode.lower())
    evidence.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, LD_LIBRARY_PATH=os.environ["AZAHAR_LIBRARY_PATH"],
               LIBGL_ALWAYS_SOFTWARE="1", QT_QPA_PLATFORM="xcb")
    for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        env[key] += "-graphics-" + mode.lower()
        Path(env[key]).mkdir(parents=True, exist_ok=True)
    shutil.copytree(os.environ["XDG_CONFIG_HOME"], env["XDG_CONFIG_HOME"], dirs_exist_ok=True)
    sd = Path(env["XDG_DATA_HOME"]) / "azahar-emu" / "sdmc" / "3ds" / "lagrange"
    sd.mkdir(parents=True, exist_ok=True)
    if mode == "GPU":
        (sd / "gpu-present.enable").touch()
    proof = sd / "graphics-probe.ok"
    if proof.exists():
        proof.unlink()
    with (evidence / "console.log").open("w") as console:
        proc = subprocess.Popen([os.environ["EMULATOR"], os.environ["GRAPHICS_PROBE"]],
                                env=env, stdout=console, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError("guest/emulator exited before proof")
                if proof.exists() and proof.read_text().strip() == "PASS " + mode:
                    break
                time.sleep(0.25)
            else:
                raise RuntimeError("missing graphics readback proof")
            time.sleep(2)
            shot = evidence / "screens.png"
            subprocess.run(["import", "-window", "root", str(shot)], check=True, timeout=5)
            with Image.open(shot) as image:
                rgb = image.convert("RGB")
                # Require dense colored rows, so stray desktop/UI pixels cannot
                # pass. Check screen order in addition to total color coverage.
                red_rows = []
                blue_rows = []
                red = blue = 0
                for y in range(rgb.height):
                    row = rgb.crop((0, y, rgb.width, y + 1)).getdata()
                    rr = sum(1 for r,g,b in row if r > 150 and g < 80 and b < 100)
                    bb = sum(1 for r,g,b in row if b > 150 and r < 80 and g < 100)
                    red += rr
                    blue += bb
                    if rr >= 200:
                        red_rows.append(y)
                    if bb >= 160:
                        blue_rows.append(y)
            if (red < 30000 or blue < 25000 or len(red_rows) < 140 or
                    len(blue_rows) < 140 or max(red_rows) >= min(blue_rows)):
                raise RuntimeError(f"screen color/order assertion failed: red={red}, blue={blue}")
            print(f"Graphics {mode}: PASS (readback and visible output; red={red}, blue={blue})", flush=True)
            shutil.copyfile(proof, evidence / "proof.txt")
        except Exception as exc:
            failed = True
            print(f"Graphics {mode}: FAIL: {exc}", flush=True)
            (evidence / "failure.txt").write_text(str(exc))
            subprocess.run(["import", "-window", "root", str(evidence / "failure.png")],
                           timeout=5, check=False)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)
            log = Path(env["XDG_DATA_HOME"]) / "azahar-emu" / "log" / "azahar_log.txt"
            if log.exists():
                shutil.copyfile(log, evidence / "azahar_log.txt")
raise SystemExit(1 if failed else 0)
