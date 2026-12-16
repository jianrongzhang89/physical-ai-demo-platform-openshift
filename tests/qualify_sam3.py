"""Run inside the CPU adapter with a mounted client certificate and two labeled frames."""
import json
from pathlib import Path
import sys

from PIL import Image
from http_backend import HttpSam3Backend, IdentityMismatch
from inference_contract import decode_response, make_request


def qualify(endpoint, directory, tls):
    expected = json.loads((directory / "serving-identity.json").read_text())

    def client(identity):
        return HttpSam3Backend(endpoint, tls / "server-ca.crt", tls / "client.crt",
                               tls / "client.key", identity, metadata_timeout=5)

    backend = client(expected)
    results = {}
    try:
        backend.initialize()
        for sequence, (name, positive) in enumerate([("initial", True), ("tile-negative", False)], 1):
            with Image.open(directory / (name + ".jpg")) as image:
                request = make_request(image, sequence=sequence, epoch="qualification", generation=1,
                                       stamp=sequence, frame="optical", prompt="red mat",
                                       threshold=0.5, budget_ms=5000)
            mask, _ = decode_response(request, backend.predict(request))
            results[name] = int((mask != 0).sum())
            if bool(results[name]) != positive:
                raise RuntimeError("unexpected target presence in " + name)
    finally:
        backend.close()
    mismatch = client(dict(expected, weights_sha256="0" * 64))
    try:
        mismatch.initialize()
    except IdentityMismatch:
        results["identity_mismatch_rejected"] = True
    else:
        raise RuntimeError("incorrect model identity accepted")
    finally:
        mismatch.close()
    return results


if __name__ == "__main__":
    print(json.dumps(qualify(sys.argv[1], Path("/samples"), Path("/client"))))
