#!/bin/bash
set -e
pip install -r requirements-render.txt
python manage.py collectstatic --noinput
