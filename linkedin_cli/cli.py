"""CLI interface for LinkedIn automation."""

from pathlib import Path
from datetime import datetime

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.markdown import Markdown

from .auth import LinkedInAuth
from .api import LinkedInAPI
from .content import ContentManager

console = Console()


@click.group()
@click.version_option()
def cli():
    """LinkedIn CLI - Automate posting to your LinkedIn profile."""
    pass


# =============================================================================
# Auth Commands
# =============================================================================


@cli.group()
def auth():
    """Authentication commands."""
    pass


@auth.command("login")
def auth_login():
    """Start OAuth login flow."""
    try:
        auth = LinkedInAuth()

        if not auth.is_configured():
            console.print(
                "[red]Error:[/red] LinkedIn API credentials not configured.\n"
                "Please set LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET in your .env file.\n"
                "See .env.example for reference."
            )
            raise SystemExit(1)

        if auth.is_authenticated():
            console.print("[yellow]Already authenticated.[/yellow]")
            if not click.confirm("Do you want to re-authenticate?"):
                return

        console.print("[cyan]Starting LinkedIn authentication...[/cyan]")
        auth.start_auth_flow()
        console.print("[green]✓ Authentication successful![/green]")

        status = auth.get_status()
        console.print(f"  User URN: {status['user_urn']}")
        console.print(f"  Token expires: {status['token_expires_at']}")

    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1)


@auth.command("status")
def auth_status():
    """Show current authentication status."""
    auth = LinkedInAuth()
    status = auth.get_status()

    table = Table(title="Authentication Status")
    table.add_column("Property", style="cyan")
    table.add_column("Value")

    table.add_row("Configured", "✓" if status["configured"] else "✗")
    table.add_row("Authenticated", "✓" if status["authenticated"] else "✗")
    table.add_row("User URN", status["user_urn"] or "N/A")
    table.add_row("Token Expires", status["token_expires_at"] or "N/A")

    console.print(table)

    if not status["configured"]:
        console.print(
            "\n[yellow]Tip:[/yellow] Set LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET in .env"
        )
    elif not status["authenticated"]:
        console.print("\n[yellow]Tip:[/yellow] Run 'linkedin auth login' to authenticate")


@auth.command("logout")
def auth_logout():
    """Clear stored authentication tokens."""
    auth = LinkedInAuth()
    auth.logout()
    console.print("[green]✓ Logged out successfully[/green]")


# =============================================================================
# Draft Commands
# =============================================================================


@cli.group()
def draft():
    """Draft management commands."""
    pass


@draft.command("list")
def draft_list():
    """List all available drafts."""
    manager = ContentManager()
    drafts = manager.list_drafts()

    if not drafts:
        console.print("[yellow]No drafts found.[/yellow]")
        console.print("Create one with: linkedin draft create")
        return

    table = Table(title="Available Drafts")
    table.add_column("ID", style="cyan")
    table.add_column("Title")
    table.add_column("Image", style="green")
    table.add_column("Visibility")
    table.add_column("Created")

    for d in drafts:
        table.add_row(
            d.id,
            d.title[:40] + "..." if len(d.title) > 40 else d.title,
            "✓" if d.image else "",
            d.visibility,
            d.created_at.strftime("%Y-%m-%d %H:%M"),
        )

    console.print(table)


@draft.command("show")
@click.argument("draft_id")
def draft_show(draft_id: str):
    """Show content of a specific draft."""
    manager = ContentManager()
    d = manager.get_draft(draft_id)

    if not d:
        console.print(f"[red]Draft not found:[/red] {draft_id}")
        raise SystemExit(1)

    # Validate draft
    issues = manager.validate_draft(d)

    panel_content = f"""**Title:** {d.title}

**Visibility:** {d.visibility}

**Image:** {d.image or 'None'}

**Created:** {d.created_at.strftime('%Y-%m-%d %H:%M')}

---

{d.text}
"""

    console.print(Panel(Markdown(panel_content), title=f"Draft: {d.id}"))

    if issues:
        console.print("\n[yellow]Validation Issues:[/yellow]")
        for issue in issues:
            console.print(f"  • {issue}")


