#!/usr/bin/env python3
"""Compatibility entry: OS-locked publisher. Legacy main-push modes are retired."""
import sys
from gama_sync import main

if __name__ == '__main__':
    sys.argv.insert(1, 'push')
    sys.exit(main())
