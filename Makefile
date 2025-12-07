.PHONY: run setup clean debug check

VENV := venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

# Create venv if it doesn't exist
$(VENV)/bin/activate:
	python -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

# Run the main script (auto-creates venv and installs deps if needed)
run: $(VENV)/bin/activate
	$(PYTHON) src/main.py

# Set up the environment explicitly
setup: $(VENV)/bin/activate
	@echo "Environment ready!"

# Clean output artifacts
clean:
	rm -rf out/*
	mkdir -p out

# Run with verbose logging
debug: $(VENV)/bin/activate
	DEBUG=1 $(PYTHON) src/main.py

# Validate outputs exist
check:
	@echo "Checking output artifacts..."
	@test -f out/extracted_data.json || (echo "Missing: extracted_data.json" && exit 1)
	@test -f out/conflicts.json || (echo "Missing: conflicts.json" && exit 1)
	@test -f out/user_decisions.json || (echo "Missing: user_decisions.json" && exit 1)
	@test -f out/term_sheet.md || (echo "Missing: term_sheet.md" && exit 1)
	@test -f out/execution_log.json || (echo "Missing: execution_log.json" && exit 1)
	@echo "All outputs present!"

# Clean everything including venv
cleanall: clean
	rm -rf $(VENV)