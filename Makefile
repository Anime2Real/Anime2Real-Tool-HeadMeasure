PY := .venv/bin/python

.PHONY: setup test demo ios-build clean

setup:
	uv venv .venv --python 3.12
	uv pip install --python $(PY) -e ".[dev]"

test:
	$(PY) -m pytest

demo:
	$(PY) -m headmeasure demo --out-dir examples

ios-build:
	cd ios && xcodebuild -project HeadMeasure.xcodeproj -scheme HeadMeasure \
		-destination 'generic/platform=iOS Simulator' build CODE_SIGNING_ALLOWED=NO

clean:
	rm -rf .venv .pytest_cache build dist *.egg-info
