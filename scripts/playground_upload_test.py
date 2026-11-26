import os
from pathlib import Path

from common import load_playground_env

env_file = load_playground_env()
print(f"Loaded {env_file}")

# Use the same runner as openbis-upload-helper (RunParsers, save() per object)
# so this script exercises the production upload path.
from bam_masterdata.cli.run_parser import RunParsers
from bam_masterdata.logger import logger
from bam_masterdata.openbis.login import ologin

from ms_wiff import MSWIFFParser

# The parser requires complete X.wiff / X.wiff.scan pairs.
data_dir = Path("tests/data")
files = [
    str(p) for p in sorted([*data_dir.glob("*.wiff"), *data_dir.glob("*.wiff.scan")])
]
print(files)
if not files:
    raise RuntimeError("No WIFF files found")

print("Uploading", len(files), "WIFF/scan files to playground...")
ob = ologin(os.environ["OPENBIS_URL"])
runner = RunParsers(
    openbis=ob,
    space_name="1.7_JLISEC",
    project_name="MS-ZENTRUM",
    collection_name="PROJ.MSC7693",
    files_parser={
        MSWIFFParser(
            parent_identifier="/1.7_EQUIPMENT/MEASUREMENT_DEVICES/INS.MS8186"
        ): files
    },
    logger=logger,
)
runner.run()
print("Upload completed.")
