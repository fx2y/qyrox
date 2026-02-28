"""C2B: blob store replaced by artifact store. Model call audit stored in artifact table.

Tests for model-call artifact persistence moved to test_execute_run.py.
This file is intentionally minimal (tombstone for removed BlobRepo/persist_model_call).
"""
# BlobRepo and persist_model_call removed in C2B (learning: artifact table replaces blob+tool tables).
