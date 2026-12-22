"""Compatibility entry point for the Windows desktop."""
import sys

if __name__ == '__main__':
    from corporium.desktop_startup import launch

    launch(sys.argv[1:])
else:
    from corporium import desktop

    sys.modules[__name__] = desktop
