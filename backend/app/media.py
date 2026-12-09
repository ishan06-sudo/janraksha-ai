import base64
import binascii
import io
import wave

from PIL import Image, ImageOps

LIMIT = 3_100_000
IMAGE_PIXELS = 8_000_000


class InvalidMedia(ValueError):
    pass


def decode(value: str) -> bytes:
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise InvalidMedia("An attachment could not be decoded.") from exc
    if not 1 <= len(data) <= LIMIT:
        raise InvalidMedia("Each attachment must be under 3 MB.")
    return data


def normalize_image(value: str) -> bytes:
    data = decode(value)
    if not (data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n")):
        raise InvalidMedia("Choose a JPEG or PNG image.")
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as original:
            if original.width * original.height > IMAGE_PIXELS or getattr(original, "is_animated", False):
                raise InvalidMedia("Use a single image with at most 8 megapixels.")
            image = ImageOps.exif_transpose(original).convert("RGB")
            image.thumbnail((1600, 1600))
            clean = Image.new("RGB", image.size)
            clean.paste(image)
            output = io.BytesIO()
            clean.save(output, format="JPEG", quality=83, optimize=True)
            return output.getvalue()
    except InvalidMedia:
        raise
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError) as exc:
        raise InvalidMedia("The image is damaged or unsupported.") from exc


def normalize_audio(value: str) -> bytes:
    data = decode(value)
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise InvalidMedia("Choose a PCM WAV recording.")
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            channels, width, rate, frames, _, _ = source.getparams()
            if (
                not 1 <= channels <= 2 or width not in (1, 2)
                or not 8000 <= rate <= 48000 or not (0 < frames <= 60 * rate)
            ):
                raise InvalidMedia("Use a mono or stereo 8/16-bit PCM WAV file up to 60 seconds.")
            samples = source.readframes(frames)
            if len(samples) != frames * channels * width:
                raise InvalidMedia("The audio file is incomplete.")
            output = io.BytesIO()
            with wave.open(output, "wb") as clean:
                clean.setnchannels(channels)
                clean.setsampwidth(width)
                clean.setframerate(rate)
                clean.writeframes(samples)
            return output.getvalue()
    except InvalidMedia:
        raise
    except (EOFError, OSError, ValueError, wave.Error) as exc:
        raise InvalidMedia("The audio recording is damaged or unsupported.") from exc
