import urllib.error

import ui
from harness.context import ContextEngine
from harness.gateway import APIError, MODEL, URL
from harness.loop import run_agent


def main() -> None:
    ui.show_banner(URL, mode="agent loop", model=MODEL)
    context = ContextEngine()

    while True:
        prompt = ui.ask_user()
        if prompt is None:
            ui.show_goodbye()
            break

        # Reset conversation context and clear the terminal on /clear.
        if prompt.lower() == "/clear":
            context.reset()
            ui.clear()
            continue

        # Save the user's message and run the agent loop for this turn.
        turn_start = context.checkpoint()
        context.add_user(prompt)
        try:
            result = run_agent(context)
            ui.show_reply(result["answer"])
        except APIError as err:
            context.rollback(turn_start)
            ui.show_error(str(err), hint="Check NESS_API_KEY and NESS_MODEL in .env")
        except urllib.error.URLError:
            # Roll back the entire failed turn so context stays clean.
            context.rollback(turn_start)
            ui.show_error(
                f"Could not reach {URL}",
                hint="Start the local server (./serve.sh) or check NESS_API_URL in .env",
            )


if __name__ == "__main__":
    main()
