from dataclasses import dataclass


@dataclass(frozen=True)
class Target:
    company: str
    ats: str  # "greenhouse" | "lever" | "ashby"
    token: str


# Mirrors the table in SOURCES.md — keep the two in sync when adding companies.
TARGETS: list[Target] = [
    Target("metr", "lever", "metr"),
    Target("metabase", "lever", "metabase"),
    Target("vercel", "greenhouse", "vercel"),
    Target("togetherai", "greenhouse", "togetherai"),
    Target("planetscale", "greenhouse", "planetscale"),
    Target("chalk", "ashby", "chalk"),
    Target("lumaai", "ashby", "lumaai"),
    Target("pinecone", "ashby", "pinecone"),
    Target("llamaindex", "ashby", "llamaindex"),
    Target("tailscale", "greenhouse", "tailscale"),
    Target("grafanalabs", "greenhouse", "grafanalabs"),
    Target("modal", "ashby", "modal"),
    Target("supabase", "ashby", "supabase"),
    Target("baseten", "ashby", "baseten"),
    Target("temporal", "ashby", "temporal"),
    Target("render", "ashby", "render"),
]
