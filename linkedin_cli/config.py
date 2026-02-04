"""Configuration loader for LinkedIn CLI."""

from pathlib import Path

import yaml


def find_config_file() -> Path:
    """Find the config.yaml file."""
    # Check current directory first
    local_config = Path("config.yaml")
    if local_config.exists():
        return local_config

    # Check package directory
    package_dir = Path(__file__).parent.parent
    package_config = package_dir / "config.yaml"
    if package_config.exists():
        return package_config

    raise FileNotFoundError(
        "config.yaml not found. Please create it from config.yaml.example"
    )


def load_config() -> dict:
    """Load configuration from YAML file."""
    config_path = find_config_file()
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def get_content_paths() -> dict:
    """Get content directory paths."""
    config = load_config()
    content = config.get("content", {})
    base = Path(".")

    return {
        "drafts": base / content.get("drafts_dir", "content/drafts"),
        "published": base / content.get("published_dir", "content/published"),
        "images": base / content.get("images_dir", "content/images"),
    }
