"""Keep the generated contribution animation within the profile's size budget."""

from io import BytesIO
from pathlib import Path
import argparse

from PIL import Image, ImageSequence


LIMIT = 1_000_000


def encode(path, scale, stride, colors):
    frames = []
    durations = []
    with Image.open(path) as gif:
        size = tuple(max(1, round(dimension * scale)) for dimension in gif.size)
        last = gif.n_frames - 1
        for index, frame in enumerate(ImageSequence.Iterator(gif)):
            duration = max(20, frame.info.get("duration", 70))
            if index % stride and index != last:
                durations[-1] += duration
                continue
            image = frame.convert("RGB").resize(size, Image.Resampling.LANCZOS)
            frames.append(image.quantize(colors=colors, dither=Image.Dither.NONE))
            durations.append(duration)

        result = BytesIO()
        frames[0].save(
            result, format="GIF", save_all=True, append_images=frames[1:],
            duration=durations, loop=gif.info.get("loop", 0), optimize=True,
        )
        return result.getvalue()


def limit_gif(path):
    with Image.open(path) as gif:
        if gif.format != "GIF" or gif.n_frames < 2:
            raise ValueError("Expected an animated GIF from Space Shooter.")
    initial = path.stat().st_size
    if initial <= LIMIT:
        print(f"GIF already meets the size budget ({initial:,} bytes).")
        return

    # Keep full dimensions and timing when a smaller palette is sufficient.
    for scale, stride, colors in [(1, 1, 64), (.85, 2, 48), (.7, 3, 32), (.6, 4, 24)]:
        data = encode(path, scale, stride, colors)
        if len(data) <= LIMIT:
            with Image.open(BytesIO(data)) as result:
                if result.n_frames < 2:
                    raise ValueError("Optimizing the GIF would remove its animation.")
            path.write_bytes(data)
            print(f"Reduced the GIF from {initial:,} to {len(data):,} bytes.")
            return
    raise ValueError(f"GIF exceeds the {LIMIT:,}-byte limit after optimization.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    limit_gif(parser.parse_args().path)
