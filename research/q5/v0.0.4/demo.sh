#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 q5.py build
python3 q5.py run example.json --verify
