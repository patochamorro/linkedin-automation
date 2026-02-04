"""OAuth 2.0 authentication for LinkedIn API."""

import os
import secrets
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlencode, parse_qs, urlparse
from pathlib import Path
from datetime import datetime, timedelta

import requests
from dotenv import load_dotenv, set_key

from .config import load_config


class OAuthCallbackHandler(BaseHTTPRequestHandler):
    """HTTP handler to capture OAuth callback."""

    def do_GET(self):
        """Handle the OAuth callback redirect."""
        parsed = urlparse(self.path)
        query_params = parse_qs(parsed.query)

        if "code" in query_params:
            self.server.auth_code = query_params["code"][0]
            self.server.auth_state = query_params.get("state", [None])[0]
            self._send_response("Authentication successful! You can close this window.")
        elif "error" in query_params:
            error = query_params.get("error", ["unknown"])[0]
            description = query_params.get("error_description", [""])[0]
            self.server.auth_error = f"{error}: {description}"
            self._send_response(f"Authentication failed: {error}")
        else:
            self._send_response("Invalid callback request", status=400)

    def _send_response(self, message: str, status: int = 200):
        """Send HTTP response."""
        self.send_response(status)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        html = f"""
        <!DOCTYPE html>
        <html>
        <head><title>LinkedIn CLI Auth</title></head>
        <body style="font-family: sans-serif; text-align: center; padding: 50px;">
            <h1>{"✓" if status == 200 else "✗"} {message}</h1>
            <p>You can close this window and return to the terminal.</p>
        </body>
        </html>
        """
        self.wfile.write(html.encode())

    def log_message(self, format, *args):
        """Suppress default logging."""
        pass


