# PaperLens — developer shortcuts
# Everything here works with the standard library; `pdf` extras are optional.

PY ?= python
SRC := src
FIXTURE := examples/demo-report.html

.PHONY: help demo check test drift wheel shot clean

help:
	@echo "make demo    - render the bundled fixture to $(FIXTURE) (no API key)"
	@echo "make check   - validate the generated HTML"
	@echo "make test    - run the unittest suite"
	@echo "make drift   - compare the committed demo with a fresh build"
	@echo "make wheel   - build sdist + wheel and verify package data"
	@echo "make shot    - refresh reference screenshots (needs Chrome/Edge)"
	@echo "make clean   - remove build junk"

demo:
	PYTHONPATH=$(SRC) $(PY) -m paperlens demo -o $(FIXTURE)

check: demo
	PYTHONPATH=$(SRC) $(PY) -m paperlens check $(FIXTURE)

test:
	PYTHONPATH=$(SRC) $(PY) -m unittest discover -s tests -v

drift: demo
	PYTHONPATH=$(SRC) $(PY) -m paperlens demo -o build/demo-report.html -q
	$(PY) tools/check_drift.py --fresh build/demo-report.html

wheel:
	$(PY) -m build
	$(PY) tools/check_wheel.py

shot: demo
	PYTHONPATH=$(SRC) $(PY) tools/snapshot.py

clean:
	rm -rf build dist *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
