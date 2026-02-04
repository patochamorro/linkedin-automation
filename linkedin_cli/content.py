"""Content management for LinkedIn posts."""

import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import yaml

from .config import get_content_paths, load_config


@dataclass
class Draft:
    """Represents a post draft."""

    id: str
    title: str
    text: str
    image: Optional[str]
    visibility: str
    created_at: datetime
    file_path: Path

    @classmethod
    def from_file(cls, file_path: Path) -> "Draft":
        """Load a draft from a YAML file."""
        with open(file_path, "r") as f:
            data = yaml.safe_load(f)

        created_at = data.get("created_at")
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)
        elif created_at is None:
            created_at = datetime.now()

        return cls(
            id=file_path.stem,
            title=data.get("title", "Untitled"),
            text=data.get("text", ""),
            image=data.get("image"),
            visibility=data.get("visibility", "PUBLIC"),
            created_at=created_at,
            file_path=file_path,
        )

    def to_dict(self) -> dict:
        """Convert draft to dictionary."""
        return {
            "title": self.title,
            "text": self.text,
            "image": self.image,
            "visibility": self.visibility,
            "created_at": self.created_at.isoformat(),
        }

    def save(self):
        """Save draft to file."""
        with open(self.file_path, "w") as f:
            yaml.dump(self.to_dict(), f, default_flow_style=False, allow_unicode=True)

    def get_image_path(self) -> Optional[Path]:
        """Get the full path to the image file."""
        if not self.image:
            return None

        # Check if it's already an absolute path
        image_path = Path(self.image)
        if image_path.is_absolute() and image_path.exists():
            return image_path

        # Check relative to content/images
        paths = get_content_paths()
        images_path = paths["images"] / self.image
        if images_path.exists():
            return images_path

        # Check relative to draft file
        relative_path = self.file_path.parent / self.image
        if relative_path.exists():
            return relative_path

        return None


class ContentManager:
    """Manage draft content for LinkedIn posts."""

    def __init__(self):
        """Initialize content manager."""
        self.paths = get_content_paths()
        self.config = load_config()
        self._ensure_directories()

    def _ensure_directories(self):
        """Create content directories if they don't exist."""
        for path in self.paths.values():
            path.mkdir(parents=True, exist_ok=True)

    def list_drafts(self) -> list[Draft]:
        """List all available drafts."""
        drafts_dir = self.paths["drafts"]
        drafts = []

        for file_path in sorted(drafts_dir.glob("*.yaml")):
            try:
                draft = Draft.from_file(file_path)
                drafts.append(draft)
            except Exception as e:
                print(f"Warning: Could not load {file_path}: {e}")

        return drafts

    def get_draft(self, draft_id: str) -> Optional[Draft]:
        """Get a specific draft by ID."""
        drafts_dir = self.paths["drafts"]
        file_path = drafts_dir / f"{draft_id}.yaml"

        if not file_path.exists():
            # Try finding by partial match
            matches = list(drafts_dir.glob(f"*{draft_id}*.yaml"))
            if len(matches) == 1:
                file_path = matches[0]
            elif len(matches) > 1:
                raise ValueError(f"Multiple drafts match '{draft_id}': {[m.stem for m in matches]}")
            else:
                return None

        return Draft.from_file(file_path)

    def create_draft(
        self,
        title: str,
        text: str,
        image: Optional[str] = None,
        visibility: str = "PUBLIC",
        draft_id: Optional[str] = None,
    ) -> Draft:
        """Create a new draft."""
        if draft_id is None:
            # Generate ID from timestamp
            draft_id = datetime.now().strftime("post-%Y%m%d-%H%M%S")

        file_path = self.paths["drafts"] / f"{draft_id}.yaml"

        if file_path.exists():
            raise ValueError(f"Draft '{draft_id}' already exists")

        draft = Draft(
            id=draft_id,
            title=title,
            text=text,
            image=image,
            visibility=visibility,
            created_at=datetime.now(),
            file_path=file_path,
        )
        draft.save()
        return draft

    def move_to_published(self, draft: Draft) -> Path:
        """Move a draft to the published directory."""
        published_dir = self.paths["published"]
        published_path = published_dir / draft.file_path.name

        # Add published timestamp to the content
        data = draft.to_dict()
        data["published_at"] = datetime.now().isoformat()

        with open(published_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)

        # Remove from drafts
        draft.file_path.unlink()

        return published_path

    def validate_draft(self, draft: Draft) -> list[str]:
        """Validate a draft and return list of issues."""
        issues = []
        max_length = self.config.get("content", {}).get("max_text_length", 3000)

        if not draft.text.strip():
            issues.append("Post text is empty")

        if len(draft.text) > max_length:
            issues.append(f"Post text exceeds {max_length} characters ({len(draft.text)} chars)")

        if draft.image:
            image_path = draft.get_image_path()
            if image_path is None:
                issues.append(f"Image not found: {draft.image}")
            elif not self._is_valid_image(image_path):
                issues.append(f"Invalid image format: {image_path.suffix}")

        if draft.visibility not in ("PUBLIC", "CONNECTIONS"):
            issues.append(f"Invalid visibility: {draft.visibility}")

        return issues

    def _is_valid_image(self, path: Path) -> bool:
        """Check if the file is a valid image format."""
        valid_extensions = {".png", ".jpg", ".jpeg", ".gif"}
        return path.suffix.lower() in valid_extensions

    def list_published(self) -> list[Draft]:
        """List all published posts."""
        published_dir = self.paths["published"]
        posts = []

        for file_path in sorted(published_dir.glob("*.yaml"), reverse=True):
            try:
                draft = Draft.from_file(file_path)
                posts.append(draft)
            except Exception as e:
                print(f"Warning: Could not load {file_path}: {e}")

        return posts
