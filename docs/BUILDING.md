# Building Saghi-mac

Saghi-mac is a Python app (PySide6 GUI, a local FastAPI server, and a quantized Arabic speech model run by transcribe.cpp) that is packaged as an offline, Apple-silicon-only bundle.

## Layout

```
saghi-mac/saghi/        the app (engine, API, UI)
saghi-mac/dev/          tests and requirements-arm64.txt
saghi-mac/packaging/    build_bundle.py, install-saghi.command, Install-Saghi-mac.command, docs
.github/workflows/      build-app.yml
```

## How `build_bundle.py` works

`saghi-mac/packaging/build_bundle.py` assembles `saghi-mac/packaging/output/Saghi-Mac-Portable/` in six stages. Each stage skips work that is already done, so you can re-run it after a failure.

1. Downloads a pinned arm64 python-build-standalone CPython (URL and sha256 are pinned in the script) into the cache and unpacks it to `python-runtime/`.
2. Runs `pip download --platform macosx_13_0_arm64 --python-version 3.12 --only-binary=:all:` for `saghi-mac/dev/requirements-arm64.txt` into `wheels/`. This fetches Apple-silicon wheels even from another machine.
3. Copies `saghi-mac/saghi/` to `saghi/`.
4. Copies the Q6_K ("Fast") and Q8_0 ("Full") `.gguf` files to `model-gguf/` (size and sha256 of each checked against the pinned values, with the model's `LICENSE` and `NOTICE`) and the compiled `transcribe-cli` to `bin/` (with transcribe.cpp's license).
5. Copies `install-saghi.command`, the Arabic docs, the LaunchAgent template and the requirements file.
6. Writes `MANIFEST.json` with checksums.

### Environment variables

| Variable | Meaning |
|---|---|
| `SAGHI_GGUF_SRC` | The `cohere-transcribe-arabic-07-2026-Q6_K.gguf` file (Fast). |
| `SAGHI_GGUF_FULL_SRC` | The `cohere-transcribe-arabic-07-2026-Q8_0.gguf` file (Full). |
| `SAGHI_TRANSCRIBE_CLI` | The compiled `transcribe-cli` (arm64). |
| `SAGHI_GGUF_NOTICES_DIR` | Folder with `LICENSE`, `NOTICE` (the model) and `LICENSE-transcribe.cpp`. |
| `SAGHI_PACKAGING_SCRATCH` | Cache directory for big downloads. Default: `saghi-mac/packaging/.cache`. |
| `SAGHI_PACKAGING_PIP_PYTHON` | Python used for `pip download`. Default: the Python that runs the script. |
| `SAGHI_VERSION` | Version written to `MANIFEST.json`. Default: `0.1.0`. |

Runtime variables used by the app itself: `SAGHI_MODEL_DIR` (where the model is; set by the installed launcher), `SAGHI_DATA_DIR` (data folder, default `~/Library/Application Support/Saghi`).

### Get the model and the binary

The workflow does both by itself. By hand:

```bash
# Fast model (1.97 GB, sha256 f0fc615d...1ff4, pinned revision 715cbe09...); the Full model
# cohere-transcribe-arabic-07-2026-Q8_0.gguf (2.41 GB, sha256 910de5c9...ef16) is fetched the same way
curl -L -o cohere-transcribe-arabic-07-2026-Q6_K.gguf \
  https://huggingface.co/handy-computer/cohere-transcribe-arabic-07-2026-gguf/resolve/715cbe09ca9b60fc1e497db1e4478fa9fcf4ac21/cohere-transcribe-arabic-07-2026-Q6_K.gguf
# binary: transcribe.cpp commit adfc50210a3f026a655a3e19937d90ef2bf0728c
cmake -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 \
  -DTRANSCRIBE_BUILD_TESTS=OFF -DTRANSCRIBE_BUILD_EXAMPLES=ON && cmake --build build --target transcribe-cli
```

Then set the three variables above and run `python3 saghi-mac/packaging/build_bundle.py`. Use Python 3.12 (or any Python whose `pip` can reach PyPI).

## The GitHub workflow

`.github/workflows/build-app.yml` is run by hand (Actions tab, "Run workflow", with a `version` input and a `publish` switch). With `publish` off (the default) it builds and tests everything and publishes nothing: use that for a dry run. On a `macos-15` Apple-silicon runner it:

