"""Lance un run unique du pipeline : python -m ventelligence"""
import json
import logging
import sys

from .config import Config
from .pipeline import executer

logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                    format="%(asctime)s %(levelname)s %(name)s - %(message)s")

if __name__ == "__main__":
    print(json.dumps(executer(Config.depuis_env()), ensure_ascii=False))
