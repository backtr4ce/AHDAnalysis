"""Start the A House Divided terminal or send it a read command."""

import argparse

from company_shell import CompanyShell
from game_reads import APIError, DEFAULT_COOKIE, prompt_token, validate_cookie
from local_agent import COMMANDS, run_agent, serve_agent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    shell = modes.add_parser("shell", help="Open the signed-in terminal")
    shell.add_argument("--company", help="Company ID to select at startup")
    shell.add_argument("--cookie-name", default=DEFAULT_COOKIE, help="Override the game cookie name")
    agent = modes.add_parser("agent", help="Run a read command through a shell that is already open")
    agent.add_argument("--company", help="Override the running shell's company for this command")
    agent.add_argument("command", choices=COMMANDS)
    agent.add_argument("arguments", nargs="*")
    args = parser.parse_args()
    try:
        if args.mode == "agent":
            return run_agent(args.command, args.arguments, args.company)
        terminal = CompanyShell(validate_cookie(args.cookie_name, prompt_token()), args.company)
        with serve_agent(terminal):
            terminal.cmdloop()
    except (APIError, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
