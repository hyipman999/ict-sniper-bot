"""
Script pour pré-générer des licences.
Usage: python generate_licenses.py [count]
"""
import asyncio
import sys
from dotenv import load_dotenv
load_dotenv()
from db import generate_licenses


async def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    print(f"Generating {count} licenses...")
    keys = await generate_licenses(count)

    # Save to file
    with open("licenses.txt", "w") as f:
        for k in keys:
            f.write(k + "\n")

    print(f"\n{len(keys)} licenses generated and saved to licenses.txt")
    print(f"\nFirst 5:")
    for k in keys[:5]:
        print(f"  {k}")
    print(f"  ...")


if __name__ == "__main__":
    asyncio.run(main())