class LinkedInAuth:
    """Handle LinkedIn OAuth 2.0 authentication."""

    def __init__(self, env_path: Path = None):
        """Initialize with configuration."""
        self.config = load_config()
        self.env_path = env_path or Path(".env")
        load_dotenv(self.env_path)

        self.client_id = os.getenv("LINKEDIN_CLIENT_ID")
        self.client_secret = os.getenv("LINKEDIN_CLIENT_SECRET")
        self.access_token = os.getenv("LINKEDIN_ACCESS_TOKEN")
        self.refresh_token = os.getenv("LINKEDIN_REFRESH_TOKEN")
        self.user_urn = os.getenv("LINKEDIN_USER_URN")

        expires_at = os.getenv("LINKEDIN_TOKEN_EXPIRES_AT")
        self.token_expires_at = datetime.fromisoformat(expires_at) if expires_at else None

    def _save_env(self, key: str, value: str):
        """Save a value to the .env file."""
        if not self.env_path.exists():
            self.env_path.touch()
        set_key(str(self.env_path), key, value)

    def is_configured(self) -> bool:
        """Check if client credentials are configured."""
        return bool(self.client_id and self.client_secret)

    def is_authenticated(self) -> bool:
        """Check if we have a valid access token."""
        if not self.access_token:
            return False
        if self.token_expires_at and datetime.now() >= self.token_expires_at:
            return False
        return True

    def get_authorization_url(self) -> tuple[str, str]:
        """Generate the OAuth authorization URL."""
        if not self.is_configured():
            raise ValueError("Client ID and Secret not configured. Check your .env file.")

        state = secrets.token_urlsafe(32)
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.config["oauth"]["redirect_uri"],
            "scope": " ".join(self.config["oauth"]["scopes"]),
            "state": state,
        }
        url = f"{self.config['api']['authorization_url']}?{urlencode(params)}"
        return url, state

    def start_auth_flow(self) -> bool:
        """Start the OAuth flow with local callback server."""
        auth_url, expected_state = self.get_authorization_url()

        # Parse redirect URI to get port
        redirect_uri = urlparse(self.config["oauth"]["redirect_uri"])
        port = redirect_uri.port or 8000

        # Start local server
        server = HTTPServer(("localhost", port), OAuthCallbackHandler)
        server.auth_code = None
        server.auth_state = None
        server.auth_error = None
        server.timeout = 120  # 2 minute timeout

        # Open browser
        print(f"Opening browser for LinkedIn authentication...")
        print(f"If the browser doesn't open, visit:\n{auth_url}\n")
        webbrowser.open(auth_url)

        print("Waiting for authentication callback...")
        while server.auth_code is None and server.auth_error is None:
            server.handle_request()

        if server.auth_error:
            raise Exception(f"Authentication failed: {server.auth_error}")

        if server.auth_state != expected_state:
            raise Exception("State mismatch - possible CSRF attack")

        # Exchange code for tokens
        return self._exchange_code(server.auth_code)

    def _exchange_code(self, code: str) -> bool:
        """Exchange authorization code for access token."""
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.config["oauth"]["redirect_uri"],
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }

        response = requests.post(
            self.config["api"]["token_url"],
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        if response.status_code != 200:
            raise Exception(f"Token exchange failed: {response.text}")

        token_data = response.json()
        self._save_tokens(token_data)
        self._fetch_user_info()
        return True

    def _save_tokens(self, token_data: dict):
        """Save tokens to .env file."""
        self.access_token = token_data["access_token"]
        self._save_env("LINKEDIN_ACCESS_TOKEN", self.access_token)

        if "refresh_token" in token_data:
            self.refresh_token = token_data["refresh_token"]
            self._save_env("LINKEDIN_REFRESH_TOKEN", self.refresh_token)

        # Calculate expiration time
        expires_in = token_data.get("expires_in", 3600)
        self.token_expires_at = datetime.now() + timedelta(seconds=expires_in)
        self._save_env("LINKEDIN_TOKEN_EXPIRES_AT", self.token_expires_at.isoformat())

    def _fetch_user_info(self):
        """Fetch and store user info (URN)."""
        headers = {
            "Authorization": f"Bearer {self.access_token}",
        }

        response = requests.get(
            self.config["api"]["userinfo_url"],
            headers=headers,
        )

        if response.status_code != 200:
            raise Exception(f"Failed to fetch user info: {response.text}")

        user_data = response.json()
        # The 'sub' field contains the user ID
        self.user_urn = f"urn:li:person:{user_data['sub']}"
        self._save_env("LINKEDIN_USER_URN", self.user_urn)

    def get_access_token(self) -> str:
        """Get the current access token, refreshing if needed."""
        if not self.access_token:
            raise Exception("Not authenticated. Run 'linkedin auth login' first.")

        # Check if token is expired or about to expire (5 min buffer)
        if self.token_expires_at:
            buffer = timedelta(minutes=5)
            if datetime.now() >= (self.token_expires_at - buffer):
                if self.refresh_token:
                    self._refresh_access_token()
                else:
                    raise Exception("Token expired. Run 'linkedin auth login' to re-authenticate.")

        return self.access_token

    def _refresh_access_token(self):
        """Refresh the access token using refresh token."""
        data = {
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }

        response = requests.post(
            self.config["api"]["token_url"],
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        if response.status_code != 200:
            raise Exception(f"Token refresh failed: {response.text}")

        token_data = response.json()
        self._save_tokens(token_data)

    def get_user_urn(self) -> str:
        """Get the authenticated user's URN."""
        if not self.user_urn:
            raise Exception("User URN not available. Run 'linkedin auth login' first.")
        return self.user_urn

    def logout(self):
        """Clear stored tokens."""
        self._save_env("LINKEDIN_ACCESS_TOKEN", "")
        self._save_env("LINKEDIN_REFRESH_TOKEN", "")
        self._save_env("LINKEDIN_TOKEN_EXPIRES_AT", "")
        self._save_env("LINKEDIN_USER_URN", "")
        self.access_token = None
        self.refresh_token = None
        self.token_expires_at = None
        self.user_urn = None

    def get_status(self) -> dict:
        """Get current authentication status."""
        return {
            "configured": self.is_configured(),
            "authenticated": self.is_authenticated(),
            "user_urn": self.user_urn,
            "token_expires_at": self.token_expires_at.isoformat() if self.token_expires_at else None,
        }
