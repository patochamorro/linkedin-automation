"""LinkedIn API wrapper for posts and images."""

import mimetypes
from pathlib import Path
from typing import Optional

import requests

from .auth import LinkedInAuth
from .config import load_config


class LinkedInAPI:
    """Wrapper for LinkedIn REST API."""

    def __init__(self, auth: LinkedInAuth = None):
        """Initialize with authentication."""
        self.auth = auth or LinkedInAuth()
        self.config = load_config()
        self.api_base = self.config["api"]["api_base"]
        self.api_version = self.config["api"]["api_version"]

    def _headers(self) -> dict:
        """Get headers for API requests."""
        return {
            "Authorization": f"Bearer {self.auth.get_access_token()}",
            "Content-Type": "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": self.api_version,
        }

    def _upload_headers(self) -> dict:
        """Get headers for image upload."""
        return {
            "Authorization": f"Bearer {self.auth.get_access_token()}",
        }

    def upload_image(self, image_path: Path) -> str:
        """
        Upload an image to LinkedIn and return the image URN.

        Args:
            image_path: Path to the image file

        Returns:
            Image URN (e.g., "urn:li:image:...")
        """
        if not image_path.exists():
            raise FileNotFoundError(f"Image not found: {image_path}")

        # Step 1: Initialize upload
        user_urn = self.auth.get_user_urn()
        init_data = {
            "initializeUploadRequest": {
                "owner": user_urn,
            }
        }

        init_response = requests.post(
            f"{self.api_base}/rest/images?action=initializeUpload",
            headers=self._headers(),
            json=init_data,
        )

        if init_response.status_code != 200:
            raise Exception(f"Failed to initialize image upload: {init_response.text}")

        init_result = init_response.json()
        upload_url = init_result["value"]["uploadUrl"]
        image_urn = init_result["value"]["image"]

        # Step 2: Upload the image binary
        content_type = mimetypes.guess_type(str(image_path))[0] or "application/octet-stream"

        with open(image_path, "rb") as f:
            image_data = f.read()

        upload_headers = self._upload_headers()
        upload_headers["Content-Type"] = content_type

        upload_response = requests.put(
            upload_url,
            headers=upload_headers,
            data=image_data,
        )

        if upload_response.status_code not in (200, 201):
            raise Exception(f"Failed to upload image: {upload_response.text}")

        return image_urn

    def create_post(
        self,
        text: str,
        image_path: Optional[Path] = None,
        visibility: str = "PUBLIC",
    ) -> dict:
        """
        Create a post on LinkedIn.

        Args:
            text: Post text content
            image_path: Optional path to an image to attach
            visibility: "PUBLIC" or "CONNECTIONS"

        Returns:
            API response containing post info
        """
        user_urn = self.auth.get_user_urn()

        # Build post data
        post_data = {
            "author": user_urn,
            "commentary": text,
            "visibility": visibility,
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
        }

        # Add image if provided
        if image_path:
            image_urn = self.upload_image(image_path)
            post_data["content"] = {
                "media": {
                    "id": image_urn,
                }
            }

        response = requests.post(
            f"{self.api_base}/rest/posts",
            headers=self._headers(),
            json=post_data,
        )

        if response.status_code not in (200, 201):
            raise Exception(f"Failed to create post: {response.text}")

        # Get post ID from response header
        post_id = response.headers.get("x-restli-id", "")

        return {
            "success": True,
            "post_id": post_id,
            "post_urn": f"urn:li:share:{post_id}" if post_id else None,
        }

    def get_profile(self) -> dict:
        """Get the authenticated user's profile info."""
        response = requests.get(
            self.config["api"]["userinfo_url"],
            headers=self._headers(),
        )

        if response.status_code != 200:
            raise Exception(f"Failed to get profile: {response.text}")

        return response.json()
