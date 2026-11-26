# scripts/check_connection.py

import os
from pathlib import Path

from bam_masterdata.openbis.login import ologin
from dotenv import load_dotenv

# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

SPACE = "1.7_JLISEC"
PROJECT = "MS-ZENTRUM"
COLLECTION = "PROJ.MSC7693"


# ---------------------------------------------------------------------
# Load .env
# ---------------------------------------------------------------------

env_file = Path(__file__).resolve().parent.parent.parent / "playground" / ".env"

print(f"Loading {env_file}")

if not env_file.exists():
    raise FileNotFoundError(env_file)

load_dotenv(env_file)

url = os.environ["OPENBIS_URL"]

print(f"Connecting to {url}")

ob = ologin(url)

print("Login successful")


# ---------------------------------------------------------------------
# Space
# ---------------------------------------------------------------------

print("\n=== SPACE ===")

space = ob.get_space(SPACE)

if space is None:
    raise RuntimeError(f"Space '{SPACE}' not found")

print(f"Found space: {space.code}")


# ---------------------------------------------------------------------
# Project
# ---------------------------------------------------------------------

print("\n=== PROJECT ===")

project_identifier = f"/{SPACE}/{PROJECT}"

project = ob.get_project(project_identifier)

if project is None:
    raise RuntimeError(f"Project '{project_identifier}' not found")

print(f"Found project: {project.code}")
print(f"Identifier    : {project.identifier}")


# ---------------------------------------------------------------------
# Collection / Experiment
# ---------------------------------------------------------------------

print("\n=== EXPERIMENTS ===")

experiments = project.get_experiments()

for exp in experiments:
    print(f"code={exp.code} | identifier={exp.identifier}")

print("\n=== COLLECTION ===")

COLLECTION_IDENTIFIER = f"/{SPACE}/{PROJECT}/{COLLECTION}"
collection = ob.get_experiment(COLLECTION_IDENTIFIER)

if collection is None:
    print(
        f"Collection '{COLLECTION}' not found (or identifier required instead of code)"
    )
else:
    print(f"Found collection: {collection.code}")
    print(f"Identifier      : {collection.identifier}")

print("\n=== OBJECTS ===")

objects = collection.get_objects()

print(f"Objects found: {len(objects)}")

for obj in objects:
    print(obj.code)

# ---------------------------------------------------------------------
# Diagnostic information
# ---------------------------------------------------------------------

print("\n=== SERVER ===")

try:
    print(f"openBIS version: {ob.get_server_information()}")
except Exception as exc:
    print(f"Could not retrieve server information: {exc}")

print("\nConnection check completed.")
