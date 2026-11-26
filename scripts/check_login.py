import os
from pathlib import Path

from bam_masterdata.openbis.login import ologin
from dotenv import load_dotenv

env_file = Path(__file__).resolve().parent.parent.parent / "playground" / ".env"

print(f"Loading {env_file}")

load_dotenv(env_file)

url = os.environ["OPENBIS_URL"]

print(f"Connecting to {url}")

ob = ologin(url)

print("Login successful")
print(ob)
