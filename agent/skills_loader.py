from __future__ import annotations

from pathlib import Path
from config import settings


def load_skill(skill_name: str) -> str:
    """A6: Load matching skills/*.md attacker prompt."""
    skills_dir: Path = settings.SKILLS_DIR
    candidates = [
        skills_dir / f"{skill_name}.md",
        skills_dir / skill_name / "SKILL.md",
    ]
    for path in candidates:
        if path.exists():
            return path.read_text(encoding="utf-8")
    return ""


def load_all_skills() -> dict[str, str]:
    """Load all available *.md files from skills/."""
    skills_dir: Path = settings.SKILLS_DIR
    loaded: dict[str, str] = {}
    if not skills_dir.exists():
        return loaded
    for md_file in sorted(skills_dir.glob("*.md")):
        loaded[md_file.stem] = md_file.read_text(encoding="utf-8")
    return loaded
