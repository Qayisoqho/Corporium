"""Compatibility entry point for the local browser server."""
import sys

from corporium import server

if __name__ == '__main__':
    server.main()
else:
    sys.modules[__name__] = server
