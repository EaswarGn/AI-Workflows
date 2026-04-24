import typer
from enum import Enum
from pathlib import Path
import subprocess
import sys
import urllib.request
import time

# 1. Define Enums for choices
class Provider(str, Enum):
    kilo = "kilo"
    claude = "claude"

app = typer.Typer(rich_markup_mode="rich")

def is_proxy_running(url="http://127.0.0.1:8899"):
    try:
        with urllib.request.urlopen(url, timeout=1):
            return True
    except Exception:
        return False

def run_command(command, input_data=None):
    try:
        result = subprocess.run(
            command,
            input=input_data,
            capture_output=True,
            text=True,
            shell=True,
            check=True
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        typer.echo(f"❌ Error: {e.stderr}", err=True)
        sys.exit(1)

@app.command()
def main(
    provider: Provider = typer.Option(
        Provider.kilo, "--provider", "-p", help="The AI tool to use"
    ),
    model: str = typer.Option(
        "openrouter/free", "--model", "-m", help="Override default model"
    ),
    output: Path = typer.Option(
        "commit_msg.txt", "--output", "-o", help="Output file path"
    ),
    context: str = typer.Option(
        "conventional commits", "--context", "-c", help="The format style"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Print to console instead of file"
    ),
):
    """
    [bold green]AI Commit Message Generator[/bold green]
    
    Generates a commit message based on staged changes using Kilo or Claude.
    """
    # Check for staged changes
    has_changes = subprocess.run("git diff --cached --quiet", shell=True).returncode
    if has_changes == 0:
        typer.echo("❌ Error: No staged changes found. Run 'git add' first.", err=True)
        raise typer.Exit(code=1)

    proxy_process = None
    
    try:
        # 2. Handle Proxy for Claude Provider
        if provider == Provider.claude:
            if not is_proxy_running():
                typer.echo("🌐 Starting OpenRouter Proxy...")
                proxy_process = subprocess.Popen(
                    "openrouter-proxy",
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )
                
                # Wait for port to open
                for _ in range(5):
                    if is_proxy_running(): break
                    time.sleep(1)
                
                if not is_proxy_running():
                    typer.echo("❌ Error: Proxy failed to start.", err=True)
                    raise typer.Exit(code=1)
            else:
                typer.echo("🌐 OpenRouter Proxy was already running.")

        # 3. Get the diff
        diff_text = run_command("git diff --cached")

        # 4. Construct Command
        prompt = (
            f"Write a descriptive git commit message based on this diff following the {context} format. "
            f"Output ONLY the message text."
        )

        if provider == Provider.claude:
            typer.echo(f"🤖 Generating with Claude Code ({model})...")
            exec_cmd = f"claude --model {model} -p '{prompt}' --allowedTools 'Read'"
        else:
            typer.echo(f"🤖 Generating with Kilo ({model})...")
            exec_cmd = f"kilo run --model {model} '{prompt}'"

        # 5. Execute
        commit_msg = run_command(exec_cmd, input_data=diff_text)
        
        if dry_run:
            typer.echo("\n[bold blue]--- GENERATED COMMIT MESSAGE ---[/bold blue]")
            typer.echo(commit_msg)
            typer.echo("[bold blue]----------------------------------[/bold blue]")
        else:
            output.write_text(commit_msg)
            typer.echo(f"✅ Success! Saved to [bold]{output}[/bold]")
            typer.echo(f"👉 Run: [cyan]git commit -F {output}[/cyan]")

    finally:
        # 6. Cleanup
        if proxy_process:
            typer.echo("🛑 Shutting down OpenRouter Proxy...")
            proxy_process.terminate()
            try:
                proxy_process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proxy_process.kill()

if __name__ == "__main__":
    app()