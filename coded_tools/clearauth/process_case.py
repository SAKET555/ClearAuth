"""The one tool of the front-man: a thin adapter between Neuro SAN and `core/pipeline.py`."""

import os
from pathlib import Path
from typing import Any

from neuro_san.interfaces.coded_tool import CodedTool

from core.pipeline import run_pipeline
from core.policies import load_policies

POLICIES = load_policies(Path(__file__).parent.parent.parent / "data" / "policies")


class ProcessCase(CodedTool):  # type: ignore[misc]  # Neuro SAN has no type information.
    """Reads the case from sly_data, runs the pipeline, and puts the result back into sly_data."""

    async def async_invoke(self, args: dict[str, Any], sly_data: dict[str, Any]) -> str:
        # The front-man may call this twice in one turn. Claim the run before the first await, so that
        # the second call finds the claim and stops.
        if "claimed_run" in sly_data:
            return "The case is already being processed."
        sly_data["claimed_run"] = sly_data["run_id"]

        async def call_agent(agent: str, agent_args: dict[str, str]) -> str:
            # sly_data is empty here: the agents get exactly what the pipeline sends and nothing else.
            return str(await args["activation_capsule"].use_tool(agent, agent_args, {}))

        result = await run_pipeline(
            run_id=sly_data["run_id"],
            cpt=sly_data["cpt"],
            note=sly_data["note"],
            policies=POLICIES,
            call_agent=call_agent,
            model=os.environ.get("CLEARAUTH_LLM_MODEL", "default"),
        )
        sly_data["result"] = result.model_dump(mode="json")
        # The front-man learns nothing about the outcome, so it cannot misreport it.
        return "The case has been processed."
