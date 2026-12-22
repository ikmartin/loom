"""A private Tailscale Serve socket supplies each request's identity. TCP never accepts identity headers."""

from __future__ import annotations

import os
import re
import tomllib
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Member:
    name: str
    owner: bool


@dataclass(frozen=True)
class Team:
    origin: str
    socket: Path
    members: dict[str, Member]
    owner: Member
    parent: str | None


current: ContextVar[Member | None] = ContextVar("loom_author", default=None)


def configured() -> Team | None:
    """The service owner's allowlist, kept outside the quilt. Public handles are stable, distinct and safe as path components."""
    file, socket = os.environ.get("LOOM_TAILSCALE_AUTHORS"), os.environ.get("LOOM_TAILSCALE_SOCKET")
    if not file and not socket:
        return None
    if not file or not socket or not Path(socket).is_absolute():
        raise ValueError("Set the Tailscale authors file and absolute socket path together.")
    with open(file, "rb") as stream:
        settings = tomllib.load(stream)
    owner = settings.get("owner")
    names = settings.get("authors")
    if not isinstance(owner, str) or not isinstance(names, dict) or owner not in names:
        raise ValueError("The Tailscale owner must be in the authors table.")
    members: dict[str, Member] = {}
    for login, name in names.items():
        if (
            not login
            or not login.isascii()
            or login.strip() != login
            or not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,47}", name)
            or name.strip() != name
        ):
            raise ValueError("An author needs a login and a short public name.")
        if name.casefold() in {m.name.casefold() for m in members.values()}:
            raise ValueError("Each author needs a distinct name.")
        members[login] = Member(name, login == owner)
    return Team(settings["origin"], Path(socket), members, members[owner], settings.get("parent"))


def scope() -> str:
    """Keep the existing owner's settings and tabs in place."""
    member = current.get()
    return member.name if member and not member.owner else ""


def viewer(key: str) -> str:
    return f"{scope()}:{key}" if key and current.get() else key


def tab_key(quilt_key: str) -> str:
    return quilt_key + ("-" + scope() if scope() else "")
