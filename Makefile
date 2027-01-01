# The gate: `make check`. Nothing is committed unless it passes (.agents/WORKING.md).
# It runs the plugin's own code from this checkout, never a released version.

PLUGIN := plugins/discipline
DISCIPLINE := $(PLUGIN)/bin/discipline

.PHONY: check lint test discipline validate

check: lint test discipline validate

# Every Python module (the plugin's, bench/'s and .github's) compiles, and the workflow script parses
# (a workflow ends with a top-level `return`, so it is parsed as a function body), as do the tests'
# node helpers. compileall -q prints nothing unless a module fails to compile, and then names the file
# and line.
lint:
	python3 -m compileall -q $(PLUGIN)/src $(PLUGIN)/hooks $(PLUGIN)/tests .github bench
	node $(PLUGIN)/tests/parse_workflow.js $(PLUGIN)/workflows/*.js
	for f in $(PLUGIN)/tests/*.js; do node --check "$$f" || exit 1; done

# The plugin's tests, then bench/'s (the runner benchmark's tools, docs/proposals/runner-benchmark.md §3.3).
test:
	cd $(PLUGIN) && python3 -m unittest discover -s tests
	cd bench && python3 -m unittest discover -s tests

discipline:
	$(DISCIPLINE) check

# The plugin and marketplace manifests, where the claude CLI is installed (it isn't in CI).
validate:
	@if command -v claude > /dev/null; then claude plugin validate $(PLUGIN) && claude plugin validate .; \
	else echo "claude CLI not installed: plugin validation skipped"; fi
