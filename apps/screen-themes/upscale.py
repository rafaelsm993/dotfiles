"""Upscale an upstream SilentSDDM animated background for an ultrawide login screen.

usage: upscale.py <clip.mp4> <placeholder.png> <out-dir> --realesrgan <binary> --gpu <id>
Writes <out-dir>/<clip stem>-<W>x<H>.mp4 and .png, cropped exactly like the greeter's
"fill" mode. Real-ESRGAN's anime-video model redraws line art at 2x, then lanczos fits it
to the screen; the clip is re-encoded silently (the greeter never plays sound).
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

MODEL = 'realesr-animevideov3'


def fill(width, height):
    """ffmpeg filter equal to background-fill-mode "fill": cover the screen, crop the centre."""
    return f'scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height}'


def extract_argv(video, frames):
    return ['ffmpeg', '-v', 'error', '-i', str(video), '-fps_mode', 'passthrough', str(frames / '%05d.png')]


def upscale_argv(binary, source, target, gpu):
    models = Path(binary).parent / 'models'
    return [str(binary), '-i', str(source), '-o', str(target), '-m', str(models),
            '-n', MODEL, '-s', '2', '-f', 'png', '-g', str(gpu)]


def encode_argv(frames, rate, width, height, output):
    return ['ffmpeg', '-v', 'error', '-y', '-framerate', rate, '-i', str(frames / '%05d.png'),
            '-vf', fill(width, height), '-c:v', 'libx264', '-preset', 'slow', '-crf', '16',
            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-an', str(output)]


def still_argv(image, width, height, output):
    return ['ffmpeg', '-v', 'error', '-y', '-i', str(image), '-vf', fill(width, height),
            '-frames:v', '1', str(output)]


def frame_rate(video):
    result = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                             'stream=r_frame_rate', '-of', 'default=nw=1:nk=1', str(video)],
                            check=True, text=True, capture_output=True)
    return result.stdout.strip()


def run(argv):
    # MangoHud's implicit Vulkan layer crashes GPU tools on this host.
    subprocess.run(argv, check=True, env=dict(os.environ, DISABLE_MANGOHUD='1'))


def upscale(video, image, out_dir, binary, gpu, width, height):
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f'{video.stem}-{width}x{height}'
    clip, still = out_dir / (stem + '.mp4'), out_dir / (stem + '.png')
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        frames, large = work / 'frames', work / 'large'
        frames.mkdir()
        large.mkdir()
        run(extract_argv(video, frames))
        run(upscale_argv(binary, frames, large, gpu))
        run(encode_argv(large, frame_rate(video), width, height, clip))
        run(upscale_argv(binary, image, work / 'still.png', gpu))
        run(still_argv(work / 'still.png', width, height, still))
    return clip, still


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('video', type=Path)
    parser.add_argument('image', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('--realesrgan', required=True, help='path to realesrgan-ncnn-vulkan')
    parser.add_argument('--gpu', type=int, required=True, help='Vulkan device id printed by realesrgan')
    parser.add_argument('--width', type=int, default=3440)
    parser.add_argument('--height', type=int, default=1440)
    args = parser.parse_args()
    for path in upscale(args.video, args.image, args.out_dir, args.realesrgan, args.gpu, args.width, args.height):
        print(path)


if __name__ == '__main__':
    main()