1. Builds `transcribe-cli` from transcribe.cpp at a pinned commit (static, Metal embedded, deployment target 13.0), and fails if it links anything outside `/usr/lib` and `/System/Library`.
2. Downloads the Q6_K and Q8_0 `.gguf` files from Hugging Face at a pinned revision, verifies each sha256, and fetches the license texts.
3. Runs `build_bundle.py`, which also writes `saghi/_version.py` into the bundle (the version, and the sha256 of `requirements-arm64.txt`).
4. Smoke-tests: runs the installer (`SAGHI_NO_LAUNCH=1`, no login item), checks the app, that `saghi` imports with the right version, that the engine finds `transcribe-cli` and both `.gguf` files (one per variant), and that torch is absent; starts the local API headless and checks `/api/health`.
5. Transcribes a spoken Arabic sentence (macOS `say`) with the installed engine.
6. Zips the bundle, splits it into parts under 2 GB (GitHub's limit per file; about 3 parts for the 0.3.1 bundle), makes the small code-only `Saghi-mac-app-v<version>.zip` (`saghi/` + `requirements-arm64.txt`), and writes `SHA256SUMS` (parts, full zip, app zip, installer).
7. Only when `publish` is on: creates or updates the release `v<version>` with the parts, `Saghi-mac-app-v<version>.zip`, `SHA256SUMS`, `Install-Saghi-mac.command` and `Install-Saghi-mac.zip` (the same installer in a zip, which keeps its run permission).

The in-app updater (`saghi/updater.py`) reads the newest `v<number>` release. If the release's `REQUIREMENTS_SHA256` matches the installed one, it swaps in `saghi/` from the app zip (a light update); otherwise it runs `Install-Saghi-mac.command` (a full update). It refuses any file that has no matching line in `SHA256SUMS`. To ship an update, run the workflow with a higher version number and `publish` on. Going from v0.2.x to v0.3.0 changes the requirements file, so it is a full update; the installer also removes the old 3.8 GB PyTorch model and the torch libraries.

The end-user installer `Install-Saghi-mac.command` downloads those parts with `curl` (32 parallel byte-range connections, because GitHub limits the speed of each single connection), verifies them, joins them and runs the bundled `install-saghi.command`.

## Keeping macOS permissions across updates

Updates rewrite files inside Saghi.app, so it is re-signed afterwards (`saghi/bundle_sign.py`). An ad-hoc signature is tied to the bundle's exact hash, so macOS then treats it as a new app and the Microphone, Accessibility and Input Monitoring permissions must be granted again. If the Mac has a code-signing certificate (any "Apple Development" identity works), opt in once:

```bash
security find-identity -v -p codesigning          # copy the 40-character SHA-1 of the identity
echo <SHA-1> > ~/Library/Application\ Support/Saghi/signing_identity
codesign --force -s <SHA-1> ~/Applications/Saghi.app
```

Then reset the three permissions (`tccutil reset Microphone|Accessibility|ListenEvent io.github.alpha2xyz.saghi-mac`) and grant them once. Later updates sign with the same certificate and the permissions stay. The file is local; never commit it.

## Running the tests

The tests in `saghi-mac/dev/` are plain scripts (no pytest needed). Run them from `saghi-mac/`:

```bash
cd saghi-mac
python3 dev/test_cleanup.py
python3 dev/test_hotkey_logic.py
QT_QPA_PLATFORM=offscreen PYTHONPATH=. python3 dev/test_new_options.py   # settings, history, login item, updater, GUI
PYTHONPATH=. python3 dev/test_segmentation.py     # needs numpy
```

The GUI and API tests need the app's dependencies (`pip install -r dev/requirements-arm64.txt`), and set `QT_QPA_PLATFORM=offscreen` themselves. Give them a scratch data folder: `SAGHI_DATA_DIR=$(mktemp -d)`.

Two tests run a real model inference and are skipped unless you provide the model:

- `dev/test_dictation_flow.py`: needs `SAGHI_MODEL_DIR` (a PyTorch model folder that has `examples/sample1.wav`).
- `dev/test_gui_filejob.py`: needs `SAGHI_MODEL_DIR` and `SAGHI_TEST_WAV` (a short Arabic WAV).

The app itself no longer ships that PyTorch model; the PyTorch engine (`saghi/engine.py`, `SAGHI_ENGINE=pytorch`) stays for developer machines that have the model folder.

## Local API token

Every API route except `GET /api/health` needs `Authorization: Bearer <token>`. The token is created on first use in `<data dir>/api_token` (mode 0600); `python -m saghi.cli token` prints it and `--rotate` replaces it (takes effect at once, no restart). Requests with a foreign `Host` or any `Origin` header get 403. `dev/test_api_token.py` covers this (stub engine, no model).
