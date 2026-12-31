from fastapi import FastAPI
from utls.logger import setup_logging

setup_logging()

app = FastAPI()