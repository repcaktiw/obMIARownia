"""Shared source, module and frozen application entry point."""
import sys


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ['--version']:
        from . import __version__
        print(__version__)
        return 0
    if len(args) == 2 and args[0] == '--self-test':
        from .selftest import run
        return run(args[1])
    # Preserve the original launcher behaviour for all other arguments.
    from .gui import main as gui_main
    gui_main()
    return 0
