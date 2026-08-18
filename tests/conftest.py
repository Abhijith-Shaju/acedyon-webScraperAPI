# tests/conftest.py
import os
import pytest

# Ensure tests run with zero delay jitter for sub-second test execution
os.environ["TESTING"] = "true"
