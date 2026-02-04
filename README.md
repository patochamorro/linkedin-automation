# LinkedIn CLI

A command-line tool to automate posting content (text + images) to your LinkedIn profile using the official LinkedIn API.

## Features

- OAuth 2.0 authentication with automatic token refresh
- Draft management with YAML files
- Post text-only or text + image content
- Preview and validate posts before publishing
- Move published drafts to archive

## Prerequisites

- Python 3.10+
- LinkedIn Developer account

## Setup

### 1. Create LinkedIn App

1. Go to [LinkedIn Developer Portal](https://www.linkedin.com/developers/)
2. Click "Create app"
3. Fill in the required information:
   - App name: Your app name
   - LinkedIn Page: Associate with a company page (required)
   - App logo: Upload a logo
4. Under "Products" tab, request access to **"Share on LinkedIn"**
5. Wait for approval (usually instant for personal use)

### 2. Configure OAuth

1. Go to the "Auth" tab of your app
2. Note your **Client ID** and **Client Secret**
3. Add a redirect URL: `http://localhost:8000/callback`

### 3. Install the CLI

```bash
# Clone or download this repository
cd linkedin

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -e .
```

### 4. Configure Credentials

```bash
# Copy the example env file
cp .env.example .env

# Edit .env and add your credentials
# LINKEDIN_CLIENT_ID=your_client_id
# LINKEDIN_CLIENT_SECRET=your_client_secret
```

## Usage

### Authentication

```bash
# Login (opens browser for OAuth)
linkedin auth login

# Check authentication status
linkedin auth status

# Logout (clear tokens)
linkedin auth logout
```

### Managing Drafts

Drafts are stored as YAML files in `content/drafts/`.

```bash
# List all drafts
linkedin draft list

# Show a specific draft
linkedin draft show example-post

# Create a new draft interactively
linkedin draft create --title "My Post" --text "Post content here"

# Create draft from a text file
linkedin draft create --title "My Post" --file content.txt

# Create draft with image
linkedin draft create --title "My Post" --text "Content" --image ./photo.png
```

#### Draft YAML Format

```yaml
# content/drafts/my-post.yaml
title: "My LinkedIn Post"
text: |
  This is the post content.
  It can span multiple lines.

  #hashtag1 #hashtag2
image: "images/my-image.png"  # optional, relative to content/
visibility: "PUBLIC"  # PUBLIC or CONNECTIONS
created_at: "2026-02-04T10:00:00"
```

### Publishing Posts

```bash
# Publish a draft
linkedin post example-post

# Publish with dry-run (validate without posting)
linkedin post example-post --dry-run

# Publish text directly (no draft)
linkedin post --text "Hello LinkedIn!"

# Publish text with image
linkedin post --text "Check out this image!" --image ./photo.png

# Set visibility
linkedin post --text "For connections only" --visibility CONNECTIONS
```

## Project Structure

```
linkedin/
├── linkedin_cli/
│   ├── __init__.py
│   ├── cli.py           # CLI commands
│   ├── auth.py          # OAuth 2.0 authentication
│   ├── api.py           # LinkedIn API wrapper
│   ├── content.py       # Draft management
│   └── config.py        # Configuration loader
├── content/
│   ├── drafts/          # Pending posts (.yaml)
│   ├── published/       # Published posts (.yaml)
│   └── images/          # Images for posts
├── config.yaml          # App configuration
├── .env                 # Secrets (not in git)
├── .env.example         # Example env file
├── requirements.txt
├── pyproject.toml
└── README.md
```

## LinkedIn API Scopes

The CLI requests these OAuth scopes:

- `openid` - OpenID Connect authentication
- `profile` - Access to basic profile info
- `w_member_social` - Permission to post on behalf of the user

## Limitations

- LinkedIn API rate limits apply (see [LinkedIn API docs](https://learn.microsoft.com/en-us/linkedin/shared/api-guide/concepts/rate-limits))
- Images must be PNG, JPG, JPEG, or GIF
- Post text limited to 3000 characters
- The "Share on LinkedIn" product may require approval

## Troubleshooting

### "Client ID and Secret not configured"

Ensure your `.env` file contains valid `LINKEDIN_CLIENT_ID` and `LINKEDIN_CLIENT_SECRET`.

### "Token expired"

Run `linkedin auth login` to re-authenticate.

### "Failed to create post"

Check that your app has the "Share on LinkedIn" product enabled and approved.

## Security

- Never commit your `.env` file
- Tokens are stored locally in `.env`
- The callback server only runs during authentication

## License

MIT
