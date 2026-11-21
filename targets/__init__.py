"""Mini-alvos deterministas. `TARGETS` é o registo usado pelo CLI e pelo replay em sandbox."""

from targets import miniagent, minigateway, minirag

TARGETS = {
    "minirag": minirag.app.run,
    "miniagent": miniagent.app.run,
    "minigateway": minigateway.app.run,
}

__all__ = ["TARGETS"]
