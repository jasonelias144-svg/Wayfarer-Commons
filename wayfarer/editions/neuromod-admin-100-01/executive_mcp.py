"""Private stdio plugin. The owner selects the external identity when starting the server."""

import argparse
from uuid import UUID
from mcp.server.fastmcp import FastMCP
from control import handle
from settings import ROOT
from models import Suit
from world import World


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--as", dest="operator", choices=["Codex", "human"], required=True)
    operator = p.parse_args().operator
    world = World(ROOT / "edition.sqlite")
    suit = Suit()
    server = FastMCP("Wayfarer NeuroMod executive")

    @server.tool()
    async def read_cabin() -> dict:
        """Read available controls, seated pilot, epoch, room revision, and recent decisions."""
        return world.view()

    @server.tool()
    async def project_history(action: str = "browse", route: str = "chronology", query: str = "", id: str = "", offset: int = 0) -> dict:
        """Channel 1 from any room. Browse, search, or read a complete record one page at a time."""
        return handle(world, suit, dict(method="library", action=action, route=route,
                      query=query, id=id, offset=offset))

    @server.tool()
    async def pilot_choice(
        choice: str, epoch: int, revision: int, request_id: str
    ) -> dict:
        """Apply one menu choice if the owner seated this identity; request_id is a fresh UUID."""
        return handle(
            world,
            suit,
            dict(
                method="act",
                operator=operator,
                choice=choice,
                epoch=epoch,
                revision=revision,
                requestId=str(UUID(request_id)),
            ),
        )

    server.run(transport="stdio")


if __name__ == "__main__":
    main()