@draft.command("create")
@click.option("--title", "-t", prompt="Post title", help="Title for the draft")
@click.option("--text", "-x", help="Post text (or use --file)")
@click.option("--file", "-f", "text_file", type=click.Path(exists=True), help="Read text from file")
@click.option("--image", "-i", type=click.Path(exists=True), help="Path to image file")
@click.option(
    "--visibility",
    "-v",
    type=click.Choice(["PUBLIC", "CONNECTIONS"]),
    default="PUBLIC",
    help="Post visibility",
)
@click.option("--id", "draft_id", help="Custom draft ID")
def draft_create(title: str, text: str, text_file: str, image: str, visibility: str, draft_id: str):
    """Create a new draft interactively."""
    if text_file:
        with open(text_file, "r") as f:
            text = f.read()
    elif not text:
        console.print("Enter post text (press Ctrl+D when done):")
        text = click.get_text_stream("stdin").read()

    manager = ContentManager()

    # Handle image path
    image_rel = None
    if image:
        image_path = Path(image)
        # Store relative path if in images directory
        images_dir = manager.paths["images"]
        try:
            image_rel = str(image_path.relative_to(images_dir))
        except ValueError:
            image_rel = str(image_path)

    d = manager.create_draft(
        title=title,
        text=text.strip(),
        image=image_rel,
        visibility=visibility,
        draft_id=draft_id,
    )

    console.print(f"[green]✓ Draft created:[/green] {d.id}")
    console.print(f"  File: {d.file_path}")


# =============================================================================
# Post Commands
# =============================================================================


@cli.command("post")
@click.argument("draft_id", required=False)
@click.option("--text", "-t", help="Post text directly (without draft)")
@click.option("--image", "-i", type=click.Path(exists=True), help="Path to image")
@click.option(
    "--visibility",
    "-v",
    type=click.Choice(["PUBLIC", "CONNECTIONS"]),
    default="PUBLIC",
    help="Post visibility",
)
@click.option("--dry-run", is_flag=True, help="Validate without posting")
def post(draft_id: str, text: str, image: str, visibility: str, dry_run: bool):
    """Publish a post to LinkedIn."""
    try:
        auth = LinkedInAuth()

        if not auth.is_authenticated():
            console.print("[red]Error:[/red] Not authenticated. Run 'linkedin auth login' first.")
            raise SystemExit(1)

        api = LinkedInAPI(auth)
        manager = ContentManager()

        # Determine content source
        if draft_id:
            d = manager.get_draft(draft_id)
            if not d:
                console.print(f"[red]Draft not found:[/red] {draft_id}")
                raise SystemExit(1)

            text = d.text
            image_path = d.get_image_path()
            visibility = d.visibility

            # Validate draft
            issues = manager.validate_draft(d)
            if issues:
                console.print("[yellow]Validation issues:[/yellow]")
                for issue in issues:
                    console.print(f"  • {issue}")

                if not dry_run and not click.confirm("Continue anyway?"):
                    raise SystemExit(0)

        elif text:
            image_path = Path(image) if image else None
        else:
            console.print("[red]Error:[/red] Provide a draft ID or --text")
            raise SystemExit(1)

        if dry_run:
            console.print("\n[cyan]Dry run - would publish:[/cyan]")
            console.print(Panel(text, title="Post Content"))
            if image_path:
                console.print(f"  Image: {image_path}")
            console.print(f"  Visibility: {visibility}")
            return

        # Confirm before posting
        console.print("\n[cyan]About to publish:[/cyan]")
        console.print(Panel(text[:200] + "..." if len(text) > 200 else text, title="Post Preview"))
        if image_path:
            console.print(f"  Image: {image_path}")
        console.print(f"  Visibility: {visibility}")

        if not click.confirm("\nPublish this post?"):
            console.print("[yellow]Cancelled[/yellow]")
            return

        # Publish
        with console.status("Publishing to LinkedIn..."):
            result = api.create_post(
                text=text,
                image_path=image_path,
                visibility=visibility,
            )

        console.print(f"[green]✓ Post published successfully![/green]")
        if result.get("post_urn"):
            console.print(f"  Post URN: {result['post_urn']}")

        # Move draft to published
        if draft_id and d:
            published_path = manager.move_to_published(d)
            console.print(f"  Draft moved to: {published_path}")

    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        raise SystemExit(1)


# =============================================================================
# Entry point
# =============================================================================


def main():
    """Main entry point."""
    cli()


if __name__ == "__main__":
    main()
