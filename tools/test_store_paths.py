"""Locate one local fixture store without sharing writable working databases."""
import os
from pathlib import Path


def shared_root(source):
    source = Path(source).resolve()
    configured = os.environ.get('CORPORIUM_TEST_STORE_ROOT')
    if configured:
        candidate = Path(configured).absolute()
        if not (candidate / 'build/test-materials/catalog.json').is_file():
            raise ValueError('CORPORIUM_TEST_STORE_ROOT must contain the test material catalog')
    elif source.name == 'github' and (source.parent / 'build/test-materials/catalog.json').is_file():
        candidate = source.parent
    else:
        candidate = source
    for path in (candidate, *candidate.parents):
        if path.is_symlink() or path.is_junction():
            raise ValueError('Shared test store cannot use directory links')
    return candidate.resolve()
