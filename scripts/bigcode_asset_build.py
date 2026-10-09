"""Build verified generic assets in the restricted image; never run benchmark code."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import io
import json
import lzma
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def file_record(path):
    data = path.read_bytes()
    return {"file": str(path), "bytes": len(data), "sha256": sha256(data)}


def fetch(spec, timeout):
    require(spec["url"].startswith("https://"), "https_required")
    request = urllib.request.Request(spec["url"], headers={"User-Agent": "codegen-assets-preflight/1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read(spec["bytes"] + 1)
        resolved = response.geturl()
    require(len(data) == spec["bytes"], "download_size_mismatch")
    require(sha256(data) == spec["sha256"], "download_sha256_mismatch")
    return data, {"url": spec["url"], "resolved_url": resolved, "bytes": len(data), "sha256": sha256(data)}


def run_logged(command, output, name, timeout):
    start = time.monotonic()
    print("asset build step:", name, flush=True)
    status = {"command": command, "name": name}
    try:
        with (output / (name + ".stdout.log")).open("w", encoding="utf-8") as stdout, (output / (name + ".stderr.log")).open("w", encoding="utf-8") as stderr:
            process = subprocess.run(command, stdout=stdout, stderr=stderr, text=True,
                                     timeout=timeout, env={**os.environ, "DEBIAN_FRONTEND": "noninteractive", "LC_ALL": "C.UTF-8"})
        status["returncode"] = process.returncode
        require(process.returncode == 0, name + "_failed")
    except Exception as error:
        status["error_type"] = type(error).__name__
        raise
    finally:
        status["wall_seconds"] = time.monotonic() - start
        save(output / (name + ".json"), status)
        # Completed steps survive a later failed image layer in the outer build log.
        # An external watchdog may still interrupt the current unfinished step.
        for suffix in ("stdout", "stderr"):
            log = output / (name + "." + suffix + ".log")
            if log.exists():
                print("asset build log:", name, suffix, flush=True)
                print(log.read_text(encoding="utf-8", errors="replace"), flush=True)


def installed_pip():
    normalize = lambda name: re.sub(r"[-_.]+", "-", name).lower()
    return {normalize(item.metadata["Name"]): item.version for item in importlib.metadata.distributions()}


def package_records(text):
    records = []
    for paragraph in text.split("\n\n"):
        fields = {}
        for line in paragraph.splitlines():
            if line and not line[0].isspace() and ": " in line:
                key, value = line.split(": ", 1)
                fields[key] = value
        if "Package" in fields:
            records.append({"name": fields["Package"], "version": fields["Version"],
                            "architecture": fields["Architecture"], "filename": fields["Filename"],
                            "bytes": int(fields["Size"]), "sha256": fields["SHA256"]})
    return records


def verify_indexes(config, output):
    debian = config["debian"]
    timeout = config["limits"]["download_timeout_seconds"]
    release, release_record = fetch(debian["inrelease"], timeout)
    (output / "InRelease").write_bytes(release)
    compressed, index_record = fetch(debian["packages_xz"], timeout)
    # Bind the index to the SHA256 section, not the MD5 or another section.
    section = release.decode("utf-8").split("\nSHA256:\n", 1)[1].split("\n-----BEGIN PGP SIGNATURE-----", 1)[0]
    expected_line = (debian["packages_xz"]["sha256"], str(debian["packages_xz"]["bytes"]), "main/binary-amd64/Packages.xz")
    require(expected_line in {tuple(line.split()) for line in section.splitlines()}, "index_not_bound_to_release")
    decoder = lzma.LZMADecompressor()
    expanded = decoder.decompress(compressed, max_length=debian["packages_xz"]["expanded_bytes"] + 1)
    require(decoder.eof and not decoder.unused_data, "packages_decompression_boundary")
    require(len(expanded) == debian["packages_xz"]["expanded_bytes"], "packages_expanded_size")
    require(sha256(expanded) == debian["packages_xz"]["expanded_sha256"], "packages_expanded_sha256")
    records = package_records(expanded.decode("utf-8"))
    indexed = {(r["name"], r["version"], r["architecture"]): r for r in records}
    roots = debian["roots"] + debian["verified_dependency_records"]
    require(all(indexed.get((r["name"], r["version"], r["architecture"])) == r for r in roots), "fixed_root_index_mismatch")
    save(output / "debian-indexes.json", {"snapshot": debian["snapshot"], "inrelease": release_record,
         "packages_xz": index_record, "expanded_bytes": len(expanded), "expanded_sha256": sha256(expanded),
         "fixed_records": roots, "signature_verification": "performed_by_apt_update_separately"})
    return records


def install_debian(config, output, records):
    debian = config["debian"]
    limit = config["limits"]["apt_command_timeout_seconds"]
    source = output / "debian-assets.list"
    source.write_text("deb [arch=amd64 signed-by=/usr/share/keyrings/debian-archive-keyring.gpg check-valid-until=no] "
                      + debian["base_url"] + " bookworm main\n", encoding="utf-8")
    dpkg_format = "${binary:Package}\t${Version}\t${Architecture}\t${db:Status-Abbrev}\n"
    run_logged(["dpkg-query", "-W", "-f=" + dpkg_format], output, "dpkg-before", 30)
    with tempfile.TemporaryDirectory(prefix="bigcode-asset-apt-", dir="/tmp") as temporary:
        scratch = Path(temporary)
        # An isolated archive path avoids Docker's /var/cache/apt/archives cleanup hook.
        archives, lists = scratch / "archives", scratch / "lists"
        for directory in (archives / "partial", lists / "partial"):
            directory.mkdir(parents=True)
        options = ["-o", "Dir::Etc::sourcelist=" + str(source), "-o", "Dir::Etc::sourceparts=-",
                   "-o", "Dir::State::lists=" + str(lists), "-o", "Dir::Cache::archives=" + str(archives),
                   "-o", "Acquire::Languages=none", "-o", "Acquire::Retries=1",
                   "-o", "Acquire::https::Timeout=30", "-o", "APT::Keep-Downloaded-Packages=true",
                   "-o", "Binary::apt::APT::Keep-Downloaded-Packages=true", "-o", "Dpkg::Use-Pty=0"]
        run_logged(["apt-get", *options, "update"], output, "apt-update", limit)
        releases = list(lists.glob("*InRelease"))
        require(len(releases) == 1 and sha256(releases[0].read_bytes()) == debian["inrelease"]["sha256"], "apt_release_identity_mismatch")
        save(output / "apt-list-hashes.json", [file_record(p) for p in sorted(lists.iterdir()) if p.is_file() and p.name != "lock"])
        packages = [r["name"] + "=" + r["version"] for r in debian["roots"]]
        common = ["apt-get", *options, "-y", "--no-install-recommends", "--no-remove"]
        run_logged([*common, "--download-only", "install", *packages], output, "apt-download", limit)
        by_hash = {}
        for record in records:
            by_hash.setdefault(record["sha256"], []).append(record)
        downloaded, total_bytes = [], 0
        for path in sorted(archives.glob("*.deb")):
            total_bytes += path.stat().st_size
            require(total_bytes <= config["limits"]["max_new_deb_bytes"], "deb_total_size_limit")
            item = file_record(path)
            matches = [r for r in by_hash.get(item["sha256"], []) if r["bytes"] == item["bytes"]]
            require(len(matches) == 1, "downloaded_deb_not_in_verified_index")
            downloaded.append({"cache_filename": path.name, **matches[0]})
        save(output / "downloaded-debs.json", {"count": len(downloaded), "bytes": total_bytes, "packages": downloaded})
        run_logged([*common, "--no-download", "install", *packages], output, "apt-install", limit)
    run_logged(["dpkg-query", "-W", "-f=" + dpkg_format], output, "dpkg-after", 30)
    installed = {}
    for line in (output / "dpkg-after.stdout.log").read_text(encoding="utf-8").splitlines():
        name, version, architecture, status = line.split("\t")
        if status.startswith("ii"):
            installed[name.split(":", 1)[0]] = (version, architecture)
    for item in debian["roots"] + debian["verified_dependency_records"]:
        require(installed.get(item["name"]) == (item["version"], item["architecture"]), "installed_root_version_mismatch")
    save(output / "debian-roots-installed.json", {r["name"]: installed[r["name"]] for r in debian["roots"] + debian["verified_dependency_records"]})


def install_stopwords(config, output):
    corpus = config["nltk"]
    data, record = fetch(corpus, config["limits"]["download_timeout_seconds"])
    require(hashlib.md5(data, usedforsecurity=False).hexdigest() == corpus["md5"], "nltk_index_md5_mismatch")
    destination = Path(corpus["destination"])
    require(destination == Path("/opt/nltk_data") and corpus["index_path"] == "/opt/nltk_data/index.xml", "unexpected_corpus_path")
    require(not destination.exists(), "refusing_existing_corpus_destination")
    target = destination / "corpora"
    target.mkdir(parents=True)
    extracted, seen, expanded_size = [], set(), 0
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        require(len(members) <= config["limits"]["max_corpus_members"], "corpus_member_limit")
        require(sum(info.file_size for info in members) == corpus["unzipped_bytes"], "corpus_expanded_size_metadata")
        for info in members:
            name = PurePosixPath(info.filename)
            mode = info.external_attr >> 16
            require(not name.is_absolute() and name.parts and name.parts[0] == "stopwords", "unsafe_corpus_member_root")
            require(all(part not in ("..", ".") and ":" not in part for part in name.parts) and "\\" not in info.filename, "unsafe_corpus_member_path")
            require(name.as_posix() not in seen, "duplicate_corpus_path")
            seen.add(name.as_posix())
            require(not stat.S_ISLNK(mode) and stat.S_IFMT(mode) in (0, stat.S_IFREG, stat.S_IFDIR), "unsupported_corpus_member_type")
            require(not info.flag_bits & 1, "encrypted_corpus_member")
            path = target.joinpath(*name.parts)
            require(path.resolve().is_relative_to(target.resolve()), "corpus_path_escape")
            if info.is_dir():
                require(info.file_size == 0, "nonempty_corpus_directory")
                path.mkdir(parents=True, exist_ok=True)
                continue
            with archive.open(info) as member:
                content = member.read(info.file_size + 1)
            require(len(content) == info.file_size, "corpus_member_size_mismatch")
            expanded_size += len(content)
            require(expanded_size <= corpus["unzipped_bytes"], "corpus_expansion_limit")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            extracted.append({"relative_path": name.as_posix(), "bytes": len(content), "sha256": sha256(content)})
        require(expanded_size == corpus["unzipped_bytes"], "corpus_expanded_size_actual")
    archive_path = target / "stopwords.zip"
    archive_path.write_bytes(data)
    readme = target / "stopwords" / "README"
    require(readme.is_file(), "corpus_readme_missing")
    shutil.copyfile(readme, output / "stopwords-README.txt")
    index = ET.Element("nltk_data")
    packages = ET.SubElement(index, "packages")
    ET.SubElement(packages, "package", {"id": "stopwords", "name": "Frozen Stopwords Corpus", "subdir": "corpora",
                  "url": archive_path.as_uri(), "size": str(corpus["bytes"]), "unzipped_size": str(corpus["unzipped_bytes"]),
                  "checksum": corpus["md5"], "sha256_checksum": corpus["sha256"], "unzip": "1"})
    ET.SubElement(index, "collections")
    ET.ElementTree(index).write(corpus["index_path"], encoding="utf-8", xml_declaration=True)
    save(output / "nltk-assets.json", {"source": record, "revision": corpus["revision"], "md5_for_nltk_index": corpus["md5"],
         "expanded_bytes": expanded_size, "files": extracted, "index": file_record(Path(corpus["index_path"])),
         "readme": file_record(readme), "scope_note": corpus["scope_note"]})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    guard_facts = {"system": platform.system(), "machine": platform.machine(),
                   "uid": os.geteuid() if hasattr(os, "geteuid") else None,
                   "__file__": str(Path(__file__).resolve()),
                   "envflag": os.environ.get("BIGCODE_ASSET_BUILD"),
                   "dockerenv": Path("/.dockerenv").is_file(),
                   "parent_pin_presence": Path("/app/pin-audit.json").is_file()}
    print(json.dumps({"build_entry_guard": guard_facts}), flush=True)
    # BuildKit may omit /.dockerenv. This is a fixed build-entry check only;
    # the separate runtime probe container/isolation guards are unchanged.
    require(guard_facts["system"] == "Linux" and guard_facts["machine"] == "x86_64"
            and guard_facts["uid"] == 0 and guard_facts["__file__"] == "/app/asset-build.py"
            and guard_facts["envflag"] == "1" and guard_facts["parent_pin_presence"],
            "linux_buildkit_root_entry_only")
    os.umask(0o022)
    output = Path(args.output)
    require(output == Path("/app/asset-metadata") and not output.exists(), "refusing_output_path_or_overwrite")
    output.mkdir()
    started = time.monotonic()
    try:
        config_path = Path(args.config)
        config = json.loads(config_path.read_text(encoding="utf-8"))
        require(config["schema_version"] == 1, "unsupported_config")
        save(output / "build-input.json", {"config": file_record(config_path), "python": sys.version,
             "scope": config["scope"], "benchmark_programs_executed": 0, "build_entry_guard": guard_facts})
        parent = json.loads(Path("/app/pin-audit.json").read_text(encoding="utf-8"))["installed"]
        before = installed_pip()
        require(len(before) == config["pip_parent_count"] and before == parent, "parent_pip_pin_mismatch")
        parent_files = [Path("/app") / name for name in ("pip-install-report.json", "pip-build-tools-report.json", "pip-freeze.txt",
                        "pip-check.txt", "pip-bootstrap.txt", "pin-audit.json", "requirements.txt", "constraints.txt")]
        parent_hashes = [file_record(path) for path in parent_files]
        save(output / "pip-before.json", {"installed": before, "parent_files": parent_hashes})
        records = verify_indexes(config, output)
        install_debian(config, output, records)
        install_stopwords(config, output)
        after = installed_pip()
        require(after == before and [file_record(path) for path in parent_files] == parent_hashes, "pip_parent_changed")
        save(output / "pip-after.json", {"installed": after, "unchanged": True, "parent_files": parent_hashes})
        asset_files = [Path(config["runtime_assets"]["font"])] + [Path(config["runtime_assets"]["tessdata"]) / (lang + ".traineddata") for lang in config["runtime_assets"]["languages"]]
        save(output / "ocr-asset-files.json", [file_record(path) for path in asset_files])
        save(output / "build-summary.json", {"status": "assets_installed_not_probed", "wall_seconds": time.monotonic() - started,
             "pip_distributions_unchanged": len(after), "benchmark_ready": False, "benchmark_programs_executed": 0,
             "synthetic_probes_executed_during_build": 0, "model_calls": 0, "dataset_rows_read": 0,
             "build_entry_guard": guard_facts})
        print("Verified asset installation completed; no probes executed.", flush=True)
    except Exception as error:
        save(output / "build-failure.json", {"error_type": type(error).__name__, "message": str(error), "wall_seconds": time.monotonic() - started})
        raise


if __name__ == "__main__":
    main()
