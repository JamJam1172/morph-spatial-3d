"""Build an installable MorphUI Skill ZIP. Run from the repository or the installed package."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    skill_dir = Path(__file__).resolve().parents[1]
    package_files = [skill_dir / "SKILL.md"]
    for directory, pattern in (
        ("assets", "three.min.js"),
        ("scripts", "*.py"),
        ("references", "*.md"),
        ("references", "*.json"),
        ("examples", "*.json"),
    ):
        package_files.extend(sorted((skill_dir / directory).glob(pattern)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.output, "w", compression=ZIP_DEFLATED) as archive:
        for path in package_files:
            archive.write(path, Path("morph-spatial-3d") / path.relative_to(skill_dir))
    print(args.output)


if __name__ == "__main__":
    main()
