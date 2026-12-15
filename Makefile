PY = .venv/bin/python
export UV_CACHE_DIR ?= /tmp/ssa-uv
export npm_config_cache ?= /tmp/ssa-npm

.PHONY: setup build run test browser
setup:
	test -x $(PY) || uv venv --python 3.13 .venv
	uv pip install --python $(PY) -r requirements.txt
	cd frontend && npm ci --no-audit --no-fund
	$(MAKE) build

build:
	cd frontend && npm run build

run:
	$(PY) -m uvicorn ssa.api:app --host 127.0.0.1 --port 8765

test:
	$(PY) -m pytest -q

browser: build
	cd frontend && npm run test:e2e
