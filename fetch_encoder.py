"""Run at image build or local setup, never on a customer request."""

from pathlib import Path
import hashlib
import httpx

BASE = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/"
FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}
if __name__ == "__main__":
    folder = Path(__file__).parent / "work" / "e5"
    folder.mkdir(parents=True, exist_ok=True)
    for filename, expected in FILES.items():
        path = folder / Path(filename).name
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
            continue
        tmp = path.with_suffix(".part")
        with httpx.stream(
            "GET", BASE + filename, follow_redirects=True, timeout=90
        ) as response:
            response.raise_for_status()
            digest = hashlib.sha256()
            with tmp.open("wb") as out:
                for data in response.iter_bytes():
                    digest.update(data)
                    out.write(data)
        if digest.hexdigest() != expected:
            raise ValueError("Invalid model checksum")
        tmp.replace(path)
