#!/bin/sh
set -e

alembic upgrade head
python -m app.seeds.bootstrap
nginx
python run.py
