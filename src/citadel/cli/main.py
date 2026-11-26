"""Citadel CLI — zero-trust runtime for autonomous coding agents."""

import click


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """The Citadel: zero-trust runtime for autonomous coding agents."""


@cli.command()
@click.argument("repo")
@click.argument("intent")
@click.option("--timeout", default=1800, help="Task timeout in seconds")
@click.option("--profile", default="rootless-dev", help="Runtime profile reference")
def run(repo: str, intent: str, timeout: int, profile: str):
    """Execute a task: route, admit, provision, and run in a sandbox."""
    click.echo(f"[citadel] repo={repo} intent={intent!r} profile={profile} timeout={timeout}")
    click.echo("[citadel] Not yet implemented — scaffold only")


@cli.command("policy-check")
@click.option("--input", "-i", "input_file", type=click.File("r"), default="-",
              help="RoutingDecision JSON (default: stdin)")
def policy_check(input_file):
    """Evaluate admission policy against a RoutingDecision."""
    import json
    try:
        decision = json.load(input_file)
    except json.JSONDecodeError as e:
        click.echo(f"[citadel] Invalid JSON: {e}", err=True)
        raise SystemExit(1)
    click.echo(f"[citadel] Loaded routing decision: {decision.get('intent', 'unknown')}")
    click.echo("[citadel] Policy check not yet implemented — scaffold only")


if __name__ == "__main__":
    cli()
