"""Concurrent, resumable byte-range downloader for the official public Amazon files."""
import concurrent.futures
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request

BASE = "https://amazon-last-mile-challenges.s3.us-west-2.amazonaws.com/almrrc2021/almrrc2021-data-evaluation"
FILES = {
    "eval_route_data.json": "model_apply_inputs",
    "eval_package_data.json": "model_apply_inputs",
    "eval_travel_times.json": "model_apply_inputs",
    "eval_actual_sequences.json": "model_score_inputs",
}
CHUNK = 1024 * 1024
WORKERS = 8
RAW = Path(r"D:\amazon_mathematics_replay_20261205")
UA = "Mozilla/5.0 (compatible; manuscript-replay/1.0)"


def request(url, headers):
    req = urllib.request.Request(url, headers={**headers, "User-Agent": UA})
    return urllib.request.urlopen(req, timeout=90)


def download_part(url, folder, size, start):
    end = min(start + CHUNK, size) - 1
    path = folder / f"{start:012d}.part"
    if path.exists() and path.stat().st_size == end - start + 1:
        return start, path.stat().st_size
    for attempt in range(12):
        try:
            with request(url, {"Range": f"bytes={start}-{end}"}) as response:
                content_range = response.headers.get("Content-Range", "")
                data = response.read()
            if response.status != 206 or len(data) != end - start + 1:
                raise IOError(f"range {start}-{end}: status={response.status}, bytes={len(data)}")
            if content_range != f"bytes {start}-{end}/{size}":
                raise IOError(f"unexpected Content-Range: {content_range}")
            path.write_bytes(data)
            return start, len(data)
        except Exception as exc:
            if attempt == 11:
                raise RuntimeError(f"Failed at byte {start}: {exc}") from exc
            time.sleep(min(2 ** min(attempt, 5), 30))


def main():
    status = {}
    jobs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for filename, subdir in FILES.items():
            url = f"{BASE}/{subdir}/{filename}"
            with request(url, {"Range": "bytes=0-0"}) as response:
                size = int(response.headers["Content-Range"].rsplit("/", 1)[1])
                if response.status != 206:
                    raise IOError(f"Range not honored for {filename}: {response.status}")
            folder = RAW / (filename + ".parts")
            folder.mkdir(parents=True, exist_ok=True)
            status[filename] = {"url": url, "size": size, "chunk": CHUNK}
            for start in range(0, size, CHUNK):
                jobs.append((filename, folder, url, size, start))
        print(f"Downloading {len(jobs)} ranges across {len(FILES)} official files", flush=True)
        futures = {pool.submit(download_part, url, folder, size, start): (name, start)
                   for name, folder, url, size, start in jobs}
        finished = 0
        for future in concurrent.futures.as_completed(futures):
            name, start = futures[future]
            offset, nbytes = future.result()
            finished += nbytes
            if finished // (64 * 1024 * 1024) != (finished - nbytes) // (64 * 1024 * 1024):
                print(f"Downloaded {finished / 1024**2:.1f} MiB / "
                      f"{sum(item['size'] for item in status.values()) / 1024**2:.1f} MiB",
                      flush=True)
    for filename, item in status.items():
        folder = RAW / (filename + ".parts")
        destination = RAW / filename
        with destination.open("wb") as output:
            for start in range(0, item["size"], CHUNK):
                part = folder / f"{start:012d}.part"
                data = part.read_bytes()
                expected = min(CHUNK, item["size"] - start)
                if len(data) != expected:
                    raise IOError(f"Incomplete part {part}: {len(data)} != {expected}")
                output.write(data)
        if destination.stat().st_size != item["size"]:
            raise IOError(f"Final size mismatch: {destination}")
        digest = __import__("hashlib").sha256()
        with destination.open("rb") as source:
            for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
                digest.update(block)
        item["sha256"] = digest.hexdigest()
        print(f"Verified {filename}: {item['size']:,} bytes", flush=True)
    (RAW / "download_manifest.json").write_text(json.dumps(status, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
