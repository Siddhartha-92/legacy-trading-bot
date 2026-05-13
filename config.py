# File: config.py
import json
import os

# Carga la configuración desde config.json en el mismo directorio
_config_path = os.path.join(os.path.dirname(__file__), 'config.json')
with open(_config_path, 'r') as f:
    config = json.load(f)
