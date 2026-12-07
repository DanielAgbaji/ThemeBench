#!/bin/sh
cd "$(dirname "$0")"
[ -f .venv/bin/activate ] && . .venv/bin/activate
python -m streamlit run app.py
