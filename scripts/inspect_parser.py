from pathlib import Path

from ms_wiff import MSWIFFParser

parser = MSWIFFParser()

file = Path("tests/data/LC_one_sam.wiff")

print(f"Parsing: {file}")
print(parser)
print(type(parser))
print(dir(parser))

import inspect

print(inspect.signature(parser.parse))
print(inspect.getdoc(parser.parse))

from bam_masterdata.logger import logger
from bam_masterdata.metadata.entities import CollectionType

from ms_wiff.parser import MSWIFFParser

parser = MSWIFFParser()

collection = CollectionType()

parser.parse(
    ["tests/data/LC_one_sam.wiff"],
    collection,
    logger,
)

print(f"Objects: {len(collection.attached_objects)}")

for code, obj in collection.attached_objects.items():
    print()
    print("Code:", code)
    print("Name:", obj.name)
    print("Object code:", obj.code)
    print("Datasets:", obj.datasets)

first = next(iter(collection.attached_objects.values()))

print(type(first))
print(dir(first))

# from pprint import pprint

first = next(iter(collection.attached_objects.values()))

print(first.model_dump_json(indent=2))

print(first.name)
print(first.code)
print(first.notes)

print(first.properties)

pfor key, value in first.model_dump(exclude_none=True).items():
    print(f"{key}: {type(value)}")
