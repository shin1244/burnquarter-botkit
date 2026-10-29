"""Plays a bot against the AI several times on a local practice server and prints the record.

    python play.py examples/basic_macro.py --games 5
    python play.py examples/basic_macro.py --games 4 --team alternate --opponent policy
    python play.py --help
"""
from burnquarter.cli import main

if __name__ == "__main__":
    main()
